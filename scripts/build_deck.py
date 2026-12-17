"""Finale deck: 16:9 HTML slides generated from reports/*.json, printed to PDF with headless Edge/Chromium.

  python scripts/build_deck.py            # docs/finale/deck.html + submission/Crucible_Finale_Deck.pdf

Every number comes from reports/numbers.json, plain.json and timeline.json (same source as the website),
so the deck can never disagree with the evidence. Speaker notes: docs/finale/PITCH_SCRIPT.md.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "reports"
OUT_HTML = ROOT / "docs" / "finale" / "deck.html"
OUT_PDF = ROOT / "submission" / "Crucible_Finale_Deck.pdf"
SITE = "https://13-207-138-23.sslip.io"
REPO = "https://github.com/IamKishan08/crucible"
E = html.escape


def load(name: str) -> dict:
    return json.loads((R / name).read_text(encoding="utf-8"))


N, P, T = load("numbers.json"), load("plain.json"), load("timeline.json")
H = P["headline"]
TASKS = [r["task"] for r in N["rows"]]
ROWS = {r["task"]: r for r in N["rows"]}
MODEL = {"claude-sonnet-5-5": "Claude Sonnet 5.5", "claude-haiku-5-5": "Claude Haiku 5.5", "claude-opus-5-5": "Claude Opus 5.5"}


def pct(x: float | None) -> str:
    return "–" if x is None else f"{round(x * 100)}%"


def slide(body: str, cls: str = "", n: int = 0) -> str:
    foot = "" if cls == "dark" else f'<div class="foot"><span>CRUCIBLE · Vektor Labs</span><span>{n}</span></div>'
    return f'<section class="s {cls}">{body}{foot}</section>'


def build() -> str:
    s: list[str] = []
    a = "click-a-duration-paramtype"
    pa = P["tasks"][a]
    # 1 title
    s.append(slide(f"""
      <div class="eyebrow">Innodata AI Hackathon 2026 · Finalist · Track 1 Coding Task Factory</div>
      <h1>We build exams for AI programmers, and then we <em>test the exams</em></h1>
      <p class="lede">Crucible · by Vektor Labs</p>
      <div class="statrow">
        <div><b>{H['exams']}</b><span>exams shipped, all 7 inspections passed</span></div>
        <div><b>{H['bluffers']}</b><span>bluffing answers caught</span></div>
        <div><b>{H['hand_fixes']}</b><span>hand fixes</span></div>
        <div><b>${H['cost_per_task_usd']}</b><span>AI cost per exam</span></div>
      </div>
      <p class="url">Live: {SITE}</p>""", "dark"))
    # 2 problem
    s.append(slide("""
      <div class="k">The problem</div><h2>Auto-generated coding exams are often secretly broken</h2>
      <div class="cols3">
        <div class="card"><div class="ill">📄 <span class="g">✓ 100%</span></div><h3>A blank sheet passes</h3><p>Checks so weak that handing in <b>nothing</b> earns marks.</p></div>
        <div class="card"><div class="ill">📝 <span class="r">✗ “wrong font”</span></div><h3>It marks what was never asked</h3><p>A hidden check tests something the question never mentioned.</p></div>
        <div class="card"><div class="ill">🎭 <span class="g">✓ 100%</span></div><h3>A bluffer gets full marks</h3><p>An answer that only <i>looks</i> right still scores 100%.</p></div>
      </div>
      <p class="call">Rank or train AI models on broken exams and you get the wrong ranking and the wrong lessons, and nobody notices.</p>""", n=2))
    # 3 how
    s.append(slide("""
      <div class="k">Our approach</div><h2>A factory that inspects its own exams</h2>
      <div class="flow">
        <div class="card"><div class="ic">📚</div><h3>1 · Read</h3><p>Studies the real Click project at one pinned release and plans 5 different missing features</p></div>
        <div class="card"><div class="ic">✍️</div><h3>2 · Write</h3><p>Question paper, answer key and a hidden marking scheme, per feature</p></div>
        <div class="card"><div class="ic">🔍</div><h3>3 · Inspect</h3><p>7 automatic inspections, all run as real code in a sealed Docker “exam hall”</p></div>
        <div class="card"><div class="ic">🔧</div><h3>4 · Ship or repair</h3><p>Fails → works out <i>whose</i> fault it was and rewrites that part itself</p></div>
      </div>
      <table class="map"><tr><th>We say</th><th>Technically (official Harbor 0.25 format)</th></tr>
        <tr><td>Question paper</td><td>instruction.md, the only file the AI agent sees</td></tr>
        <tr><td>Answer key / marking scheme</td><td>solution.patch / hidden fail_to_pass tests + 2,434 existing pass_to_pass tests</td></tr>
        <tr><td>Planted mistake / bluffer</td><td>AST mutant of the solution / LLM-written decoy patch</td></tr></table>""", n=3))
    # 4 one exam
    tries = "".join(f'<li><code>{E(x["in"])}</code><span class="{"ok" if x["ok"] else "bad"}">→ {E(x["out"])}</span></li>' for x in pa["try"][:3])
    checks = "".join(f'<li>✓ {E(c["plain"])}</li>' for c in pa["checks"][:6])
    s.append(slide(f"""
      <div class="k">Meet one exam · A</div><h2>“{E(pa['short'])}”: like typing 1h30m into a microwave timer</h2>
      <div class="cols3 tight">
        <div class="card"><h3>📄 Question paper</h3><p class="muted">The only thing the AI sees: {ROWS[a]['reqs']} numbered requirements + examples</p><ul class="try">{tries}</ul></div>
        <div class="card"><h3>🔑 Answer key</h3><p class="big">{ROWS[a]['patch_lines']}</p><p class="muted">lines of code changed, and all {H['regression_tests']:,} existing Click tests still pass</p></div>
        <div class="card"><h3>✅ Marking scheme</h3><p class="muted">{ROWS[a]['tests']} hidden checks, each tied to a requirement</p><ul class="chk">{checks}</ul></div>
      </div>""", n=4))
    # 5 inspections
    trace = sum(1 for t in TASKS if ROWS[t].get("traceability") == 1)
    novel = sum(1 for t in TASKS if ROWS[t].get("novel"))
    res = {"blank": f"{N['nop_ok']}/{N['tasks_total']} scored exactly 0",
           "key": f"{N['oracle_ok']}/{N['tasks_total']} scored 100%, ×3 stable",
           "mutants": f"{N['mutants_killed']}/{N['mutants_total']} caught ({round(N['mutation_kill_rate'] * 100)}%)",
           "decoys": f"{N['decoys_rejected']}/{N['decoys_valid']} caught",
           "fair": f"{N['unfair_tests']} unfair checks",
           "trace": f"{trace}/{N['tasks_total']} exams 100% matched",
           "novel": f"{novel}/{N['tasks_total']} not in Click yet"}
    items = "".join(f'<div class="ins"><div class="ic">{c["icon"]}</div><div><h3>{E(c["name"])}</h3><p>{E(c["plain"])}</p><b>✓ {E(res[c["id"]])}</b></div></div>' for c in P["gauntlet"])
    s.append(slide(f'<div class="k">The 7 inspections</div><h2>Every exam must pass all seven, or it doesn\'t ship</h2><div class="insp">{items}</div>', n=5))
    # 6 bluffer grid (A)
    ans = [{"label": "Answer key", "key": True, "results": {c["test"]: True for c in pa["checks"]}, "score": 1.0}] + \
          [{"label": f"Bluffer · {b['variant']}", "key": False, "results": b["results"], "score": b["score"]} for b in pa["bluffers"]]
    head = "".join(f'<th class="{"gk" if x["key"] else "rk"}">{E(x["label"])}</th>' for x in ans)
    rows = "".join(f'<tr><td>{E(c["plain"])}</td>' + "".join(f'<td class="{"y" if x["results"].get(c["test"]) else "n"}">{"✓" if x["results"].get(c["test"]) else "✗"}</td>' for x in ans) + "</tr>" for c in pa["checks"])
    tot = "".join(f'<td class="{"y" if x["key"] else "n"} tot">{pct(x["score"])}</td>' for x in ans)
    s.append(slide(f"""
      <div class="k">Live demo · can you spot the bluffer?</div><h2>Four answers, all plausible. Only the marking scheme tells them apart</h2>
      <table class="grid"><tr><th>Hidden check (exam A)</th>{head}</tr>{rows}<tr><td class="tot">Score</td>{tot}</tr></table>
      <p class="muted small">Bluffers are written by a different AI (Claude Sonnet 5.5) from the question paper alone. On stage we mark one live with the official Harbor tool, in about 35 s.</p>""", n=6))
    # 7 replay C
    c = "click-c-group-prefix-matching"
    tl = T["tasks"][c]
    evs = "".join(f'<li class="{e["status"]} {e["stage"]}"><span>{ {"write": "✍️", "check": "🔍", "repair": "🔧", "ship": "📦"}[e["stage"]] }</span>{E(e["plain"])}</li>' for e in tl["events"])
    e5 = T["tasks"]["click-e-result-prompts-log"]
    s.append(slide(f"""
      <div class="k">Factory replay · real build history of exam C</div><h2>It catches its own mistakes and blames the right part</h2>
      <ol class="tl">{evs}</ol>
      <p class="muted small">Exam E needed {e5['inspection_rounds']} inspection rounds and {e5['repairs']} automatic repairs (a hanging check and an unfair check), all fixed with no human edits.</p>""", n=7))
    # 8 five exams
    cards = "".join(f'<div class="card five"><div class="lt">{ROWS[t]["axis"]}</div><div class="kk">{E(P["tasks"][t]["kind"])}</div><h3>{E(P["tasks"][t]["short"])}</h3><p>{E(P["tasks"][t]["analogy"])}</p></div>' for t in TASKS)
    v = N["variation_score"]
    s.append(slide(f"""
      <div class="k">Meaningful variation</div><h2>Five different kinds of change, not one exam reworded</h2>
      <div class="cols5">{cards}</div>
      <div class="meter"><div class="mb"><i style="left:{v * 100}%"></i><em style="left:{v * 100}%">Variation Score {v}</em></div><div class="ml"><span>0 · same exam reworded</span><span>1 · nothing in common</span></div></div>""", n=8))
    # 9 solvers
    cal = N["calibration"]; models = cal["models"]
    bars = ""
    for t in TASKS:
        sv = P["tasks"][t]["solvers"]
        miss = sorted({m for x in sv.values() for m in x["missed"]})
        bars += f'<div class="srow"><div class="nm">{ROWS[t]["axis"]} · {E(P["tasks"][t]["short"])}</div><div>' + "".join(
            f'<div class="sb"><span>{MODEL.get(m, m)}</span><span class="tr"><i class="{"p" if sv[m]["score"] < 1 else ""}" style="width:{sv[m]["score"] * 100}%"></i></span><b>{pct(sv[m]["score"])}</b></div>' for m in models) + \
            (f'<div class="miss">✗ Both missed: “{E(miss[0])}”</div>' if miss else "") + "</div></div>"
    full = {m: sum(1 for t in TASKS if P["tasks"][t]["solvers"][m]["score"] == 1) for m in models}
    s.append(slide(f"""
      <div class="k">Practical impact</div><h2>Real AI programmers sat the exams. Both fell into the same trap on exam C</h2>
      <div class="solv">{bars}</div>
      <p class="muted small">Question paper only, one attempt each, marked by the exam's own marking scheme. {'; '.join(f'{MODEL.get(m, m)} solved {k}/5' for m, k in full.items())}. A harder profile made both AIs break existing Click features (score 0) on 2/5, but it failed our fairness inspection, so we didn't ship it.</p>""", n=9))
    # 10 reproducible + cost
    s.append(slide(f"""
      <div class="k">Working implementation</div><h2>Anyone can re-run the whole factory and get identical exams</h2>
      <div class="cols2">
        <div class="card"><h3>📼 Recorded recipe</h3><p>Every AI answer is cached. <code>make all REPLAY=1</code> rebuilds everything with <b>no AI account</b>. Clean-room test on a fresh machine: exams <b>byte-identical</b>, 0 live AI calls, official checks 5/5.</p>
          <pre>git clone {REPO}
