"""Plan step: load the variation axes and novelty-pre-check each seed (G5, G8).

For every axis the primary seed is checked first; if it is not novel the backup seed is used.
A seed is novel when every symbol / parameter / attribute it intends to add is absent both at the
base commit and on upstream `main`. Keyword hits in upstream source and changelog are recorded as
warnings for a human to read, they do not reject a seed.

Upstream `main` is fetched at pipeline time; the sha and a gzipped snapshot of the upstream source
and changelog are stored in cache/upstream/ so the check replays offline (REPLAY=1)."""

from __future__ import annotations

import gzip
import json
import re
import time

from . import gitutil, repo_map
from .config import Config, is_replay

CHANGELOG_CANDIDATES = ("CHANGES.rst", "CHANGES.md")


class PlanError(RuntimeError):
    pass


# --------------------------------------------------------------------------- upstream snapshot
def _upstream_dir(cfg: Config):
    return cfg.cache_dir / "upstream"


def fetch_upstream(cfg: Config) -> dict:
    """Fetch upstream main (or reuse the locked snapshot in REPLAY mode).

    Returns {"sha", "branch", "fetched_at", "sources": {path: text}}."""
    d = _upstream_dir(cfg)
    lock_path = d / "LOCK.json"
    if is_replay() or (lock_path.exists() and cfg.raw.get("planner", {}).get("reuse_upstream_lock")):
        if not lock_path.exists():
            raise PlanError("REPLAY=1 but cache/upstream/LOCK.json is missing")
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        snap = d / f"{lock['sha']}.src.json.gz"
        lock["sources"] = json.loads(gzip.decompress(snap.read_bytes()))
        lock["mode"] = "replayed snapshot"
        return lock

    repo = cfg.repo_path
    r = cfg.repo
    sha = gitutil.fetch_branch(repo, r["url"], r["upstream_branch"])
    sources = repo_map.read_sources(repo, sha, r["source_dir"])
    for name in CHANGELOG_CANDIDATES:
        try:
            sources[name] = gitutil.show(repo, sha, name)
        except gitutil.GitError:
            pass
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{sha}.src.json.gz").write_bytes(
        gzip.compress(json.dumps(sources, sort_keys=True).encode("utf-8"), mtime=0))
    lock = {"sha": sha, "branch": r["upstream_branch"], "url": r["url"],
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (d / "LOCK.json").write_text(json.dumps(lock, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lock["sources"] = sources
    lock["mode"] = "fetched live"
    return lock


# --------------------------------------------------------------------------- novelty
def check_seed(seed: dict, base_idx: dict, up_idx: dict, up_sources: dict[str, str]) -> dict:
    nov = seed.get("novelty", {})
    conflicts: list[dict] = []
    for where, idx in (("base", base_idx), ("upstream", up_idx)):
        for sym in nov.get("symbols", []) + nov.get("attributes", []):
            if repo_map.resolve(idx, sym):
                conflicts.append({"where": where, "kind": "symbol", "name": sym})
        for p in nov.get("params", []):
            if repo_map.has_param(idx, p):
                conflicts.append({"where": where, "kind": "param", "name": p})
    warnings = []
    for pattern in nov.get("keywords", []):
        rx = re.compile(pattern, re.IGNORECASE)
        for path, text in sorted(up_sources.items()):
            for lineno, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    warnings.append({"keyword": pattern, "path": path, "line": lineno,
                                     "text": line.strip()[:160]})
    checked = (len(nov.get("symbols", [])) + len(nov.get("attributes", [])) + len(nov.get("params", [])))
    return {
        "id": seed["id"],
        "novel": not conflicts and checked > 0,
        "items_checked": checked,
        "conflicts": conflicts,
        "keyword_hits": warnings,
    }


def plan(cfg: Config) -> dict:
    repo = cfg.repo_path
    if not is_replay():
        head = gitutil.head(repo)
        if head != cfg.base_commit:
            raise PlanError(f"{repo} HEAD is {head}, expected base commit {cfg.base_commit} "
                            f"(git -C {repo} checkout {cfg.base_tag})")
        tag_sha = gitutil.rev_parse(repo, cfg.base_tag)
        if tag_sha != cfg.base_commit:
            raise PlanError(f"tag {cfg.base_tag} resolves to {tag_sha}, crucible.yaml says {cfg.base_commit}")

    base_idx = repo_map.load_or_build(cfg)
    up = fetch_upstream(cfg)
    r = cfg.repo
    up_idx = repo_map.index_from_sources(up["sources"], up["sha"], r["source_dir"], r["package"])

    axes_out = []
    for axis in cfg.taxonomy["axes"]:
        results = {"primary": check_seed(axis["primary"], base_idx, up_idx, up["sources"])}
        chosen = "primary"
        if not results["primary"]["novel"]:
            results["backup"] = check_seed(axis["backup"], base_idx, up_idx, up["sources"])
            chosen = "backup" if results["backup"]["novel"] else None
        seed = axis[chosen] if chosen else None
        axes_out.append({
            "axis": axis["axis"],
            "kind": axis["kind"],
            "chosen": chosen,
            "task_id": seed["id"] if seed else None,
            "title": seed["title"] if seed else None,
            "seed": seed["seed"] if seed else None,
            "target_files": seed.get("target_files", []) if seed else [],
            "novelty": results,
        })

    kinds = [a["kind"] for a in axes_out]
    result = {
        "repo": r["name"],
        "base_tag": cfg.base_tag,
        "base_commit": cfg.base_commit,
        "upstream": {"branch": up["branch"], "sha": up["sha"], "fetched_at": up["fetched_at"]},
        "axes": axes_out,
        "all_novel": all(a["chosen"] for a in axes_out),
        "distinct_axes": len(set(kinds)) == len(kinds),
    }
    out = cfg.reports_dir / "plan.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return result


def render(result: dict) -> str:
    up = result["upstream"]
    lines = [f"Plan for {result['repo']} @ {result['base_tag']} ({result['base_commit']})",
             f"Upstream {up['branch']} checked: {up['sha']} (fetched {up['fetched_at']})", ""]
    for a in result["axes"]:
        nov = a["novelty"][a["chosen"]] if a["chosen"] else a["novelty"]["primary"]
        status = "NOVEL" if a["chosen"] else "NOT NOVEL"
        lines.append(f"[{a['axis']}] {a['kind']:<27} {a['task_id'] or '-':<38} {status} "
                     f"({nov['items_checked']} items, {len(nov['conflicts'])} conflicts, "
                     f"{len(nov['keyword_hits'])} keyword hits) using {a['chosen']}")
        for c in a["novelty"]["primary"]["conflicts"]:
            lines.append(f"      primary conflict: {c}")
    lines.append("")
    lines.append(f"all novel: {result['all_novel']}   distinct axes: {result['distinct_axes']}")
    return "\n".join(lines)
