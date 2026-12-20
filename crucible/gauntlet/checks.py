"""Mechanical gauntlet checks: 1 static (+ isolation audit), 6 novelty, 7 traceability,
9 diversity, 10 technique coverage. No LLM, no Docker."""

from __future__ import annotations

import json
import os
import re
import tomllib
from itertools import combinations

from .. import generator, planner, repo_map, techniques
from . import common
from .mutation import patched_sources

NET_IMPORT = re.compile(r"^\s*(import|from)\s+(socket|urllib|requests|http|httpx|aiohttp)\b", re.M)
NET_SHELL = re.compile(r"\b(curl|wget|pip install|git fetch|git clone)\b")
SECRETS = [re.compile(p) for p in (r"sk-ant-[A-Za-z0-9_-]{10,}", r"AKIA[0-9A-Z]{16}", r"ghp_[A-Za-z0-9]{20,}",
                                    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                                    r"(?i)(api[_-]?key|secret|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]")]
REQUIRED_FILES = ("instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh",
                  "solution/solution.patch", "tests/test.sh", "tests/grade.py", "tests/fail_to_pass.json",
                  "tests/pass_to_pass.json")


def _item(name: str, ok: bool, detail="") -> dict:
    return {"check": name, "ok": bool(ok), "detail": detail}


# --------------------------------------------------------------------------- 1 static
def static(ctx: common.TaskCtx) -> dict:
    t = ctx.task_dir
    items = []
    missing = [f for f in REQUIRED_FILES if not (t / f).exists()]
    items.append(_item("package files present", not missing, missing))
    try:
        toml = tomllib.loads((t / "task.toml").read_text(encoding="utf-8"))
        md = toml.get("metadata", {})
        ok = (toml.get("schema_version") == "1.4" and "task" in toml and "verifier" in toml
              and toml["verifier"].get("network_mode") == "no-network")
        items.append(_item("task.toml schema (1.4, verifier no-network)", ok))
        sha = md.get("base_commit", "")
        items.append(_item("base_commit is a 40-char SHA equal to the configured base",
                           re.fullmatch(r"[0-9a-f]{40}", sha) and sha == ctx.cfg.base_commit, sha))
        for k in ("repo", "repo_url", "base_tag", "license", "axis"):
            items.append(_item(f"metadata.{k} present", bool(md.get(k)), md.get(k)))
    except (tomllib.TOMLDecodeError, OSError) as e:
        items.append(_item("task.toml parses", False, str(e)))
    docker = (t / "environment" / "Dockerfile").read_text(encoding="utf-8")
    items.append(_item("Dockerfile asserts base SHA and pins base image by digest",
                       ctx.cfg.base_commit in docker and "rev-parse HEAD" in docker and "@sha256:" in docker))
    tests_text = "\n".join(p.read_text(encoding="utf-8") for p in sorted((t / "tests").rglob("*.py")))
    hits = sorted({m.group(2) for m in NET_IMPORT.finditer(tests_text)})
    items.append(_item("no network use in tests (socket/urllib/requests/http)", not hits, hits))
    sh = (t / "tests" / "test.sh").read_text(encoding="utf-8")
    items.append(_item("test.sh makes no network calls", not NET_SHELL.search(sh),
                       NET_SHELL.findall(sh)))
    words = sorted({m.group(0).lower() for m in generator.BUGFIX_WORDS.finditer(ctx.instruction)})
    items.append(_item("no bug-fix wording in instruction.md", not words, words))
    paths = sorted(set(re.findall(r"^diff --git a/(\S+) b/", ctx.patch, re.M)))
    items.append(_item("solution touches only source files (never tests)",
                       paths and all(p.startswith(ctx.cfg.repo["source_dir"] + "/") for p in paths), paths))
    leaked = []
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    for p in sorted(t.rglob("*")):
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="replace")
            if any(rx.search(text) for rx in SECRETS) or (key and key in text):
                leaked.append(str(p.relative_to(t)))
    items.append(_item("no credentials in the package", not leaked, leaked))
    iso = isolation_audit(ctx)
    items.append(_item("isolation audit: no solution line in examiner / decoy-writer prompts", iso["ok"], iso))
    return {"passed": all(i["ok"] for i in items), "items": items}


