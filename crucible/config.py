"""Configuration loading (crucible.yaml, taxonomy.yaml) and run-mode flags."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


def is_replay() -> bool:
    """REPLAY=1: every LLM call must be served from the committed cache; nothing goes to the network."""
    return os.environ.get("REPLAY", "0").strip().lower() not in ("", "0", "false", "no")


@dataclass
class Config:
    raw: dict[str, Any]
    root: Path = ROOT
    taxonomy: dict[str, Any] = field(default_factory=dict)

    # --- repo -------------------------------------------------------------
    @property
    def repo(self) -> dict[str, Any]:
        return self.raw["repo"]

    @property
    def repo_path(self) -> Path:
        override = os.environ.get("CRUCIBLE_REPO")
        p = Path(override) if override else Path(self.repo["path"])
        return p if p.is_absolute() else (self.root / p).resolve()

    @property
    def base_commit(self) -> str:
        return self.repo["base_commit"]

    @property
    def base_tag(self) -> str:
        return self.repo["base_tag"]

    # --- models / llm -----------------------------------------------------
    def model(self, role: str) -> str:
        try:
            return self.raw["models"][role]
        except KeyError as e:
            raise KeyError(f"no model configured for role {role!r} in crucible.yaml") from e

    @property
    def llm(self) -> dict[str, Any]:
        return self.raw["llm"]

    @property
    def thresholds(self) -> dict[str, Any]:
        return self.raw["thresholds"]

    @property
    def docker(self) -> dict[str, Any]:
        return self.raw["docker"]

    # --- paths ------------------------------------------------------------
    def path(self, key: str) -> Path:
        # CRUCIBLE_SANDBOX=<dir>: outputs, reports and runs go under <dir> (live mode, clean room) so a rerun
        # never touches the shipped evidence. The LLM cache is shared: with REPLAY=1 it is read-only.
        sandbox = os.environ.get("CRUCIBLE_SANDBOX")
        if sandbox and key != "cache":
            base = Path(sandbox)
            return (base if base.is_absolute() else self.root / base) / self.raw["paths"][key]
        return self.root / self.raw["paths"][key]

    @property
    def cache_dir(self) -> Path:
        return self.path("cache")

    @property
    def reports_dir(self) -> Path:
        return self.path("reports")

    @property
    def output_dir(self) -> Path:
        return self.path("output")

    @property
    def runs_dir(self) -> Path:
        return self.path("runs")


def load_config(root: Path | None = None) -> Config:
    root = root or ROOT
    raw = yaml.safe_load((root / "crucible.yaml").read_text(encoding="utf-8"))
    taxonomy = yaml.safe_load((root / "taxonomy.yaml").read_text(encoding="utf-8"))
    sha = raw["repo"]["base_commit"]
    if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError(f"repo.base_commit must be a full 40-char sha, got {sha!r}")
    return Config(raw=raw, root=root, taxonomy=taxonomy)
