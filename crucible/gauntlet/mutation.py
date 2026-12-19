"""Check 4: mutation testing.

AST mutants are generated only on lines the solution patch added or changed (fixed seed). Each mutant
is the patched file with ONE small change spliced into the source text at the node's exact position,
so its diff is one line. Killed = the task's own grading gives reward below 1.0 (a feature test fails
or an existing test breaks). Two mutants are cross-checked through real `harbor run`.

Surviving mutants are classified:
  equivalent  : the differential run (generated inputs, see probe.py) shows no difference from the
                solution AND the judge agrees -> discarded from the kill-rate denominator
  unspecified : behaviour differs, but no REQ in instruction.md specifies it -> reported only
  real gap    : behaviour differs on something a REQ specifies -> repair strengthens the tests
"""

from __future__ import annotations

import ast
import copy
import difflib
import json
import random
import re
import subprocess
import tempfile
from pathlib import Path

from .. import gitutil
from . import common
from .probe import build_probe

CMP_SWAP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE,
            ast.GtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add}
NAME_SWAP = {"any": "all", "all": "any", "min": "max", "max": "min"}


# --------------------------------------------------------------------------- patch analysis
def changed_lines(patch: str) -> dict[str, set[int]]:
    """New-file line numbers of every '+' line, per file."""
    out: dict[str, set[int]] = {}
    path, new_no = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
            if path:
                out.setdefault(path, set())
        elif line.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
            new_no = int(m.group(1))
        elif path and line.startswith("+") and not line.startswith("+++"):
            out[path].add(new_no)
            new_no += 1
        elif path and line.startswith(" "):
            new_no += 1
    return {p: s for p, s in out.items() if s}


def patched_sources(cfg, patch: str, paths: list[str]) -> dict[str, str]:
    with tempfile.TemporaryDirectory(prefix="crucible-mut-") as tmp:
        wt = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(cfg.repo_path), str(wt)], check=True)
        gitutil.git(wt, "checkout", "-q", cfg.base_commit)
        pf = Path(tmp) / "s.patch"
        pf.write_text(patch, encoding="utf-8", newline="\n")
        gitutil.git(wt, "apply", "--whitespace=nowarn", str(pf))
        return {p: (wt / p).read_text(encoding="utf-8") for p in paths}


# --------------------------------------------------------------------------- mutant generation
def _skip_ids(tree: ast.AST) -> set[int]:
    """Nodes that must not be mutated: annotations, docstrings, f-string internals."""
    skip: set[int] = set()

    def mark(n):
        for sub in ast.walk(n):
            skip.add(id(sub))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs + \
                    [x for x in (node.args.vararg, node.args.kwarg) if x]:
                if a.annotation:
                    mark(a.annotation)
            if node.returns:
                mark(node.returns)
        if isinstance(node, ast.AnnAssign):
            mark(node.annotation)
        if isinstance(node, ast.JoinedStr):
            mark(node)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                mark(body[0])
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            mark(node)
    return skip


def _variants(node: ast.AST, segment: str) -> list[tuple[str, str]]:
    """(operator, replacement text) pairs for one node."""
    out = []

    def expr(new: ast.AST) -> str:
        return "(" + ast.unparse(new) + ")"

    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            if type(op) in CMP_SWAP:
                n = copy.deepcopy(node)
                n.ops[i] = CMP_SWAP[type(op)]()
                out.append((f"compare {type(op).__name__}->{CMP_SWAP[type(op)].__name__}", expr(n)))
    elif isinstance(node, ast.BoolOp):
        n = copy.deepcopy(node)
        n.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        out.append(("boolean and<->or", expr(n)))
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        out.append(("remove not", expr(node.operand)))
    elif isinstance(node, ast.BinOp) and type(node.op) in BIN_SWAP:
        n = copy.deepcopy(node)
        n.op = BIN_SWAP[type(node.op)]()
        out.append(("arithmetic +<->-", expr(n)))
    elif isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool):
            out.append(("constant flip", repr(not v)))
        elif isinstance(v, int):
            out.append(("constant n+1", repr(v + 1)))
        elif isinstance(v, str) and v:
            out.append(("string change", repr("XX" + v)))
        elif isinstance(v, str):
            out.append(("string change", repr("XX")))
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in NAME_SWAP:
        n = copy.deepcopy(node)
        n.func.id = NAME_SWAP[node.func.id]
        out.append((f"call {node.func.id}->{NAME_SWAP[node.func.id]}", ast.unparse(n)))
    # statements
    elif isinstance(node, (ast.If, ast.While)):
        t = node.test
        if not (isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not)):
            out.append(("negate condition", "__NEGATE__"))
    elif isinstance(node, ast.Return) and node.value is not None and \
            not (isinstance(node.value, ast.Constant) and node.value.value is None):
        out.append(("return None", "return None"))
    if isinstance(node, (ast.Expr, ast.Assign, ast.AugAssign, ast.Raise, ast.Return)) and \
            not isinstance(getattr(node, "value", None), ast.Constant):
        out.append(("delete statement", "pass"))
    elif isinstance(node, ast.Break):
        out.append(("break->continue", "continue"))
    elif isinstance(node, ast.Continue):
        out.append(("continue->break", "break"))
    return out


