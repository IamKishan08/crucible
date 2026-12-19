"""Shared helpers for gauntlet checks: the task context, test-to-REQ mapping, and running many
candidate patches in one container."""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .. import docker_utils, packager
from ..config import Config

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
TEST_FN = re.compile(r"^test_req(\d+)_\w+$")
DOC_RE = re.compile(r"^REQ-(\d+); technique: (.+)$")


def _load_grade():
    spec = importlib.util.spec_from_file_location("crucible_grade", TEMPLATES / "grade.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


grade = _load_grade()


@dataclass
class TaskCtx:
    """Everything the gauntlet knows about one task (read from output/runs/<task>/)."""
    cfg: Config
    task_id: str
    axis: dict
    work: Path            # output/runs/<task>
    task_dir: Path        # output/tasks/<task>
    instruction: str
    spec: dict
    patch: str
    feature_dir: Path
    f2p: list[str]
    p2p: list[str]
    image: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def gdir(self) -> Path:
        return self.work / "gauntlet"

    @property
    def req_ids(self) -> list[str]:
        return [r["id"] for r in self.spec["reqs"]]

    def feature_sources(self) -> dict[str, str]:
        return {f.name: f.read_text(encoding="utf-8") for f in sorted(self.feature_dir.glob("test_*.py"))}


def load_ctx(cfg: Config, task_id: str) -> TaskCtx:
    plan = json.loads((cfg.reports_dir / "plan.json").read_text(encoding="utf-8"))
    axis = next(a for a in plan["axes"] if a["task_id"] == task_id)
    work = cfg.runs_dir / task_id
    task_dir = cfg.output_dir / "tasks" / task_id
    ctx = TaskCtx(
        cfg=cfg, task_id=task_id, axis=axis, work=work, task_dir=task_dir,
        instruction=(work / "instruction.md").read_text(encoding="utf-8"),
        spec=json.loads((work / "spec.json").read_text(encoding="utf-8")),
        patch=(work / "solution.patch").read_text(encoding="utf-8"),
        feature_dir=work / "feature",
        f2p=json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8")),
        p2p=json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8")),
    )
    return ctx


def env_image(ctx: TaskCtx) -> str:
    if not ctx.image:
        env_dir = ctx.work / "env"
        packager._w(env_dir / "Dockerfile", packager.dockerfile(ctx.cfg))
        ctx.image = docker_utils.build_env_image(env_dir)
    return ctx.image


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = obj if isinstance(obj, str) else json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- test <-> REQ mapping
def test_functions(src: str) -> list[dict]:
    """[{name, req, technique}] for every top-level test function of a module."""
    out = []
    for node in ast.parse(src).body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
            m = TEST_FN.match(node.name)
            doc = (ast.get_docstring(node) or "").splitlines()
            d = DOC_RE.match(doc[0].strip()) if doc else None
            out.append({"name": node.name,
                        "req": f"REQ-{d.group(1)}" if d else (f"REQ-{m.group(1)}" if m else None),
                        "technique": d.group(2) if d else None})
    return out


def req_of_nodeid(nodeid: str) -> str | None:
    """tests/test_x.py::test_req5_foo[param] -> REQ-5"""
    fn = nodeid.split("::")[-1].split("[")[0]
    m = TEST_FN.match(fn)
    return f"REQ-{m.group(1)}" if m else None


# --------------------------------------------------------------------------- batch evaluation
def evaluate(ctx: TaskCtx, candidates: list[dict], mode: str, work: Path,
             files: dict[str, str | bytes] | None = None, timeout: int = 7200) -> dict[str, dict]:
    """Run candidates (see templates/patch_runner.py) in one container. `files` are extra files
    staged under /work (relative path -> content). Returns {id: record} where record has the raw
    runner result plus `outcomes` (merged) and, for fast/full modes, a `grading`."""
    stage = work / "stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "feature").mkdir(parents=True)
    for f in sorted(ctx.feature_dir.glob("test_*.py")):
        shutil.copy(f, stage / "feature" / f.name)
    shutil.copy(TEMPLATES / "crucible_report.py", stage / "crucible_report.py")
    shutil.copy(TEMPLATES / "patch_runner.py", stage / "patch_runner.py")
    for rel, content in (files or {}).items():
        p = stage / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8", newline="\n")
    (stage / "manifest.json").write_text(json.dumps({"mode": mode, "candidates": candidates}), encoding="utf-8")
    out = work / "out"
    if out.exists():
        shutil.rmtree(out)
    code, log = docker_utils.run_with_files(env_image(ctx), "python /work/patch_runner.py", stage, out,
                                            timeout=timeout)
    (work / "docker.log").write_text(log, encoding="utf-8")

    def load(name):
        p = out / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    results = {}
    for cand in candidates:
        cid = cand["id"]
        rec = load(f"{cid}.result.json") or {"id": cid, "missing": True}
        if mode in ("fast", "full"):
            outcomes = {**load(f"{cid}.feature.json"), **load(f"{cid}.full.json")}
            details = {**load(f"{cid}.feature.details.json"), **load(f"{cid}.full.details.json")}
            rec["outcomes_count"] = len(outcomes)
            g = grade.compute(outcomes, ctx.f2p, ctx.p2p)
            ran_full = "full_exit" in rec
            rec["grading"] = {
                "reward": g["reward"] if ran_full else None,            # exact reward only if the suite ran
                "reward_below_1": g["reward"] < 1.0,
                "feature_failed": g["feature_failed"],
                "regression_failed": g["regression_failed"] if ran_full else [],
                "regressions_checked": ran_full,
            }
            rec["failure_details"] = {t: details.get(t, outcomes.get(t, "missing"))[:600]
                                      for t in g["feature_failed"][:12]}
            if "apply_error" in rec or rec.get("feature_exit") == "timeout" or rec.get("full_exit") == "timeout":
                rec["grading"]["reward_below_1"] = True
        elif mode == "probe":
            p = out / f"{cid}.probe.json"
            rec["probe"] = p.read_text(encoding="utf-8") if p.exists() else None
        results[cid] = rec
    dump(work / "results.json", results)
    return results
