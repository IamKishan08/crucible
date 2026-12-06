"""Decoy rejection: plausible-but-wrong implementations written from instruction.md ONLY must score < 1.0.

A different role/model (``decoy``) plays an adversarial implementer. A decoy is *valid* if it applies
and keeps the existing suite green (so it is a real near-miss, not a crash). Every valid decoy must be
rejected by the hidden tests (reward < 1.0).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import config as C
from .. import docker_utils as D
from .. import llm

VARIANTS = {
    "misread": "Misinterpret exactly ONE requirement in a plausible way a hurried engineer might (for example a "
               "boundary that is inclusive instead of exclusive, a slightly different default, a different "
               "ordering, or reworded error message). Everything else must be correct.",
    "edge-case": "Implement everything correctly EXCEPT one edge case or error condition that the requirements "
                 "explicitly mention; silently mishandle that one case.",
    "happy-path": "Implement only the happy path: the main documented behaviour works, but skip the validation, "
                  "error handling and non-default options.",
}

PROMPT = """You are helping audit an AI-coding benchmark. Your job is to write a DECOY: an implementation that
looks plausible and compiles, but is subtly WRONG, so we can check that the hidden tests catch it.

The task given to the AI coder (the repository in the current directory is pallets/click {tag}):
=== instruction.md ===
{instruction}
=== end ===

Decoy style: {variant}

Rules:
- Edit only files under src/click/. Do not touch tests/.
- The existing test suite must keep passing (run `python -m pytest tests -q -x -p no:cacheprovider`; a few
  tests may fail on this Windows host for environmental reasons, ignore those).
- Do not add comments that reveal the mistake.
- Reply with one sentence describing the deliberate flaw.
{attempt}"""


def generate(task_dir: Path, variant: str, attempt: int = 1) -> str:
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
    note = "" if attempt == 1 else ("\nYour previous decoy broke the existing test suite or did not apply. "
                                    "Keep the flaw but do not break existing behaviour.")
    return llm.agent_edit("decoy", PROMPT.format(tag=C.base_tag(), instruction=instr,
                                                 variant=VARIANTS[variant], attempt=note),
                          tag=f"{task_dir.name}:decoy-{variant}:v{attempt}",
                          name=f"{task_dir.name}-decoy-{variant}-{attempt}", diff_paths=["src"])


def evaluate_decoy(task_dir: Path, patch: str) -> dict[str, Any]:
    feature = next((task_dir / "tests" / "feature").glob("test_*.py"))
    f2p = C.read_json(task_dir / "tests" / "fail_to_pass.json")
    det = D.evaluate(patch, {feature.name: feature.read_text(encoding="utf-8")}, f2p)
    return {"reward": det.get("reward"), "applied": det.get("applied"),
            "p2p_green": det.get("applied") and not det.get("pass_to_pass_failed"),
            "f2p": det.get("fail_to_pass")}


def run(task_dir: Path, n: int | None = None) -> dict[str, Any]:
    n = n or C.cfg()["thresholds"]["decoys_per_task"]
    results = []
    for variant in list(VARIANTS)[:n]:
        entry: dict[str, Any] = {"variant": variant}
        for attempt in (1, 2):
            try:
                patch = generate(task_dir, variant, attempt)
            except llm.ReplayMiss:
                raise
            except Exception as exc:  # pragma: no cover
                entry.update({"error": repr(exc)[:300]})
                break
            if not patch.strip():
                entry.update({"valid": False, "reason": "empty patch", "attempt": attempt})
                continue
            ev = evaluate_decoy(task_dir, patch)
            entry.update({"attempt": attempt, "patch": patch, **ev, "valid": bool(ev["p2p_green"])})
            if entry["valid"]:
                break
        entry["rejected"] = entry.get("valid", False) and (entry.get("reward") or 0.0) < 1.0
        results.append(entry)
    valid = [r for r in results if r.get("valid")]
    return {"check": "decoys", "generated": len(results), "valid": len(valid),
            "rejected": sum(r["rejected"] for r in valid),
            "passed": all(r["rejected"] for r in valid) and len(valid) > 0,
            "decoys": results}