def _offsets(text: str) -> list[int]:
    """Byte offset of each line start (ast col offsets are utf-8 byte offsets)."""
    offs, total = [0], 0
    for line in text.encode("utf-8").splitlines(keepends=True):
        total += len(line)
        offs.append(total)
    return offs


def generate(path: str, source: str, lines: set[int]) -> list[dict]:
    tree = ast.parse(source)
    skip = _skip_ids(tree)
    data = source.encode("utf-8")
    offs = _offsets(source)
    seen, mutants = {source}, []
    for node in ast.walk(tree):
        if id(node) in skip or not hasattr(node, "lineno") or node.lineno not in lines:
            continue
        start = offs[node.lineno - 1] + node.col_offset
        end = offs[node.end_lineno - 1] + node.end_col_offset
        segment = data[start:end].decode("utf-8")
        for op, repl in _variants(node, segment):
            if repl == "__NEGATE__":
                t = node.test
                ts = offs[t.lineno - 1] + t.col_offset
                te = offs[t.end_lineno - 1] + t.end_col_offset
                new = data[:ts] + b"not (" + data[ts:te] + b")" + data[te:]
            else:
                new = data[:start] + repl.encode("utf-8") + data[end:]
            text = new.decode("utf-8")
            if text in seen:
                continue
            try:
                compile(text, path, "exec")
            except SyntaxError:
                continue
            seen.add(text)
            diff = "".join(difflib.unified_diff(source.splitlines(True), text.splitlines(True),
                                                f"a/{path}", f"b/{path}", n=1))
            mutants.append({"path": path, "line": node.lineno, "operator": op, "source": text, "diff": diff})
    mutants.sort(key=lambda m: (m["path"], m["line"], m["operator"], m["diff"]))
    return mutants