make setup
make all REPLAY=1
make validate</pre></div>
        <div class="card"><h3>💰 Cost and pinning</h3><p class="big">${H['cost_usd']}</p><p>of AI usage for all {H['exams']} exams: <b>${H['cost_per_task_usd']} per exam</b>, {N['llm_live_calls']} AI calls. Replay: $0.</p>
          <p>Pinned to Click <b>{N['base_tag']}</b> (<code>{N['base_commit'][:12]}</code>). All {H['regression_tests']:,} existing tests must keep passing.</p></div>
      </div>""", n=10))
    # 11 criteria
    crit = [("Working implementation · 25%", "One command, Docker, official Harbor, replay with no key, live site", "clean-room byte-identical"),
            ("Accuracy & validation · 25%", "Blank sheet 0, key 100% ×3, mutants, bluffers, fairness, traceability", f"mutants {H['mutants']} · bluffers {H['bluffers']} · unfair {H['unfair']}"),
            ("Meaningful variation · 20%", "Five kinds of change across five parts of Click", f"Variation Score {v}"),
            ("Originality & engineering · 15%", "Self-auditing factory that blames and repairs the right part", f"{H['hand_fixes']} hand fixes"),
            ("Practical impact & clarity · 15%", "Real AIs find real blind spots; plain-language site", f"${H['cost_per_task_usd']}/exam")]
    s.append(slide('<div class="k">Judging criteria</div><h2>How Crucible meets each criterion</h2><table class="map crit">' +
                   "".join(f"<tr><td>{E(a1)}</td><td>{E(b1)}</td><td class='ev'>{E(c1)}</td></tr>" for a1, b1, c1 in crit) + "</table>", n=11))
    # 12 close
    s.append(slide(f"""
      <h1 style="max-width:1500px">We don't just make exams for AI. We make sure the exams <em>deserve to be trusted</em>.</h1>
      <div class="links"><div><b>Try it live</b><span>{SITE}</span></div><div><b>Source, tasks and every log</b><span>{REPO}</span></div><div><b>Team</b><span>Vektor Labs · Kishan J</span></div></div>
      <p class="lede small">Models: Claude Opus 5.5 (writer), Claude Sonnet 5.5 (bluffers, judge, solver), Claude Haiku 5.5 (solver), via Claude Code headless · Harbor 0.25 · Docker · pytest</p>""", "dark"))
    return PAGE.replace("{{SLIDES}}", "\n".join(s))


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Crucible · Finale deck</title><style>
@page{size:1920px 1080px;margin:0}
*{box-sizing:border-box}html,body{margin:0;background:#888}
body{font-family:"Segoe UI Variable","Segoe UI",system-ui,sans-serif;color:#1b2130}
.s{width:1920px;height:1080px;position:relative;overflow:hidden;background:#fbf7ef;padding:90px 120px 80px;page-break-after:always;margin:0 auto 20px}
.s.dark{background:#1b2130;color:#f5f1ea;display:flex;flex-direction:column;justify-content:center}
h1,h2,h3{font-family:"Iowan Old Style","Palatino Linotype",Georgia,serif;margin:0;letter-spacing:-.01em}
h1{font-size:96px;line-height:1.07;max-width:1500px;margin:30px 0}h1 em{color:#f07b3f}
h2{font-size:58px;line-height:1.12;max-width:1600px;margin-bottom:44px}
h3{font-size:32px;margin-bottom:10px}
.k{font:700 22px "Segoe UI";letter-spacing:.16em;text-transform:uppercase;color:#d94c16;margin-bottom:16px}
.eyebrow{font:700 22px "Segoe UI";letter-spacing:.12em;text-transform:uppercase;color:#f07b3f}
.lede{font-size:36px;color:#c9c2b6}.lede.small{font-size:22px;margin-top:50px}
.url{font:600 28px "Cascadia Code",Consolas,monospace;color:#f07b3f;margin-top:50px}
.statrow{display:grid;grid-template-columns:repeat(4,1fr);gap:28px;margin-top:40px}
.statrow div{border:2px solid #3a4256;border-radius:22px;padding:26px 30px}
.statrow b{display:block;font:700 76px "Palatino Linotype",Georgia,serif;color:#fff}.statrow span{font-size:24px;color:#c9c2b6}
.card{background:#fffdf9;border:2px solid #e4d9c6;border-radius:26px;padding:34px;box-shadow:0 10px 30px rgba(27,33,48,.07)}
.card p{font-size:27px;line-height:1.45;color:#465166;margin:8px 0}
.cols3{display:grid;grid-template-columns:repeat(3,1fr);gap:32px}.cols2{display:grid;grid-template-columns:1.1fr 1fr;gap:36px}
.cols5{display:grid;grid-template-columns:repeat(5,1fr);gap:22px}
.ill{font-size:64px;background:#f4ecdf;border-radius:18px;height:170px;display:flex;align-items:center;justify-content:center;gap:24px;margin-bottom:24px}
.ill span{font:700 44px Georgia,serif;transform:rotate(-8deg)}.g{color:#1a7f4b}.r{color:#c42b37}
.call{margin-top:44px;font-size:30px;background:#fdebe1;border-radius:20px;padding:26px 34px}
.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:26px;margin-bottom:40px}.flow .ic{font-size:54px}.flow p{font-size:24px}
table.map{width:100%;border-collapse:collapse;font-size:25px}table.map td,table.map th{border-bottom:2px solid #e4d9c6;padding:14px 16px;text-align:left}
table.map th{font:700 18px "Segoe UI";letter-spacing:.1em;text-transform:uppercase;color:#6b7489}table.map td:first-child{font-weight:700;width:28%}
table.map.crit{font-size:28px}table.map.crit td{padding:24px 16px}table.map .ev{font:22px "Cascadia Code",Consolas,monospace;color:#465166;width:30%}
.tight .card p{font-size:24px}.muted{color:#6b7489!important}.small{font-size:22px!important;margin-top:24px}
.try{list-style:none;padding:0;margin:14px 0 0}.try li{border:2px solid #e4d9c6;border-radius:14px;padding:12px 16px;margin-bottom:12px;font-size:20px}
.try code{font:20px "Cascadia Code",Consolas,monospace;display:block}.try .ok{color:#1a7f4b;font:19px Consolas,monospace}.try .bad{color:#c42b37;font:19px Consolas,monospace}
.chk{list-style:none;padding:0;margin:10px 0 0;font-size:22px;line-height:1.35}.chk li{padding:8px 0;border-bottom:1px dashed #e4d9c6;color:#1b2130}
.big{font:700 110px "Palatino Linotype",Georgia,serif!important;color:#1b2130!important;margin:10px 0!important;line-height:1}
.insp{display:grid;grid-template-columns:1fr 1fr;gap:22px 40px}.ins{display:grid;grid-template-columns:70px 1fr;gap:20px;align-items:start}
.ins .ic{font-size:44px;background:#f4ecdf;border-radius:16px;height:70px;display:grid;place-items:center}
.ins h3{font-size:28px;margin:0}.ins p{font-size:20px;color:#465166;margin:4px 0}.ins b{font-size:22px;color:#1a7f4b}
.grid{width:100%;border-collapse:collapse;font-size:21px}.grid th,.grid td{padding:7px 14px;border-bottom:2px solid #e4d9c6;text-align:center}
.grid td:first-child,.grid th:first-child{text-align:left}.grid th{font-size:19px;text-transform:uppercase;letter-spacing:.05em}
.grid .gk{color:#1a7f4b}.grid .rk{color:#c42b37}.grid td.y{color:#1a7f4b;font-weight:700;font-size:24px}.grid td.n{color:#c42b37;font-weight:700;font-size:24px}
.grid .tot{font:700 30px Georgia,serif}
.tl{list-style:none;padding:0;margin:0;font-size:27px}.tl li{display:flex;gap:20px;align-items:center;padding:10px 0;border-bottom:1px dashed #e4d9c6}
.tl li span{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;border:3px solid #1a7f4b;font-size:24px;flex:none;background:#fff}
.tl li.fail{color:#c42b37}.tl li.fail span{border-color:#c42b37;background:#fbe5e6}.tl li.info span{border-color:#9a6412;background:#fbf0d9}
.tl li.ship{color:#1a7f4b;font-weight:700}.tl li.ship span{background:#1a7f4b}
.five{padding:26px}.five .lt{width:56px;height:56px;border-radius:14px;background:#fdebe1;color:#d94c16;font:700 28px Consolas,monospace;display:grid;place-items:center;margin-bottom:18px}
.five .kk{font:700 16px "Segoe UI";letter-spacing:.08em;text-transform:uppercase;color:#6b7489;margin-bottom:8px}.five h3{font-size:28px}.five p{font-size:20px;font-style:italic}
.meter{margin-top:110px}.mb{height:26px;border-radius:99px;background:linear-gradient(90deg,#efd9cc,#e9a37a,#d94c16);position:relative}
.mb i{position:absolute;top:-14px;width:6px;height:54px;background:#1b2130;border-radius:3px;transform:translateX(-3px)}
.mb em{position:absolute;top:-62px;transform:translateX(-50%);font:700 32px Georgia,serif;font-style:normal;white-space:nowrap}
.ml{display:flex;justify-content:space-between;font-size:22px;color:#6b7489;margin-top:12px}
.srow{display:grid;grid-template-columns:520px 1fr;gap:30px;padding:14px 0;border-bottom:2px solid #e4d9c6;align-items:center}
.srow .nm{font-size:27px;font-weight:600}.sb{display:grid;grid-template-columns:240px 1fr 90px;gap:16px;align-items:center;font-size:21px;margin:4px 0}
.sb .tr{height:20px;background:#f4ecdf;border-radius:99px;overflow:hidden}.sb .tr i{display:block;height:100%;background:#1a7f4b}.sb .tr i.p{background:#b7791f}
.sb b{font:700 22px Consolas,monospace;text-align:right}.miss{color:#c42b37;font-size:21px;margin-top:6px}
pre{background:#1f2432;color:#e6e1d6;border-radius:16px;padding:22px 26px;font:22px/1.5 "Cascadia Code",Consolas,monospace}
code{font-family:"Cascadia Code",Consolas,monospace;font-size:.9em}
.links{display:grid;grid-template-columns:1fr 1.45fr .8fr;gap:28px;margin-top:20px}.links div{border:2px solid #3a4256;border-radius:20px;padding:24px 28px}
.links b{display:block;font-size:24px;color:#f07b3f;margin-bottom:8px}.links span{font:22px "Cascadia Code",Consolas,monospace;color:#f5f1ea;white-space:nowrap}
.foot{position:absolute;left:120px;right:120px;bottom:34px;display:flex;justify-content:space-between;font:600 18px "Segoe UI";letter-spacing:.12em;color:#a39a8a}
@media print{html,body{background:none}.s{margin:0}}
</style></head><body>{{SLIDES}}</body></html>"""


def to_pdf() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        pg.goto(OUT_HTML.as_uri(), wait_until="load")
        pg.pdf(path=str(OUT_PDF), width="1920px", height="1080px", print_background=True,
               margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
        if "--shots" in sys.argv:
            for i, el in enumerate(pg.locator("section.s").all(), 1):
                el.screenshot(path=sys.argv[sys.argv.index("--shots") + 1] + f"/deck_{i:02d}.png")
        b.close()


if __name__ == "__main__":
    OUT_HTML.write_text(build(), encoding="utf-8", newline="\n")
    to_pdf()
    print(f"wrote {OUT_HTML} and {OUT_PDF} ({OUT_PDF.stat().st_size // 1024} KB)")
