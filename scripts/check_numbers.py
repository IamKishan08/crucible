"""Pre-pitch guard: every headline number in the finale material must match reports/numbers.json.

  python scripts/check_numbers.py      # exit 1 on any mismatch

Scans the pitch script, Q&A, deck source/HTML, README and the Story page for the key claims written in
words ("70 of 73", "15/15", "$8.63", "0.842", "2,434" …) and fails if a stale or invented value appears.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
n = json.loads((ROOT / "reports" / "numbers.json").read_text(encoding="utf-8"))
p2p = len(json.loads((ROOT / "output" / "baseline" / "pass_to_pass.json").read_text(encoding="utf-8")))
per_task = round(n["llm_cost_usd"] / n["tasks_shipped"], 2)

FILES = ["docs/finale/PITCH_SCRIPT.md", "docs/finale/QA_PREP.md", "docs/finale/BACKUP.md", "docs/finale/deck.html",
         "deploy/static/index.html", "README.md"]
# claim pattern -> allowed values (as strings)
CHECKS: list[tuple[str, str, set[str]]] = [
    ("mutants caught", r"(\d+) (?:of|/) ?(\d+) (?:planted|mutants)", {f"{n['mutants_killed']}|{n['mutants_total']}"}),
    ("bluffers caught", r"(\d+) (?:of|/) ?(\d+) (?:bluff|decoys|valid decoys)", {f"{n['decoys_rejected']}|{n['decoys_valid']}"}),
    ("total cost", r"\$(\d+\.\d\d) (?:of AI usage|of model)", {f"{n['llm_cost_usd']:.2f}"}),
    ("cost per exam", r"\$(\d\.\d\d) (?:per exam|each|/exam)", {f"{per_task:.2f}"}),
    ("about $X each", r"about \$(\d\.\d\d)", {f"{per_task:.2f}"}),
    ("variation score", r"Variation Score\W{0,6}(0\.\d+)", {str(n["variation_score"]), f"{n['variation_score']:.2f}"}),
    ("variation (spoken)", r"(0\.\d+)\W{0,4} on a scale", {str(n["variation_score"]), f"{n['variation_score']:.2f}"}),
    ("regression tests", r"(\d,\d{3}) (?:of Click|existing|old)", {f"{p2p:,}"}),
    ("kill percent", r"(\d\d)% (?:caught|kill)", {str(round(n["mutation_kill_rate"] * 100))}),
    ("base tag", r"Click (?:release )?\*?\*?(\d+\.\d+\.\d+)", {n["base_tag"]}),
]

bad = 0
for f in FILES:
    path = ROOT / f
    if not path.exists():
        print(f"skip (missing) {f}")
        continue
    text = path.read_text(encoding="utf-8")
    for name, pat, ok in CHECKS:
        for m in re.finditer(pat, text, flags=re.I):
            val = "|".join(m.groups())
            if val not in ok:
                bad += 1
                line = text[:m.start()].count("\n") + 1
                print(f"MISMATCH {f}:{line} [{name}] found {m.group(0)!r}, expected one of {sorted(ok)}")
print("numbers OK" if not bad else f"{bad} mismatch(es)")
sys.exit(1 if bad else 0)
