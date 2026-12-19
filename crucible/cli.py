"""Command line: python -m crucible <step>."""

from __future__ import annotations

import argparse
import json
import sys

from . import planner, repo_map
from .config import load_config


def cmd_setup(args) -> int:
    """Check the toolchain and make the local click clone (vendor/click) at the exact base commit (G4, G7)."""
    import shutil
    import subprocess
    from . import gitutil
    cfg = load_config()
    for tool, cmd in (("git", ["git", "--version"]), ("docker", ["docker", "version", "--format", "docker {{.Server.Version}}"]),
                      ("harbor", ["harbor", "--version"])):
        if not shutil.which(tool):
            print(f"missing: {tool} is not on PATH")
            return 1
        out = subprocess.run(cmd, capture_output=True, text=True)
        if out.returncode != 0:
            print(f"{tool} is not working: {(out.stderr or out.stdout).strip()[:300]}")
            return 1
        print(f"{tool:<7} {out.stdout.strip().splitlines()[0]}")
    print(f"python  {sys.version.split()[0]}")
    repo, r = cfg.repo_path, cfg.repo
    if not (repo / ".git").exists():
        print(f"cloning {r['url']} into {repo.relative_to(cfg.root).as_posix() if repo.is_relative_to(cfg.root) else repo}")
        repo.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", r["url"], str(repo)], check=True)
    if not gitutil.has_commit(repo, cfg.base_commit):
        gitutil.git(repo, "fetch", "-q", "--tags", "origin")
    gitutil.git(repo, "checkout", "-q", "--detach", cfg.base_commit)
    head, tag = gitutil.head(repo), gitutil.rev_parse(repo, cfg.base_tag)
    if head != cfg.base_commit or tag != cfg.base_commit:
        print(f"click HEAD {head}, tag {cfg.base_tag} -> {tag}; expected {cfg.base_commit}")
        return 1
    print(f"click   {cfg.base_tag} = {head} (clean: {gitutil.is_clean(repo)})")
    print("setup ok")
    return 0


def cmd_cleanroom(args) -> int:
    from . import cleanroom
    return 0 if cleanroom.run(load_config())["passed"] else 1


def cmd_map(args) -> int:
    cfg = load_config()
    idx = repo_map.load_or_build(cfg)
    n_cls = sum(len(m["classes"]) for m in idx["modules"].values())
    n_fn = sum(len(m["functions"]) for m in idx["modules"].values())
    print(f"repo map {idx['package']} @ {idx['commit']}: {len(idx['modules'])} modules, {n_cls} classes, "
          f"{n_fn} functions, {len(idx['exports'])} exports, {len(idx['tests'])} test files "
          f"({sum(idx['tests'].values())} test functions)")
    if args.summary:
        print(repo_map.summary(idx))
    return 0


def cmd_plan(args) -> int:
    cfg = load_config()
    result = planner.plan(cfg)
    print(planner.render(result))
    if args.verbose:
        print(json.dumps(result, indent=1))
    return 0 if result["all_novel"] and result["distinct_axes"] else 1


def cmd_check_llm(args) -> int:
    """One tiny live call per distinct configured model (not cached) to prove key + model ids work."""
    from .llm import LLM

    cfg = load_config()
    llm = LLM(cfg, replay=False)
    name, backend = llm.backend()
    ok = True
    for model in sorted(set(cfg.raw["models"].values())):
        try:
            out = backend(model, "", "Reply with exactly: OK", 16, 60)
            print(f"{model:<22} {name:<10} OK  reply={out['text'].strip()[:20]!r} usage={out.get('usage')}")
        except Exception as e:  # report and continue so every model is checked
            ok = False
            print(f"{model:<22} {name:<10} FAIL {type(e).__name__}: {str(e)[:300]}")
    return 0 if ok else 1


def cmd_build(args) -> int:
    from .pipeline import StepFailed, build_task

    cfg = load_config()
    try:
        s = build_task(cfg, args.task, matrix=not args.no_matrix)
    except StepFailed as e:
        print(f"FAILED at {e.step}:")
        for p in e.problems:
            print(f"  - {p}")
        return 1
    print(json.dumps({k: v for k, v in s.items() if k != "matrix"}, indent=1))
    if "matrix" in s:
        print("matrix:", {a: r["rewards"] for a, r in s["matrix"].items()})
    return 0


