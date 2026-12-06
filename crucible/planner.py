"""Planner: choose one seed per axis from taxonomy.yaml, skipping seeds that exist upstream or were rejected."""
from __future__ import annotations

from typing import Any

from . import config as C
from .gauntlet import novelty


def seeds_for(axis_id: str) -> list[dict[str, Any]]:
    axis = next(a for a in C.axes() if a.id == axis_id)
    out = []
    for seed in axis.seeds:
        tid = f"click-{axis_id.lower()}-{seed['slug']}"
        if (C.REJECTED / tid / "reasons.json").exists():
            continue
        out.append(seed)
    return out


def plan() -> dict[str, Any]:
    chosen = {}
    for axis in C.axes():
        for seed in seeds_for(axis.id):
            pre = novelty.precheck(seed)
            if pre["novel"]:
                chosen[axis.id] = {"slug": seed["slug"], "novelty_precheck": pre}
                break
    C.write_json(C.OUTPUT / "plan.json", chosen)
    return chosen