def isolation_audit(ctx: common.TaskCtx) -> dict:
    """Scan every cached examiner, decoy-writer and sufficiency-judge request. None may contain a
    line that the solution patch added (lines that also exist in base source are ignored)."""
    base_src = "\n".join(generator.source_files(ctx.cfg, ctx.axis["target_files"]).values())
    added = {ln[1:].strip() for ln in ctx.patch.splitlines()
             if ln.startswith("+") and not ln.startswith("+++")}
    allowed = base_src + ctx.instruction + "\n".join(ctx.spec.get("public_api", []))  # examiner may see these
    probes = sorted(a for a in added if len(a) >= 25 and a not in allowed)
    checked, violations = [], []
    for f in sorted((ctx.cfg.cache_dir / "llm").rglob("*.json")):
        entry = json.loads(f.read_text(encoding="utf-8"))
        if entry.get("role") not in ("examiner", "decoy_writer", "sufficiency_judge"):
            continue
        prompt = entry.get("request", {}).get("prompt", "")
        if entry["role"] == "sufficiency_judge":
            # the fairness judge is given the examiner's tests by design (they were audited at the examiner
            # call); audit the rest of its prompt. Without this the result depended on cache order (fix-5).
            prompt = re.sub(r"## Test modules\n.*?(?=\n## Output format)", "", prompt, flags=re.S)
        # only calls that belong to this task (they embed its instruction.md)
        if ctx.instruction.strip()[:200] not in prompt:
            continue
        hits = [p for p in probes if p in prompt]
        checked.append({"role": entry["role"], "key": entry["key"][:12],
                        "files_given": sorted(entry.get("request", {}).get("files", {}))})
        if hits:
            violations.append({"role": entry["role"], "key": entry["key"][:12], "lines": hits[:3]})
    return {"ok": not violations and bool(checked), "solution_lines_probed": len(probes),
            "calls_checked": checked, "violations": violations}


# --------------------------------------------------------------------------- 6 novelty
def novelty(ctx: common.TaskCtx) -> dict:
    cfg = ctx.cfg
    seed = next(s for a in cfg.taxonomy["axes"] for s in (a["primary"], a["backup"]) if s["id"] == ctx.task_id)
    base_idx = repo_map.load_or_build(cfg)
    up = planner.fetch_upstream(cfg)
    r = cfg.repo
    up_idx = repo_map.index_from_sources(up["sources"], up["sha"], r["source_dir"], r["package"])
    pre = planner.check_seed(seed, base_idx, up_idx, up["sources"])
    # the solution must really introduce what the seed promised
    srcs = repo_map.read_sources(cfg.repo_path, cfg.base_commit, r["source_dir"])
    changed = sorted(set(re.findall(r"^diff --git a/(\S+) b/", ctx.patch, re.M)))
    srcs.update(patched_sources(cfg, ctx.patch, changed))
    new_idx = repo_map.index_from_sources(srcs, "patched", r["source_dir"], r["package"])
    nov = seed.get("novelty", {})
    introduced = {s: repo_map.resolve(new_idx, s) for s in nov.get("symbols", []) + nov.get("attributes", [])}
    introduced |= {p: repo_map.has_param(new_idx, p) for p in nov.get("params", [])}
    new_public = sorted(repo_map.public_symbols(new_idx) - repo_map.public_symbols(base_idx))
    up_public = repo_map.public_symbols(up_idx)
    return {
        "upstream_sha": up["sha"],
        "absent_at_base_and_upstream": pre["novel"],
        "conflicts": pre["conflicts"],
        "introduced_by_solution": introduced,
        "new_public_symbols": new_public,
        "new_public_symbols_on_upstream": sorted(set(new_public) & up_public),
        "keyword_hits_upstream": len(pre["keyword_hits"]),
        "passed": pre["novel"] and all(introduced.values()) and not (set(new_public) & up_public),
    }


# --------------------------------------------------------------------------- 7 + 10
def _tests_by_function(ctx: common.TaskCtx) -> list[dict]:
    out = []
    for name, src in ctx.feature_sources().items():
        for fn in common.test_functions(src):
            out.append(fn | {"module": name})
    return out