def cmd_usage(args) -> int:
    """Token totals from output/runs/llm_calls.jsonl (live calls only)."""
    cfg = load_config()
    path = cfg.runs_dir / "llm_calls.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    agg: dict = {}
    for r in rows:
        if not r.get("live"):
            continue
        a = agg.setdefault((r["role"], r["model"]), {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        a["calls"] += 1
        for k in ("input_tokens", "output_tokens"):
            a[k] += (r.get("usage") or {}).get(k) or 0
    for (role, model), a in sorted(agg.items()):
        print(f"{role:<18} {model:<20} calls={a['calls']:<3} in={a['input_tokens']:>8} out={a['output_tokens']:>7}")
    tot = {k: sum(a[k] for a in agg.values()) for k in ("calls", "input_tokens", "output_tokens")}
    print(f"TOTAL live calls={tot['calls']} input_tokens={tot['input_tokens']} output_tokens={tot['output_tokens']}")
    return 0


def cmd_gauntlet(args) -> int:
    from . import gauntlet
    cert = gauntlet.run(load_config(), args.task, harbor=not args.no_harbor)
    print(json.dumps({"task": cert["task_id"], "shipped": cert["shipped"], "gates": cert["gates"]}, indent=1))
    return 0 if cert["shipped"] else 1


def cmd_all(args) -> int:
    from . import factory
    res = factory.run_all(load_config(), args.axes or None)
    print(json.dumps(res, indent=1))
    return 0 if all(any(t["shipped"] for t in v) for v in res.values()) else 1


def cmd_demo(args) -> int:
    from . import demo
    cfg = load_config()
    done = [demo.capture(cfg, t) and t for t in args.tasks] if args.tasks else demo.capture_all(cfg)
    print("demo captured:", ", ".join(done))
    return 0


def cmd_calibrate(args) -> int:
    from . import calibrate
    rep = calibrate.run(load_config(), args.tasks or None, force=args.force)
    print(json.dumps({t: v.get("difficulty") for t, v in rep["tasks"].items()}, indent=1))
    return 0


def cmd_validate(args) -> int:
    """The official matrix (G15, G16) on every task in output/tasks/INDEX.json: nop -> 0.0, oracle -> 1.0."""
    from . import harbor_runner
    cfg = load_config()
    out_root = cfg.runs_dir / (args.out or "validate")
    idx = json.loads((cfg.output_dir / "tasks" / "INDEX.json").read_text(encoding="utf-8"))
    rows, ok = [], True
    for t in idx["tasks"]:
        tid = t["task_id"]
        if args.tasks and tid not in args.tasks and t.get("axis") not in args.tasks:
            continue
        row = {"task_id": tid}
        for agent, want in (("nop", 0.0), ("oracle", 1.0)):
            res = harbor_runner.run(cfg.output_dir / "tasks" / tid, agent, out_root / tid, agent)
            reward = (res["rewards"] or [None])[0]
            row[agent] = reward
            ok &= reward == want
        row["pass"] = row["nop"] == 0.0 and row["oracle"] == 1.0
        rows.append(row)
        print(f"{tid:<40} nop={row['nop']}  oracle={row['oracle']}  {'PASS' if row['pass'] else 'FAIL'}", flush=True)
    (out_root / "matrix.json").write_text(json.dumps({"tasks": rows, "passed": ok}, indent=1) + "\n", encoding="utf-8")
    print(f"matrix {sum(r['pass'] for r in rows)}/{len(rows)} {'PASS' if ok else 'FAIL'}  ({out_root.relative_to(cfg.root).as_posix()}/matrix.json)")
    return 0 if ok else 1


def cmd_report(args) -> int:
    from . import report
    print(json.dumps(report.build(load_config()), indent=1))
    return 0


def cmd_site(args) -> int:
    from . import site
    print(site.build(load_config()))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="crucible")
    sub = p.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("setup", help="check git, docker, harbor; clone click at the base commit into vendor/click")
    st.set_defaults(func=cmd_setup)
    cr = sub.add_parser("cleanroom", help="fresh clone, no API key, REPLAY=1: regenerate, compare bytes, rerun the matrix")
    cr.set_defaults(func=cmd_cleanroom)
    m = sub.add_parser("map", help="build the AST repo index (cached)")
    m.add_argument("--summary", action="store_true")
    m.set_defaults(func=cmd_map)
    pl = sub.add_parser("plan", help="load axes and novelty-pre-check every seed")
    pl.add_argument("-v", "--verbose", action="store_true")
    pl.set_defaults(func=cmd_plan)
    c = sub.add_parser("check-llm", help="one tiny live call per configured model")
    c.set_defaults(func=cmd_check_llm)
    b = sub.add_parser("build", help="build one task end to end")
    b.add_argument("task")
    b.add_argument("--no-matrix", action="store_true")
    b.set_defaults(func=cmd_build)
    g = sub.add_parser("gauntlet", help="10-check gauntlet + repair loop + certificate.json")
    g.add_argument("task")
    g.add_argument("--no-harbor", action="store_true", help="skip the official harbor runs")
    g.set_defaults(func=cmd_gauntlet)
    al = sub.add_parser("all", help="build + gauntlet every axis, with backup-seed fallback")
    al.add_argument("axes", nargs="*", help="axis letters (default: all)")
    al.set_defaults(func=cmd_all)
    u = sub.add_parser("usage", help="live LLM token usage so far")
    u.set_defaults(func=cmd_usage)
    d = sub.add_parser("demo", help="capture each shipped task's demo before/after the patch (no LLM)")
    d.add_argument("tasks", nargs="*", help="task ids (default: every shipped task)")
    d.set_defaults(func=cmd_demo)
    ca = sub.add_parser("calibrate", help="blind solvers (Sonnet, Haiku) attempt each task once via Harbor")
    ca.add_argument("tasks", nargs="*", help="task ids (default: every shipped task)")
    ca.add_argument("--force", action="store_true", help="redo tasks already calibrated")
    ca.set_defaults(func=cmd_calibrate)
    r = sub.add_parser("report", help="INDEX.json, summary, guideline checklist and docs/VALIDATION.md from the reports")
    r.set_defaults(func=cmd_report)
    v = sub.add_parser("validate", help="official harbor matrix on every shipped task: nop 0.0, oracle 1.0")
    v.add_argument("tasks", nargs="*", help="task ids or axis letters (default: every shipped task)")
    v.add_argument("--out", help="folder under output/runs (default: validate)")
    v.set_defaults(func=cmd_validate)
    s = sub.add_parser("site",help="generate site/ (index.html, assets/, data.js) from the reports")
    s.set_defaults(func=cmd_site)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