# --------------------------------------------------------------------------- the check
def run(ctx: common.TaskCtx, llm, *, max_mutants: int = 150) -> dict:
    cfg = ctx.cfg
    seed = int(cfg.thresholds.get("mutation_seed", 1234))
    work = ctx.gdir / "mutation"
    lines = changed_lines(ctx.patch)
    patched = patched_sources(cfg, ctx.patch, sorted(lines))
    pool = []
    for path in sorted(lines):
        if path.endswith(".py"):
            pool += generate(path, patched[path], lines[path])
    total_generated = len(pool)
    if len(pool) > max_mutants:
        pool = sorted(random.Random(seed).sample(pool, max_mutants),
                      key=lambda m: (m["path"], m["line"], m["operator"], m["diff"]))
    for i, m in enumerate(pool, 1):
        m["id"] = f"m{i:03d}"

    files: dict[str, str] = {"solution.patch": ctx.patch}
    cands = [{"id": "solution", "patch": "solution.patch"}]
    for m in pool:
        rel = f"mutants/{m['id']}/{Path(m['path']).name}"
        files[rel] = m["source"]
        cands.append({"id": m["id"], "patch": "solution.patch", "files": {m["path"]: rel}})
    res = common.evaluate(ctx, cands, "fast", work, files)

    sol = res["solution"]["grading"]
    if sol["reward"] != 1.0:
        raise RuntimeError(f"solution baseline did not score 1.0 in the mutation container: {sol}")

    killed, survivors = [], []
    for m in pool:
        r = res[m["id"]]
        m["killed"] = bool(r["grading"]["reward_below_1"])
        m["killed_by"] = ("apply/import error" if "apply_error" in r else
                          "timeout" if "timeout" in (r.get("feature_exit"), r.get("full_exit")) else
                          "feature tests" if r["grading"]["feature_failed"] else
                          "existing tests" if r["grading"]["regression_failed"] else None)
        m["failed_reqs"] = sorted({common.req_of_nodeid(t) or "?" for t in r["grading"]["feature_failed"]})
        (killed if m["killed"] else survivors).append(m)

    classified = classify(ctx, llm, survivors, work) if survivors else []
    equivalent = [s for s in classified if s["category"] == "equivalent"]
    denom = len(pool) - len(equivalent)
    kill_rate = round(len(killed) / denom, 4) if denom else 1.0
    threshold = float(cfg.thresholds.get("mutation_kill_rate", 0.85))
    result = {
        "seed": seed,
        "changed_lines": {p: len(s) for p, s in lines.items()},
        "generated": total_generated,
        "evaluated": len(pool),
        "sampled": total_generated > len(pool),
        "killed": len(killed),
        "survived": len(survivors),
        "equivalent": len(equivalent),
        "kill_rate": kill_rate,
        "kill_rate_formula": "killed / (evaluated - equivalent)",
        "threshold": threshold,
        # gate (section 7): kill rate >= threshold. Real gaps are sent to repair while rounds remain
        # and stay listed in the certificate.
        "passed": kill_rate >= threshold,
        "real_gaps_remaining": sum(1 for s in classified if s["category"] == "real gap"),
        "by_operator": _by_operator(pool),
        "survivors": [{k: s.get(k) for k in ("id", "path", "line", "operator", "diff", "category", "req",
                                              "reason", "differential")} for s in classified],
        "mutants": [{k: m[k] for k in ("id", "path", "line", "operator", "killed", "killed_by", "failed_reqs")}
                    | {"diff": m["diff"]} for m in pool],
    }
    common.dump(work / "mutation.json", result)
    ctx.extra["mutants"] = pool  # for the harbor cross-check
    return result


def _by_operator(pool):
    out: dict[str, dict] = {}
    for m in pool:
        d = out.setdefault(m["operator"].split(" ")[0] if m["operator"].startswith("compare") else m["operator"],
                           {"total": 0, "killed": 0})
        d["total"] += 1
        d["killed"] += int(m["killed"])
    return dict(sorted(out.items()))


def classify(ctx: common.TaskCtx, llm, survivors: list[dict], work: Path) -> list[dict]:
    """Differential run first (mechanical); behaviour-changing survivors go to an LLM judge that
    decides 'unspecified' vs 'real gap' against instruction.md."""
    probe = build_probe(ctx.spec)
    files = {"probe.py": probe["source"], "solution.patch": ctx.patch}
    cands = [{"id": "solution", "patch": "solution.patch"}]
    for s in survivors:
        rel = f"mutants/{s['id']}/{Path(s['path']).name}"
        files[rel] = s["source"]
        cands.append({"id": s["id"], "patch": "solution.patch", "files": {s["path"]: rel}})
    res = common.evaluate(ctx, cands, "probe", work / "differential", files)
    base = _parse_probe(res["solution"].get("probe"))
    if base is None:
        raise RuntimeError(f"differential probe failed on the solution: {res['solution'].get('probe_stderr')}")
    for s in survivors:
        got = _parse_probe(res[s["id"]].get("probe"))
        if got is None:
            diffs = [{"input": "probe crashed", "solution": "ok", "mutant": res[s["id"]].get("probe_stderr", "")[-400:]}]
        else:
            diffs = [{"input": k, "solution": base.get(k), "mutant": got.get(k)}
                     for k in sorted(set(base) | set(got)) if base.get(k) != got.get(k)]
        s["differential"] = {"inputs": probe["count"], "differences": len(diffs), "examples": diffs[:3]}
    # The generated inputs cannot exercise every code path, so 'equivalent' needs BOTH: no observable
    # difference in the differential run AND the judge's agreement. A proven difference is never equivalent.
    verdicts = judge(ctx, llm, survivors)
    for s in survivors:
        v = verdicts.get(s["id"], {})
        cat = v.get("category")
        if s["differential"]["differences"]:
            cat = "real gap" if cat == "real gap" else "unspecified"
        elif cat not in ("equivalent", "real gap", "unspecified"):
            cat = "unspecified"
        s["category"], s["req"] = cat, v.get("req")
        s["reason"] = v.get("reason", "no verdict")
        s["behaviour"] = v.get("behaviour", "")
    return survivors


