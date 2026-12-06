"""Mutation testing of the reference solution, restricted to lines the solution patch adds.

A mutant is *killed* if the task's reward (official formula) drops below 1.0. Fast path: if the
feature tests already fail, the reward is necessarily < 1.0; otherwise the full verifier runs.
Mutants run inside the pinned task image with the network disabled.
"""
from __future__ import annotations

import ast
import copy
import difflib
import random
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from .. import config as C
from .. import docker_utils as D
from .. import llm

# ----------------------------------------------------------------------------- operators
CMP_SWAP = {ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt, ast.Eq: ast.NotEq,
            ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
BOUNDARY = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}


def added_lines(patch: str) -> dict[str, set[int]]:
    from unidiff import PatchSet

    out: dict[str, set[int]] = {}
    for pf in PatchSet(patch):
        if not pf.path.endswith(".py"):
            continue
        lines = {ln.target_line_no for h in pf for ln in h if ln.is_added and ln.value.strip()}
        if lines:
            out[pf.path] = lines
    return out


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0]))
                ids.add(id(body[0].value))
    return ids


def candidates(src: str, lines: set[int]) -> list[dict[str, Any]]:
    """Enumerate (operator, node, replacement-source) candidates on the given lines."""
    tree = ast.parse(src)
    docs = _docstring_ids(tree)
    out = []

    def add(op: str, node: ast.AST, new: ast.AST | str) -> None:
        text = new if isinstance(new, str) else ast.unparse(new)
        out.append({"op": op, "lineno": node.lineno, "end_lineno": node.end_lineno,
                    "col": node.col_offset, "end_col": node.end_col_offset, "new": text,
                    "old": ast.get_source_segment(src, node)})

    for node in ast.walk(tree):
        ln = getattr(node, "lineno", None)
        if ln is None or ln not in lines or id(node) in docs:
            continue
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            t = type(node.ops[0])
            if t in CMP_SWAP:
                m = copy.deepcopy(node); m.ops = [CMP_SWAP[t]()]; add("negate-comparison", node, m)
            if t in BOUNDARY:
                m = copy.deepcopy(node); m.ops = [BOUNDARY[t]()]; add("boundary", node, m)
        elif isinstance(node, ast.BoolOp):
            m = copy.deepcopy(node); m.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            add("swap-and-or", node, m)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            add("remove-not", node, copy.deepcopy(node.operand))
        elif isinstance(node, ast.If):
            m = ast.UnaryOp(op=ast.Not(), operand=copy.deepcopy(node.test))
            ast.copy_location(m, node.test)
            out.append({"op": "negate-if", "lineno": node.test.lineno, "end_lineno": node.test.end_lineno,
                        "col": node.test.col_offset, "end_col": node.test.end_col_offset,
                        "new": f"not ({ast.unparse(node.test)})", "old": ast.get_source_segment(src, node.test)})
        elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                and not isinstance(node.value, bool):
            add("constant+1", node, ast.Constant(node.value + 1))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.strip() \
                and len(node.value) < 200:
            add("string-swap", node, ast.Constant("XX" + node.value[::-1] + "XX"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            add("bool-flip", node, ast.Constant(not node.value))
        elif isinstance(node, ast.Return) and node.value is not None:
            if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                add("return-none", node, "return None")
        elif isinstance(node, ast.Raise):
            add("remove-raise", node, "pass")
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr)) and \
                node.lineno == node.end_lineno:
            add("delete-statement", node, "pass")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult)):
            m = copy.deepcopy(node)
            m.op = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add}[type(node.op)]()
            add("arith-swap", node, m)
    return out


def apply_candidate(src: str, c: dict[str, Any]) -> str | None:
    lines = src.splitlines(keepends=True)
    s_line, e_line = c["lineno"] - 1, c["end_lineno"] - 1
    # convert (line, utf8 col) to string offsets
    def off(line_idx: int, col: int) -> int:
        prefix = "".join(lines[:line_idx])
        return len(prefix) + len(lines[line_idx].encode("utf-8")[:col].decode("utf-8", errors="ignore"))
    a, b = off(s_line, c["col"]), off(e_line, c["end_col"])
    new = c["new"]
    if "\n" in new:
        return None
    mutated = src[:a] + new + src[b:]
    try:
        ast.parse(mutated)
    except SyntaxError:
        return None
    return None if mutated == src else mutated


def select(cands: list[dict[str, Any]], n: int, seed: int) -> list[dict[str, Any]]:
    """Round-robin over operators (diverse mutants), deterministic with ``seed``."""
    rng = random.Random(seed)
    by_op: dict[str, list] = {}
    for c in cands:
        by_op.setdefault(c["op"], []).append(c)
    for v in by_op.values():
        rng.shuffle(v)
    ops = sorted(by_op)
    rng.shuffle(ops)
    chosen = []
    while len(chosen) < n and any(by_op.values()):
        for op in ops:
            if by_op[op] and len(chosen) < n:
                chosen.append(by_op[op].pop())
    return chosen


