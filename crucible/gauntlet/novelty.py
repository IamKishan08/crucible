"""Upstream novelty: the feature must not already exist in Click's upstream main branch."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from .. import config as C
from .. import llm
from ..models import NoveltyVerdict


def main_sha() -> str:
    return subprocess.run(["git", "-C", str(C.CLICK_MAIN), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()


def _grep(term: str) -> list[str]:
    hits = []
    files = list((C.CLICK_MAIN / "src").rglob("*.py")) + [C.CLICK_MAIN / "CHANGES.md"]
    pat = re.compile(re.escape(term))
    for f in files:
        if not f.exists():
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pat.search(line):
                hits.append(f"{f.relative_to(C.CLICK_MAIN).as_posix()}:{i}: {line.strip()[:160]}")
    return hits


def precheck(seed: dict[str, Any]) -> dict[str, Any]:
    """Cheap grep of the seed's key terms in upstream main (src + CHANGES.md)."""
    hits = {t: _grep(t)[:5] for t in seed.get("key_terms", [])}
    # a term that is a generic word may legitimately appear; only definitions count as a hard hit
    hard = [h for hs in hits.values() for h in hs if re.search(r"\b(class|def)\s", h.split(": ", 1)[-1])
            or "=" in h.split(": ", 1)[-1] and any(t.rstrip("=") + "=" in h for t in seed.get("key_terms", []))]
    return {"novel": not hard, "main_sha": main_sha(), "hits": hits, "hard_hits": hard}


def _names(public_api: list[str]) -> list[str]:
    names = set()
    for a in public_api:
        for m in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", a):
            if len(m) > 4 and m not in {"click", "self", "None", "True", "False", "str", "int", "list",
                                        "tuple", "bool", "float", "datetime", "timedelta", "testing",
                                        "Option", "Group", "Command", "Result", "Context", "ParamType",
                                        "CliRunner", "UsageError", "BadParameter", "command", "group",
                                        "option", "default", "kwargs", "attrs", "params", "prompt",
                                        "confirm", "Sequence", "Callable", "typing", "class", "types",
                                        "core", "invoke", "convert", "string", "value", "param", "help",
                                        "format_help", "formatter", "HelpFormatter", "decorators",
                                        "Optional", "Union", "Any"}:
                names.add(m)
    return sorted(names)


def check(task_id: str, spec: dict[str, Any]) -> dict[str, Any]:
    names = _names(spec.get("public_api", []))
    hits = {n: _grep(n)[:8] for n in names}
    hits = {k: v for k, v in hits.items() if v}
    verdict = {"exists_upstream": False, "reason": "no upstream occurrences of the new public names"}
    if hits:
        prompt = (f"Feature specification for pallets/click:\nTitle: {spec['title']}\nPublic API: "
                  f"{spec['public_api']}\n\nGrep hits for its new names in upstream Click main ({main_sha()}):\n"
                  + "\n".join(f"{k}: {v}" for k, v in hits.items())
                  + "\n\nDoes upstream Click main ALREADY implement this feature (same behaviour)? "
                    "Generic word matches do not count.")
        v = llm.call("judge", prompt, NoveltyVerdict, tag=f"{task_id}:novelty:v1")
        verdict = v.model_dump()
    return {"check": "novelty", "passed": not verdict["exists_upstream"], "main_sha": main_sha(),
            "names": names, "hits": hits, **verdict}
