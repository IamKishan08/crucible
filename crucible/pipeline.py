"""Build one task end to end: spec -> solution -> tests -> docker verify -> package -> matrix."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import edits, generator, gitutil, harbor_runner, packager, repo_map, techniques, verify
from .config import Config
from .llm import LLM

MAX_FORMAT_RETRIES = 2
TEST_NAME = re.compile(r"^test_req(\d+)_\w+$")
DOC_RE = re.compile(r"^REQ-(\d+); technique: (.+)$")


class StepFailed(RuntimeError):
    def __init__(self, step: str, problems: list[str]):
        super().__init__(f"{step}: " + "; ".join(problems))
        self.step, self.problems = step, problems


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def slug(task_id: str) -> str:
    return task_id.replace("-", "_")


def _dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = obj if isinstance(obj, str) else json.dumps(obj, indent=1, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- checks
def check_tests_module(src: str, req_ids: set[str], new_names: set[str]) -> list[str]:
    """Structural rules for examiner output: names, docstrings, techniques, imports, syntax."""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [f"test module does not parse: {e}"]
    problems = []
    tests = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]
    if not tests:
        problems.append("no test functions")
    for fn in tests:
        m = TEST_NAME.match(fn.name)
        doc = (ast.get_docstring(fn) or "").splitlines()
        d = DOC_RE.match(doc[0].strip()) if doc else None
        if not m:
            problems.append(f"{fn.name}: name must be test_reqN_<what>")
        if not d:
            problems.append(f"{fn.name}: first docstring line must be 'REQ-N; technique: <technique>'")
            continue
        if m and m.group(1) != d.group(1):
            problems.append(f"{fn.name}: name says REQ-{m.group(1)} but docstring says REQ-{d.group(1)}")
        if f"REQ-{d.group(1)}" not in req_ids:
            problems.append(f"{fn.name}: unknown requirement REQ-{d.group(1)}")
        if d.group(2) not in generator.TECHNIQUES:
            problems.append(f"{fn.name}: unknown technique {d.group(2)!r}")
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "click":
            names = {a.name for a in node.names}
            if node.module != "click.testing" or names - {"CliRunner", "Result"}:
                problems.append(f"module-level 'from {node.module} import {', '.join(sorted(names))}' "
                                f"is not allowed; access new names inside tests")
    for bad in ("socket", "urllib", "requests", "http", "hypothesis"):
        if re.search(rf"^\s*(import|from)\s+{bad}\b", src, re.M):
            problems.append(f"test module imports {bad}")
    return problems


def check_patch_paths(patch: str, allowed: str = "src/") -> list[str]:
    paths = sorted(set(re.findall(r"^diff --git a/(\S+) b/", patch, re.M)))
    bad = [p for p in paths if not p.startswith(allowed)]
    return [f"solution touches files outside {allowed}: {bad}"] if bad else ([] if paths else ["empty patch"])


# --------------------------------------------------------------------------- steps
def step_spec(cfg: Config, llm: LLM, axis: dict, index: dict, work: Path) -> generator.Spec:
    feedback = ""
    for attempt in range(MAX_FORMAT_RETRIES + 1):
        try:
            spec = generator.write_spec(cfg, llm, axis, index, feedback)
            problems = generator.validate_spec(spec.instruction, spec.spec)
        except generator.GenerationError as e:
            problems = [str(e)]
        if not problems:
            _dump(work / "instruction.md", spec.instruction)
            _dump(work / "spec.json", spec.spec)
            return spec
        log(f"  spec attempt {attempt + 1} rejected: {problems}")
        feedback = "\n".join(f"- {p}" for p in problems)
    raise StepFailed("spec", problems)


def make_patch(cfg: Config, response: str) -> str:
    with tempfile.TemporaryDirectory(prefix="crucible-eng-") as tmp:
        wt = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(cfg.repo_path), str(wt)],
                       check=True)
        gitutil.git(wt, "checkout", "-q", cfg.base_commit)
        touched = edits.apply(wt, edits.parse(response), (cfg.repo["source_dir"] + "/",))
        for p in touched:
            if p.endswith(".py"):
                try:
                    compile((wt / p).read_text(encoding="utf-8"), p, "exec")
                except SyntaxError as e:
                    raise edits.EditError(f"{p} does not compile after the edits: {e}") from e
        # Smoke test: the patched package must import (mechanical check, reveals nothing about tests).
        src_root = wt / Path(cfg.repo["source_dir"]).parent
        proc = subprocess.run(
            ["python", "-I", "-c", f"import sys; sys.path.insert(0, {str(src_root)!r}); "
                                   f"import {cfg.repo['package']}"],
            capture_output=True, text=True, cwd=tmp)
        if proc.returncode != 0:
            # the temp path is random: normalise it so the feedback (and the LLM cache key) replays
            err = proc.stderr.replace(str(wt), "<repo>").replace(tmp, "<tmp>").strip()[-1500:]
            raise edits.EditError("the package no longer imports after your edits:\n" + err)
        gitutil.git(wt, "add", "-A")
        return gitutil.git(wt, "diff", "--cached", "--binary", cfg.base_commit)


def step_solution(cfg: Config, llm: LLM, axis: dict, instruction: str, index: dict, work: Path,
                  feedback: str = "") -> str:
    for attempt in range(MAX_FORMAT_RETRIES + 1):
        response = generator.engineer(cfg, llm, instruction, index, axis["target_files"], feedback)
        try:
            patch = make_patch(cfg, response)
            problems = check_patch_paths(patch, cfg.repo["source_dir"] + "/")
        except edits.EditError as e:
            problems = [str(e)]
        if not problems:
            _dump(work / "solution.patch", patch)
            return patch
        log(f"  solution attempt {attempt + 1} rejected: {problems}")
        feedback = (feedback + "\n" if feedback else "") + "\n".join(f"- {p}" for p in problems)
    raise StepFailed("solution", problems)


def step_tests(cfg: Config, llm: LLM, task_id: str, spec: generator.Spec, index: dict, work: Path,
               feedback: str = "") -> dict[str, str]:
    req_ids = {r["id"] for r in spec.spec["reqs"]}
    for attempt in range(MAX_FORMAT_RETRIES + 1):
        try:
            src = generator.examiner(cfg, llm, spec.instruction, spec.spec, index, feedback)
            problems = check_tests_module(src, req_ids, set())
        except generator.GenerationError as e:
            problems = [str(e)]
        if not problems:
            break
        log(f"  tests attempt {attempt + 1} rejected: {problems}")
        feedback = (feedback + "\n" if feedback else "") + "\n".join(f"- {p}" for p in problems)
    else:
        raise StepFailed("tests", problems)
    files = {f"test_crucible_{slug(task_id)}.py": src}
    for model in spec.spec.get("technique_models", []):
        files[f"test_crucible_{slug(task_id)}_{model['name']}_generated.py"] = techniques.render(model)
    fdir = work / "feature"
    if fdir.exists():
        shutil.rmtree(fdir)
    for name, text in files.items():
        _dump(fdir / name, text)
    return files


def verify_and_package(cfg: Config, axis: dict, spec: generator.Spec, patch: str, files: dict[str, str],
                       work: Path, summary: dict) -> tuple[verify.VerifyResult, Path]:
    """Docker verify; if it passes, write the Harbor package. Returns (verify result, package dir)."""
    task_id = axis["task_id"]
    log(f"{task_id}: docker verify")
    env_dir = work / "env"
    packager._w(env_dir / "Dockerfile", packager.dockerfile(cfg))
    from . import docker_utils
    image = docker_utils.build_env_image(env_dir)
    vr = verify.run(image, work / "feature", patch, work / "verify")
    summary["verify"] = {"ok": vr.ok, "problems": vr.problems(), **vr.counts}
    log(f"  verify ok={vr.ok} {vr.counts} problems={vr.problems()}")
    dest = cfg.output_dir / "tasks" / task_id
    if vr.ok:
        log(f"{task_id}: package")
        packager.write(cfg, dest, axis, spec.instruction, spec.spec, patch, files, vr.fail_to_pass,
                       vr.pass_to_pass)
    return vr, dest


def build_task(cfg: Config, task_id: str, *, matrix: bool = True) -> dict:
    plan = json.loads((cfg.reports_dir / "plan.json").read_text(encoding="utf-8"))
    axis = next((a for a in plan["axes"] if a["task_id"] == task_id), None)
    if axis is None:
        raise SystemExit(f"{task_id} is not in reports/plan.json (run `make plan`)")
    work = cfg.runs_dir / task_id
    work.mkdir(parents=True, exist_ok=True)
    llm = LLM(cfg)
    index = repo_map.load_or_build(cfg)
    summary: dict = {"task_id": task_id, "axis": axis["axis"]}

    log(f"{task_id}: spec")
    spec = step_spec(cfg, llm, axis, index, work)
    summary["reqs"] = len(spec.spec["reqs"])
    log(f"  {summary['reqs']} requirements, {len(spec.spec.get('technique_models', []))} technique models")

    log(f"{task_id}: solution (engineer sees instruction.md + repo only)")
    patch = step_solution(cfg, llm, axis, spec.instruction, index, work)
    log(f"  patch: {patch.count(chr(10))} lines")

    log(f"{task_id}: tests (examiner sees instruction.md + API signatures only)")
    files = step_tests(cfg, llm, task_id, spec, index, work)
    log(f"  {len(files)} feature test modules")

    vr, dest = verify_and_package(cfg, axis, spec, patch, files, work, summary)
    # A failed docker verify goes through the same repair loop as the gauntlet (section 8): blame picks the
    # tests or the solution, only that step re-runs with the named failing tests, feedback accumulates.
    from . import repair
    history: list[str] = []
    summary["verify_repairs"] = []
    max_rounds = int(cfg.thresholds.get("repair_max_rounds", 3))
    while not vr.ok and len(history) < max_rounds:
        details = repair.verify_details(vr)
        decision = repair.blame_text(llm, spec.instruction, {"general": details})
        if decision["target"] == "spec":  # the spec cannot change here without rebuilding everything
            decision["target"] = "tests"
        fb = decision["feedback"] if not history else (
            "Earlier review rounds (all of this still applies):\n" + "\n".join(history)
            + "\n\nThis round:\n" + decision["feedback"])
        history.append(decision["feedback"])
        log(f"{task_id}: verify repair round {len(history)}: blame -> {decision['target']}: "
            f"{decision.get('reason', '')[:200]}")
        if decision["target"] == "solution":
            patch = step_solution(cfg, llm, axis, spec.instruction, index, work, feedback=fb)
        else:
            files = step_tests(cfg, llm, task_id, spec, index, work, feedback=fb)
        summary["verify_repairs"].append({"round": len(history), "problems": details,
                                          "target": decision["target"], "reason": decision.get("reason", "")})
        vr, dest = verify_and_package(cfg, axis, spec, patch, files, work, summary)
    summary["llm"] = llm.stats()
    if not vr.ok:
        _dump(work / "summary.json", summary)
        raise StepFailed("verify", vr.problems())

    if matrix:
        log(f"{task_id}: harbor matrix (nop, oracle)")
        summary["matrix"] = {}
        for agent in ("nop", "oracle"):
            res = harbor_runner.run(dest, agent, work / "harbor", f"{agent}-1")
            summary["matrix"][agent] = res
            log(f"  {agent}: rewards={res['rewards']} exceptions={len(res['exceptions'])}")
    summary["llm"] = llm.stats()
    _dump(work / "summary.json", summary)
    return summary
