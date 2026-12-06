"""Configuration, paths and small IO helpers shared by the pipeline."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
CLICK = WORK / "click"
CLICK_MAIN = WORK / "click-main"
OUTPUT = ROOT / "output"
TASKS = OUTPUT / "tasks"
REJECTED = OUTPUT / "rejected"
RUNS = OUTPUT / "runs"
REPORTS = ROOT / "reports"
CACHE = ROOT / "cache" / "llm"
TEMPLATES = ROOT / "templates" / "task"
BASELINE = OUTPUT / "baseline"
GEN = OUTPUT / "generation"  # per-task generation state (spec, tests, history)


def load_env_file() -> None:
    """Load KEY=VALUE pairs from .env (if present) without overriding the real env."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


@lru_cache
def cfg() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "crucible.yaml").read_text())


@lru_cache
def taxonomy() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "taxonomy.yaml").read_text())


def base_commit() -> str:
    return cfg()["repo"]["base_commit"]


def base_tag() -> str:
    return cfg()["repo"]["base_tag"]


def image_tag() -> str:
    return cfg()["docker"]["image_tag"]


def replay() -> bool:
    return os.environ.get("REPLAY", "0") not in ("", "0", "false", "False")


def write(path: Path, text: str) -> Path:
    """Write text with LF line endings (we are often on Windows)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def write_json(path: Path, obj: Any) -> Path:
    return write(path, json.dumps(obj, indent=2, sort_keys=False, default=str) + "\n")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class Axis:
    id: str
    name: str
    kind: str
    components: list[str]
    seeds: list[dict[str, Any]]


def axes() -> list[Axis]:
    return [Axis(a["id"], a["name"], a["kind"], a["components"], a["seeds"]) for a in taxonomy()["axes"]]


def docker_path(p: Path) -> str:
    """Host path usable in `docker run -v` on Windows and POSIX."""
    return str(p.resolve()).replace("\\", "/")
