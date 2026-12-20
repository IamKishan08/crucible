import json

import pytest

from crucible.llm import LLM, BudgetExceeded, CacheMiss, cache_key


def fake_backend(calls):
    def backend(model, system, prompt, max_tokens, timeout):
        calls.append(prompt)
        return {"text": f"answer#{len(calls)}", "usage": {"input_tokens": 3, "output_tokens": 2},
                "cost_usd": 0.01}
    return backend


def test_cache_hit_avoids_second_live_call(cfg):
    calls = []
    llm = LLM(cfg, backend=fake_backend(calls), replay=False)
    a = llm.call("spec_writer", "hello", files={"a.py": "x = 1"})
    b = llm.call("spec_writer", "hello", files={"a.py": "x = 1"})
    assert (a.cached, b.cached) == (False, True)
    assert a.text == b.text == "answer#1"
    assert len(calls) == 1 and llm.stats()["live_calls"] == 1


def test_key_depends_on_role_model_prompt_and_file_contents():
    base = cache_key("r", "m", "", "p", {"f": "1"}, {})
    assert base != cache_key("r2", "m", "", "p", {"f": "1"}, {})
    assert base != cache_key("r", "m2", "", "p", {"f": "1"}, {})
    assert base != cache_key("r", "m", "", "p2", {"f": "1"}, {})
    assert base != cache_key("r", "m", "", "p", {"f": "2"}, {})
    assert base == cache_key("r", "m", "", "p", {"f": "1"}, {})


def test_replay_miss_fails_loudly_with_key(cfg):
    llm = LLM(cfg, backend=fake_backend([]), replay=True)
    with pytest.raises(CacheMiss, match=r"key=[0-9a-f]{64}"):
        llm.call("spec_writer", "never cached")


def test_replay_serves_from_cache_without_backend(cfg):
    calls = []
    LLM(cfg, backend=fake_backend(calls), replay=False).call("decoy_writer", "q")
    replay = LLM(cfg, backend=fake_backend(calls), replay=True)
    assert replay.call("decoy_writer", "q").text == "answer#1"
    assert len(calls) == 1 and replay.stats()["live_calls"] == 0


def test_budget(cfg):
    llm = LLM(cfg, backend=fake_backend([]), replay=False)
    llm.call("spec_writer", "1")
    llm.call("spec_writer", "2")
    with pytest.raises(BudgetExceeded):
        llm.call("spec_writer", "3")


def test_calls_are_logged(cfg):
    llm = LLM(cfg, backend=fake_backend([]), replay=False)
    llm.call("spec_writer", "1")
    llm.call("spec_writer", "1")
    rows = [json.loads(l) for l in (cfg.runs_dir / "llm_calls.jsonl").read_text().splitlines()]
    assert [r["live"] for r in rows] == [True, False]
    assert rows[0]["role"] == "spec_writer" and rows[0]["model"] == "model-big"
    assert rows[0]["usage"]["output_tokens"] == 2
