"""Unit tests for Crucible's own logic (no Docker, no LLM)."""
import json
import os
from pathlib import Path

import pytest

from crucible import config as C
from crucible import llm
from crucible.gauntlet import mutation, traceability, diversity
from crucible.generator import patch_stats, render_instruction
from crucible.packager import fix_fences

PATCH = """diff --git a/src/click/x.py b/src/click/x.py
--- a/src/click/x.py
+++ b/src/click/x.py
@@ -1,1 +1,5 @@
 import os
+def f(a):
+    if a < 3 and a != 0:
+        raise ValueError("bad")
+    return a + 1
"""


def test_added_lines_only_new_code():
    assert mutation.added_lines(PATCH) == {"src/click/x.py": {2, 3, 4, 5}}


def test_mutation_candidates_cover_operators():
    src = "import os\ndef f(a):\n    if a < 3 and a != 0:\n        raise ValueError('bad')\n    return a + 1\n"
    ops = {c["op"] for c in mutation.candidates(src, {2, 3, 4, 5})}
    assert {"negate-comparison", "boundary", "swap-and-or", "remove-raise", "return-none",
            "string-swap", "constant+1", "negate-if", "arith-swap"} <= ops
    for c in mutation.candidates(src, {2, 3, 4, 5}):
        m = mutation.apply_candidate(src, c)
        assert m is None or (m != src and compile(m, "x", "exec"))


def test_mutant_selection_is_deterministic():
    src = "def f(a):\n    if a < 3 and a != 0:\n        raise ValueError('bad')\n    return a + 1\n"
    c = mutation.candidates(src, {1, 2, 3, 4})
    assert mutation.select(list(c), 5, 7) == mutation.select(list(c), 5, 7)


def test_traceability(tmp_path):
    (tmp_path / "tests" / "feature").mkdir(parents=True)
    (tmp_path / "tests" / "feature" / "test_x.py").write_text(
        "def test_req1_a():\n    pass\ndef test_req2_req3_b():\n    pass\ndef test_other():\n    pass\n")
    r = traceability.run(tmp_path, ["REQ-1", "REQ-2", "REQ-3", "REQ-4"])
    assert r["uncovered_requirements"] == ["REQ-4"]
    assert r["orphan_tests"] == ["test_other"]
    assert not r["passed"]


def test_patch_stats():
    s = patch_stats(PATCH)
    assert s["files"] == ["src/click/x.py"] and s["added"] == 4


def test_fix_fences():
    md = "```bash\nimport click\nprint(1)\n```\n```bash\n$ cli --help\n```"
    out = fix_fences(md)
    assert "```python\nimport click" in out and "```bash\n$ cli --help" in out


def test_render_instruction_has_numbered_reqs():
    spec = {"title": "Add X", "summary": "s", "context": "c",
            "requirements": [{"id": "REQ-1", "text": "a"}, {"id": "REQ-2", "text": "b"}],
            "examples": [{"title": "e", "code": "import click", "output": "o"}],
            "public_api": ["click.X"], "non_goals": [], "touched_modules": []}
    md = render_instruction(spec)
    assert "**REQ-1**" in md and "**REQ-2**" in md and "Do not modify existing tests" in md


def test_replay_miss_is_loud(monkeypatch):
    monkeypatch.setenv("REPLAY", "1")
    with pytest.raises(llm.ReplayMiss):
        llm.call("spec", "a prompt that was never cached " + os.urandom(8).hex(), tag="unit:never")


def test_cache_entries_are_wellformed():
    for f in list(C.CACHE.glob("*.json"))[:50]:
        e = json.loads(f.read_text(encoding="utf-8"))
        assert {"key", "role", "tag", "backend", "model", "result"} <= set(e)


def test_verifier_reward_formula(tmp_path, monkeypatch):
    """run_tests.py: any p2p failure -> 0.0; else fraction of f2p passing; missing counts as failed."""
    import importlib.util, subprocess, sys
    tests = tmp_path / "t"
    tests.mkdir()
    for n in ("run_tests.py", "crucible_outcomes.py"):
        (tests / n).write_text((C.TEMPLATES / "tests" / n).read_text())
    (tests / "base_commit.txt").write_text("HEAD\n")
    (tests / "feature").mkdir()
    app = tmp_path / "app"
    (app / "tests").mkdir(parents=True)
    (app / "tests" / "test_old.py").write_text("def test_ok():\n    assert True\n")
    subprocess.run(["git", "init", "-q", str(app)], check=True)
    (tests / "feature" / "test_new.py").write_text("def test_req1_a():\n    assert True\n"
                                                 "def test_req2_b():\n    assert False\n")
    (tests / "fail_to_pass.json").write_text(json.dumps(
        ["tests/test_new.py::test_req1_a", "tests/test_new.py::test_req2_b", "tests/test_new.py::test_missing"]))
    (tests / "pass_to_pass.json").write_text(json.dumps(["tests/test_old.py::test_ok"]))
    logs = tmp_path / "logs"
    env = dict(os.environ, CRUCIBLE_APP=str(app), CRUCIBLE_LOGS=str(logs))
    subprocess.run([sys.executable, str(tests / "run_tests.py")], env=env, check=True, capture_output=True)
    assert abs(float((logs / "reward.txt").read_text()) - 1 / 3) < 1e-9
    (tests / "pass_to_pass.json").write_text(json.dumps(["tests/test_old.py::test_ok", "tests/test_old.py::gone"]))
    subprocess.run([sys.executable, str(tests / "run_tests.py")], env=env, check=True, capture_output=True)
    assert float((logs / "reward.txt").read_text()) == 0.0
