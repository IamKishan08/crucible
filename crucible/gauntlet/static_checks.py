"""Static checks on a packaged task (schema, files, SHA, leakage, network, bug-fix wording)."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

from .. import config as C

REQUIRED = ["instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh",
            "solution/solution.patch", "tests/test.sh", "tests/run_tests.py", "tests/crucible_outcomes.py",
            "tests/fail_to_pass.json", "tests/pass_to_pass.json", "tests/base_commit.txt"]
NETWORK = re.compile(r"\b(import\s+(requests|urllib|socket|http\.client|httpx|aiohttp)|from\s+(requests|urllib|"
                     r"socket|http|httpx|aiohttp)\b|urlopen\()")
BUGFIX = re.compile(r"\b(fix|fixes|fixed|bug|regression|hotfix)\b", re.I)


def run(task_dir: Path) -> dict[str, Any]:
    checks: dict[str, bool] = {}
    notes: dict[str, Any] = {}
    for f in REQUIRED:
        checks[f"exists:{f}"] = (task_dir / f).exists()
    features = list((task_dir / "tests" / "feature").glob("test_*.py"))
    checks["feature_tests_present"] = len(features) == 1
    meta = tomllib.loads((task_dir / "task.toml").read_text())
    sha = meta.get("metadata", {}).get("base_commit", "")
    checks["base_commit_40_hex"] = bool(re.fullmatch(r"[0-9a-f]{40}", sha))
    checks["base_commit_matches_config"] = sha == C.base_commit()
    checks["base_commit_in_dockerfile"] = sha in (task_dir / "environment/Dockerfile").read_text()
    checks["base_commit_in_verifier"] = (task_dir / "tests/base_commit.txt").read_text().strip() == sha
    checks["verifier_shared_mode"] = meta.get("verifier", {}).get("environment_mode") == "shared"
    checks["license_recorded"] = bool(meta.get("metadata", {}).get("license"))
    f2p = json.loads((task_dir / "tests/fail_to_pass.json").read_text())
    p2p = json.loads((task_dir / "tests/pass_to_pass.json").read_text())
    checks["f2p_non_empty"] = len(f2p) > 0
    checks["p2p_non_empty"] = len(p2p) > 0
    checks["f2p_p2p_disjoint"] = not (set(f2p) & set(p2p))
    if features:
        src = features[0].read_text(encoding="utf-8")
        names = set(re.findall(r"def (test_\w+)", src))
        checks["f2p_ids_exist_in_feature_file"] = all(t.split("::")[-1].split("[")[0] in names for t in f2p)
        checks["no_network_in_tests"] = not NETWORK.search(src)
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
    checks["instruction_has_reqs"] = len(re.findall(r"\*\*REQ-\d+\*\*", instr)) >= 3
    leak_terms = ["test_crucible", "fail_to_pass", "pass_to_pass", "/tests/", "run_tests.py"] + \
        [t.split("::")[-1] for t in f2p]
    leaks = [t for t in leak_terms if t in instr]
    checks["instruction_no_test_leak"] = not leaks
    notes["leaks"] = leaks
    title = instr.splitlines()[0] if instr else ""
    checks["no_bugfix_wording_in_title"] = not BUGFIX.search(title)
    patch = (task_dir / "solution/solution.patch").read_text(encoding="utf-8")
    touched = re.findall(r"^\+\+\+ b/(\S+)", patch, re.M)
    notes["touched_files"] = touched
    checks["patch_touches_only_src"] = bool(touched) and all(t.startswith("src/") for t in touched)
    checks["patch_does_not_touch_tests"] = not any(t.startswith("tests/") for t in touched)
    for f in ["tests/test.sh", "solution/solve.sh", "tests/run_tests.py"]:
        checks[f"lf_endings:{f}"] = b"\r\n" not in (task_dir / f).read_bytes()
    failed = [k for k, v in checks.items() if not v]
    return {"check": "static", "checks": checks, "failed": failed, "notes": notes, "passed": not failed}
