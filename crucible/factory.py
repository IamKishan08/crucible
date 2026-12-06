"""Factory: per axis, try seeds in order until one yields a verified, packaged task."""
from __future__ import annotations

import shutil
import traceback
from dataclasses import asdict

from . import config as C
from . import generator, packager, planner
from .gauntlet import novelty


def reject(task_id: str, reasons: dict, draft=None) -> None:
    dest = C.REJECTED / task_id
    dest.mkdir(parents=True, exist_ok=True)
    C.write_json(dest / "reasons.json", reasons)
    if draft is not None:
        C.write_json(dest / "draft.json", asdict(draft))
    if (C.TASKS / task_id).exists():
        shutil.rmtree(C.TASKS / task_id)


def produce_axis(axis_id: str, force: bool | None = None) -> dict:
    """In REPLAY mode tasks are always regenerated from the cache, so a clean clone can diff the
    regenerated packages against the committed ones (byte-for-byte reproducibility check)."""
    force = C.replay() if force is None else force
    existing = [p for p in C.TASKS.glob(f"click-{axis_id.lower()}-*") if (p / "task.toml").exists()]
    if existing and not force:
        return {"axis": axis_id, "task": existing[0].name, "status": "exists"}
    for seed in planner.seeds_for(axis_id):
        tid = f"click-{axis_id.lower()}-{seed['slug']}"
        pre = novelty.precheck(seed)
        if not pre["novel"]:
            reject(tid, {"stage": "planner", "reason": "seed exists upstream", "novelty": pre})
            continue
        try:
            d = generator.generate(axis_id, seed)
        except Exception as exc:  # infrastructure error: not the seed's fault, do not reject it
            C.write_json(C.RUNS / "errors" / f"{tid}.json", {"reason": repr(exc),
                                                            "trace": traceback.format_exc()[-3000:]})
            return {"axis": axis_id, "task": None, "status": f"error: {exc!r}"[:300]}
        if not d.ok:
            reject(tid, {"stage": "generate", "reason": d.failure, "history": d.history}, d)
            continue
        packager.package(d)
        return {"axis": axis_id, "task": tid, "status": "generated", "tests": len(d.f2p)}
    return {"axis": axis_id, "task": None, "status": "no seed survived"}