def traceability(ctx: common.TaskCtx) -> dict:
    fns = _tests_by_function(ctx)
    unmapped = [f["name"] for f in fns if f["req"] not in ctx.req_ids]
    per_req = {r: sum(1 for f in fns if f["req"] == r) for r in ctx.req_ids}
    nodes_per_req: dict[str, int] = {r: 0 for r in ctx.req_ids}
    for t in ctx.f2p:
        r = common.req_of_nodeid(t)
        if r in nodes_per_req:
            nodes_per_req[r] += 1
    uncovered = [r for r, n in per_req.items() if n == 0]
    covered = len(ctx.req_ids) - len(uncovered)
    mapped = len(fns) - len(unmapped)
    return {
        "reqs": len(ctx.req_ids), "reqs_with_tests": covered,
        "test_functions": len(fns), "test_functions_mapped": mapped, "test_cases": len(ctx.f2p),
        "req_coverage": round(covered / len(ctx.req_ids), 4) if ctx.req_ids else 0,
        "test_mapping": round(mapped / len(fns), 4) if fns else 0,
        "functions_per_req": per_req, "cases_per_req": nodes_per_req,
        "uncovered_reqs": uncovered, "unmapped_tests": unmapped,
        "passed": not uncovered and not unmapped and bool(fns),
    }


def technique_coverage(ctx: common.TaskCtx) -> dict:
    fns = _tests_by_function(ctx)
    have = {(f["req"], f["technique"]) for f in fns}
    have |= techniques.covered_pairs(ctx.spec.get("technique_models", []))
    matrix, missing = {}, []
    for r in ctx.spec["reqs"]:
        row = {}
        for t in generator.TECHNIQUES:
            labelled = t in r["techniques"]
            n = sum(1 for f in fns if f["req"] == r["id"] and f["technique"] == t)
            row[t] = {"labelled": labelled, "tests": n, "covered": (r["id"], t) in have}
            if labelled and (r["id"], t) not in have:
                missing.append(f"{r['id']} / {t}")
        matrix[r["id"]] = row
    labelled = sum(len(r["techniques"]) for r in ctx.spec["reqs"])
    return {"techniques": list(generator.TECHNIQUES), "matrix": matrix, "labelled_pairs": labelled,
            "covered_pairs": labelled - len(missing),
            "coverage": round((labelled - len(missing)) / labelled, 4) if labelled else 0,
            "missing": missing, "passed": not missing,
            "techniques_used": sorted({f["technique"] for f in fns if f["technique"]}
                                      | {t for _, t in techniques.covered_pairs(ctx.spec.get("technique_models", []))})}


# --------------------------------------------------------------------------- 9 diversity
def _fingerprint(cfg, task_id: str) -> dict | None:
    work = cfg.runs_dir / task_id
    if not (work / "spec.json").exists() or not (work / "solution.patch").exists():
        return None
    spec = json.loads((work / "spec.json").read_text(encoding="utf-8"))
    patch = (work / "solution.patch").read_text(encoding="utf-8")
    plan = json.loads((cfg.reports_dir / "plan.json").read_text(encoding="utf-8"))
    axis = next(a for a in plan["axes"] if a["task_id"] == task_id)
    words = lambda s: {w for w in re.findall(r"[a-z_]{4,}", s.lower())}  # noqa: E731
    return {
        "axis": axis["axis"], "kind": axis["kind"],
        "files": set(re.findall(r"^diff --git a/(\S+) b/", patch, re.M)),
        "symbols": {s.split("(")[0].strip() for s in spec.get("public_api", [])},
        "reqs": set().union(*(words(r["title"]) for r in spec["reqs"])),
    }


def _jac(a: set, b: set) -> float:
    return round(len(a & b) / len(a | b), 4) if a | b else 0.0


def diversity(cfg, task_ids: list[str]) -> dict:
    fps = {t: fp for t in task_ids if (fp := _fingerprint(cfg, t))}
    pairs = []
    for a, b in combinations(sorted(fps), 2):
        fa, fb = fps[a], fps[b]
        sim = {k: _jac(fa[k], fb[k]) for k in ("files", "symbols", "reqs")}
        sim["overall"] = round(sum(sim.values()) / 3, 4)
        pairs.append({"a": a, "b": b, **sim})
    axes = [fp["axis"] for fp in fps.values()]
    return {"tasks": sorted(fps), "pairs": pairs,
            "max_overall_similarity": max((p["overall"] for p in pairs), default=None),
            "mean_overall_similarity": round(sum(p["overall"] for p in pairs) / len(pairs), 4) if pairs else None,
            "distinct_axes": len(set(axes)) == len(axes), "axes": sorted(axes),
            "note": "report-only score; similarity = Jaccard over files touched, public symbols and REQ-title words"
                    + ("" if pairs else " (needs 2+ tasks)")}
