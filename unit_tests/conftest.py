import pytest

from crucible.config import Config


@pytest.fixture
def cfg(tmp_path):
    raw = {
        "repo": {"base_commit": "a" * 40, "base_tag": "x", "path": ".", "source_dir": "src/pkg",
                 "package": "pkg", "tests_dir": "tests"},
        "models": {"spec_writer": "model-big", "decoy_writer": "model-small"},
        "llm": {"backend": "auto", "max_live_calls": 2, "max_tokens": 100, "timeout_sec": 5},
        "thresholds": {},
        "paths": {"cache": "cache", "reports": "reports", "output": "output", "runs": "output/runs"},
    }
    return Config(raw=raw, root=tmp_path)