def _parse_probe(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def judge(ctx: common.TaskCtx, llm, survivors: list[dict]) -> dict[str, dict]:
    from ..generator import _block, _prompt
    items = []
    for s in survivors:
        ex = json.dumps(s["differential"]["examples"], indent=1, ensure_ascii=False)[:2500]
        items.append(f"### {s['id']} ({s['operator']}, line {s['line']})\n```diff\n{s['diff']}```\n"
                     f"Differential run: {s['differential']['differences']} of {s['differential']['inputs']} "
                     f"generated inputs behave differently. Examples:\n```json\n{ex}\n```")
    prompt = _prompt("survivor_judge", instruction=ctx.instruction, survivors="\n\n".join(items))
    res = llm.call("survivor_judge", prompt, max_tokens=8000)
    try:
        data = json.loads(_block(res.text, "verdicts_json"))
    except (json.JSONDecodeError, Exception):  # noqa: BLE001 - fall back to 'unspecified'
        return {}
    return {v["id"]: v for v in data if isinstance(v, dict) and "id" in v}


# --------------------------------------------------------------------------- harbor cross-check
def crosscheck(ctx: common.TaskCtx, n: int = 2) -> list[dict]:
    """Run n mutants through real `harbor run` (oracle agent applying the mutant patch) and compare
    Harbor's reward with the local verdict."""
    import shutil
    from .. import harbor_runner
    pool = ctx.extra.get("mutants") or []
    killed = [m for m in pool if m["killed"] and m["killed_by"] == "feature tests"]
    survived = [m for m in pool if not m["killed"]]
    picks = (killed[:1] + survived[:1] + killed[1:])[:n] if survived else killed[:n]
    out = []
    for m in picks:
        tdir = ctx.gdir / "mutation" / "xcheck" / m["id"] / "task"
        if tdir.parent.exists():
            shutil.rmtree(tdir.parent)
        shutil.copytree(ctx.task_dir, tdir)
        (tdir / "solution" / "solution.patch").write_text(_mutant_patch(ctx, m), encoding="utf-8", newline="\n")
        r = harbor_runner.run(tdir, "oracle", tdir.parent / "harbor", f"xcheck-{m['id']}")
        reward = r["rewards"][0] if r["rewards"] else None
        out.append({"id": m["id"], "operator": m["operator"], "line": m["line"], "local_killed": m["killed"],
                    "harbor_reward": reward, "harbor_killed": reward is not None and reward < 1.0,
                    "agree": reward is not None and (reward < 1.0) == m["killed"], "job_dir": r["job_dir"]})
    return out


def _mutant_patch(ctx, m) -> str:
    with tempfile.TemporaryDirectory(prefix="crucible-mx-") as tmp:
        wt = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(ctx.cfg.repo_path), str(wt)],
                       check=True)
        gitutil.git(wt, "checkout", "-q", ctx.cfg.base_commit)
        pf = Path(tmp) / "s.patch"
        pf.write_text(ctx.patch, encoding="utf-8", newline="\n")
        gitutil.git(wt, "apply", "--whitespace=nowarn", str(pf))
        (wt / m["path"]).write_text(m["source"], encoding="utf-8", newline="\n")
        gitutil.git(wt, "add", "-A")
        return gitutil.git(wt, "diff", "--cached", "--binary", ctx.cfg.base_commit)