RUNNER = r'''
import json, shutil, subprocess, sys, os
from pathlib import Path
m = json.loads(Path("/mut/manifest.json").read_text())
feature = m["feature"]
shutil.copy(f"/tests/feature/{feature}", f"/app/tests/{feature}")
results = []
for mu in m["mutants"]:
    target = Path("/app") / mu["path"]
    original = target.read_text()
    target.write_text(Path("/mut", mu["file"]).read_text())
    status, reward, how = None, None, ""
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", f"tests/{feature}", "-q", "-x",
                            "-p", "no:cacheprovider"], cwd="/app", capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            status, how = "killed", "feature tests failed"
        else:
            subprocess.run([sys.executable, "/tests/run_tests.py"], cwd="/app", capture_output=True,
                           text=True, timeout=600)
            reward = float(Path("/logs/verifier/reward.txt").read_text().strip())
            status = "killed" if reward < 1.0 else "survived"
            how = f"full verifier reward={reward}"
    except subprocess.TimeoutExpired:
        status, how = "killed", "timeout"
    target.write_text(original)
    subprocess.run(["git", "-C", "/app", "checkout", m["base_commit"], "--", "tests"], capture_output=True)
    shutil.copy(f"/tests/feature/{feature}", f"/app/tests/{feature}")
    results.append({"id": mu["id"], "status": status, "how": how})
    print(mu["id"], status, how, flush=True)
Path("/mut/results.json").write_text(json.dumps(results, indent=1))
'''


def run(task_dir: Path, max_mutants: int | None = None, seed: int | None = None) -> dict[str, Any]:
    tid = task_dir.name
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    feature = next((task_dir / "tests" / "feature").glob("test_*.py")).name
    n = max_mutants or C.cfg()["thresholds"]["max_mutants_per_task"]
    seed = seed if seed is not None else C.cfg()["seed"]

    wt = llm.make_worktree(f"mut-{tid}")
    tmp = Path(tempfile.mkdtemp(prefix="crucible-mut-"))
    try:
        pf = wt / ".s.patch"
        C.write(pf, patch)
        subprocess.run(["git", "-C", str(wt), "apply", "--whitespace=nowarn", str(pf)], check=True)
        pf.unlink()
        all_cands = []
        for path, lines in added_lines(patch).items():
            src = (wt / path).read_text(encoding="utf-8")
            for c in candidates(src, lines):
                c["path"] = path
                all_cands.append(c)
        # dedupe identical mutated sources and keep only ones that parse
        uniq, seen = [], set()
        for c in all_cands:
            src = (wt / c["path"]).read_text(encoding="utf-8")
            mutated = apply_candidate(src, c)
            if mutated and mutated not in seen:
                seen.add(mutated)
                c["_mutated"] = mutated
                uniq.append(c)
        chosen = select(uniq, n, seed)
        manifest = {"feature": feature, "base_commit": C.base_commit(), "mutants": []}
        mut_dir = tmp / "mut"
        mut_dir.mkdir()
        mutants = []
        for i, c in enumerate(chosen):
            mid = f"m{i:02d}"
            C.write(mut_dir / f"{mid}.py", c["_mutated"])
            orig = (wt / c["path"]).read_text(encoding="utf-8")
            diff = "".join(difflib.unified_diff(orig.splitlines(True), c["_mutated"].splitlines(True),
                                                f"a/{c['path']}", f"b/{c['path']}", n=1))
            manifest["mutants"].append({"id": mid, "path": c["path"], "file": f"{mid}.py"})
            mutants.append({"id": mid, "op": c["op"], "path": c["path"], "line": c["lineno"],
                            "old": c["old"], "new": c["new"], "diff": diff})
        C.write_json(mut_dir / "manifest.json", manifest)
        C.write(mut_dir / "run_mutants.py", RUNNER)
        (tmp / "logs").mkdir()
        script = "cd /app && git apply --whitespace=nowarn /solution/solution.patch && python /mut/run_mutants.py"
        proc = D.run_in_image(script, {task_dir / "tests": "/tests", task_dir / "solution": "/solution",
                                       mut_dir: "/mut", tmp / "logs": "/logs/verifier"}, timeout=7200)
        results = {r["id"]: r for r in C.read_json(mut_dir / "results.json", [])}
        for m in mutants:
            m.update(results.get(m["id"], {"status": "error", "how": proc.stderr[-300:]}))
        killed = sum(1 for m in mutants if m["status"] == "killed")
        total = len(mutants)
        rate = killed / total if total else 0.0
        return {"check": "mutation", "candidates": len(uniq), "total": total, "killed": killed,
                "kill_rate": round(rate, 3), "threshold": C.cfg()["thresholds"]["mutation_kill_rate"],
                "passed": total > 0 and rate >= C.cfg()["thresholds"]["mutation_kill_rate"],
                "seed": seed, "survivors": [m for m in mutants if m["status"] != "killed"],
                "mutants": mutants}
    finally:
        llm.remove_worktree(wt)
        shutil.rmtree(tmp, ignore_errors=True)


def mutant_patch(task_dir: Path, mutant: dict[str, Any]) -> str:
    """Combined patch = solution + one mutant (used for the Harbor cross-check)."""
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    wt = llm.make_worktree(f"mutx-{task_dir.name}-{mutant['id']}")
    try:
        pf = wt / ".s.patch"
        C.write(pf, patch)
        subprocess.run(["git", "-C", str(wt), "apply", "--whitespace=nowarn", str(pf)], check=True)
        pf.unlink()
        mf = wt / ".m.patch"
        C.write(mf, mutant["diff"])
        subprocess.run(["git", "-C", str(wt), "apply", "--whitespace=nowarn", str(mf)], check=True)
        mf.unlink()
        return llm.git_diff(wt, ["src"])
    finally:
        llm.remove_worktree(wt)
