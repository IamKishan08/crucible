"""Story-view data: timeline + plain-language layer are built from frozen artifacts only."""
import json

import pytest

from crucible import config as C
from crucible import plain, timeline

TASK_IDS = sorted(p.name for p in C.TASKS.iterdir() if (p / "task.toml").exists()) if C.TASKS.exists() else []
pytestmark = pytest.mark.skipif(not TASK_IDS, reason="no shipped tasks in output/tasks")


def test_timeline_narrative_for_every_task():
    out = timeline.build()["tasks"]
    assert sorted(out) == TASK_IDS
    for tid, t in out.items():
        ev = t["events"]
        assert ev[0]["stage"] == "write" and "question paper" in ev[0]["plain"]
        assert ev[-1]["stage"] == "ship" and ev[-1]["status"] == "ok"
        assert [e["i"] for e in ev] == list(range(len(ev)))
        rh = json.loads((C.RUNS / tid / "gauntlet" / "repair_history.json").read_text(encoding="utf-8"))
        rounds = [e for e in ev if e.get("round") is not None]
        assert [e["round"] for e in rounds] == [r["round"] for r in rh["rounds"]]
        # the last inspection round before shipping passed
        assert rounds[-1]["status"] == "ok"


def test_timeline_tells_the_repair_stories():
    out = timeline.build()["tasks"]
    c = out["click-c-group-prefix-matching"]["events"]
    assert any(e.get("verdict") == "solution_wrong" for e in c)          # blamed the answer key
    assert any("Rewrote the answer key" in e["plain"] for e in c)
    e = out["click-e-result-prompts-log"]
    assert e["inspection_rounds"] == 3 and any("froze" in x["plain"] for x in e["events"])


def test_plain_layer_covers_every_hidden_test_and_matches_numbers():
    out = plain.build()
    n = json.loads((C.REPORTS / "numbers.json").read_text(encoding="utf-8"))
    for tid in TASK_IDS:
        t = out["tasks"][tid]
        f2p = json.loads((C.TASKS / tid / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        assert len(t["checks"]) == len({x.split("::")[-1].split("[")[0] for x in f2p})
        assert all(b["caught"] and b["caught_by"] for b in t["bluffers"])   # every bluffer names what caught it
    h = out["headline"]
    assert h["bluffers"] == f"{n['decoys_rejected']}/{n['decoys_valid']}"
    assert h["mutants"] == f"{n['mutants_killed']}/{n['mutants_total']}"
    assert h["exams"] == n["tasks_shipped"] and h["hand_fixes"] == n["manual_interventions"]
