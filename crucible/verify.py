"""Docker verify (pipeline step 6).

In a fresh container of the task environment (network off):
  before: base commit + feature tests          -> every feature test must fail, existing suite passes
  after : base commit + solution patch + tests  -> every test passes
fail_to_pass / pass_to_pass are computed from these real outcomes; the LLM never writes them.
The regression set is the full existing click suite (every existing test that passes at base)."""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import docker_utils

TEMPLATES = Path(__file__).parent / "templates"

SCRIPT = r"""
set -u
mkdir -p /work/out
run() {  # $1 = label
  git checkout -q -- tests && git clean -fdq -- tests
  cp /work/feature/test_*.py tests/
  CRUCIBLE_OUTCOMES=/work/out/$1.json CRUCIBLE_DETAILS=/work/out/$1.details.json PYTHONPATH=/work \
    python -m pytest -p crucible_report -p no:cacheprovider --continue-on-collection-errors -q tests \
    > /work/out/$1.log 2>&1
  echo "$1: pytest exit $?"
}
run before
if git apply --whitespace=nowarn /work/solution.patch 2> /work/out/apply.err; then
  echo applied > /work/out/apply.txt
  run after
else
  echo failed > /work/out/apply.txt
fi
"""


@dataclass
class VerifyResult:
    ok: bool
    patch_applied: bool
    feature_tests: list[str] = field(default_factory=list)
    fail_to_pass: list[str] = field(default_factory=list)
    pass_to_pass: list[str] = field(default_factory=list)
    feature_passing_at_base: list[str] = field(default_factory=list)   # test does not need the feature
    feature_failing_after: dict[str, str] = field(default_factory=dict)  # nodeid -> failure text
    regressions_broken: dict[str, str] = field(default_factory=dict)    # nodeid -> failure text
    base_existing_failures: list[str] = field(default_factory=list)     # must be empty (G3)
    counts: dict = field(default_factory=dict)
    apply_error: str = ""

    def problems(self) -> list[str]:
        out = []
        if not self.patch_applied:
            out.append(f"solution patch does not apply: {self.apply_error.strip()[:500]}")
        if self.base_existing_failures:
            out.append(f"{len(self.base_existing_failures)} existing tests fail at the base commit")
        if not self.feature_tests:
            out.append("no feature tests were collected")
        if self.feature_passing_at_base:
            out.append(f"{len(self.feature_passing_at_base)} feature tests already pass without the feature")
        if self.feature_failing_after:
            out.append(f"{len(self.feature_failing_after)} feature tests fail with the solution")
        if self.regressions_broken:
            out.append(f"{len(self.regressions_broken)} existing tests break with the solution")
        return out


def is_feature(nodeid: str, feature_files: list[str]) -> bool:
    return nodeid.split("::")[0] in feature_files or nodeid in feature_files


def derive(before: dict, after: dict, feature_files: list[str], details_after: dict) -> VerifyResult:
    feat = sorted(t for t in set(before) | set(after) if is_feature(t, feature_files))
    existing_before = {t: o for t, o in before.items() if not is_feature(t, feature_files)}
    r = VerifyResult(ok=False, patch_applied=True, feature_tests=feat)
    r.fail_to_pass = [t for t in feat if after.get(t) == "passed" and before.get(t) != "passed"]
    r.feature_passing_at_base = [t for t in feat if before.get(t) == "passed"]
    r.feature_failing_after = {t: details_after.get(t, after.get(t, "missing"))
                               for t in feat if after.get(t) != "passed"}
    r.base_existing_failures = sorted(t for t, o in existing_before.items()
                                      if o in ("failed", "collection-error"))
    passing = sorted(t for t, o in existing_before.items() if o == "passed")
    r.pass_to_pass = [t for t in passing if after.get(t) == "passed"]
    r.regressions_broken = {t: details_after.get(t, after.get(t, "missing"))
                            for t in passing if after.get(t) != "passed"}
    r.counts = {"feature": len(feat), "fail_to_pass": len(r.fail_to_pass),
                "pass_to_pass": len(r.pass_to_pass), "existing_at_base": len(existing_before)}
    r.ok = not r.problems()
    return r


def run(image: str, feature_dir: Path, patch: str, work: Path) -> VerifyResult:
    """feature_dir holds test_*.py feature modules. Artefacts land in work/."""
    stage = work / "stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "feature").mkdir(parents=True)
    for f in sorted(feature_dir.glob("test_*.py")):
        shutil.copy(f, stage / "feature" / f.name)
    shutil.copy(TEMPLATES / "crucible_report.py", stage / "crucible_report.py")
    (stage / "solution.patch").write_text(patch, encoding="utf-8", newline="\n")
    out = work / "out"
    if out.exists():
        shutil.rmtree(out)
    code, log = docker_utils.run_with_files(image, SCRIPT, stage, out)
    (work / "docker.log").write_text(log, encoding="utf-8")

    def load(name: str) -> dict:
        p = out / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    feature_files = [f"tests/{f.name}" for f in sorted((stage / "feature").glob("test_*.py"))]
    applied = (out / "apply.txt").exists() and (out / "apply.txt").read_text().strip() == "applied"
    if not applied:
        r = VerifyResult(ok=False, patch_applied=False,
                         apply_error=(out / "apply.err").read_text() if (out / "apply.err").exists() else log)
    else:
        r = derive(load("before.json"), load("after.json"), feature_files, load("after.details.json"))
    (work / "verify.json").write_text(json.dumps(asdict(r), indent=1, sort_keys=True), encoding="utf-8")
    return r
