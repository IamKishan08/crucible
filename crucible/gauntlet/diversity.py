"""Diversity across shipped tasks: distinct axes, low overlap of touched files/symbols/requirements.

Variation Score = 1 - mean pairwise similarity, where similarity is the mean of three Jaccard indices
(touched files, touched symbols, requirement-text tokens). Lexical, deterministic, no model needed.
"""
from __future__ import annotations

import itertools
import re
import tomllib
from pathlib import Path
from typing import Any

from .. import config as C

STOP = set("the a an and or of to in is be must for with when on by as it that this not are if its "
           "value values option options click command commands any each should which from at".split())


def _jac(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a | b) else 0.0


def features(task_dir: Path) -> dict[str, Any]:
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    files = set(re.findall(r"^\+\+\+ b/(\S+)", patch, re.M))
    symbols = set(re.findall(r"^@@.*@@\s*(?:class|def)\s+(\w+)", patch, re.M))
    symbols |= set(re.findall(r"^\+\s*(?:class|def)\s+(\w+)", patch, re.M))
    symbols -= {"__init__"}
    meta = tomllib.loads((task_dir / "task.toml").read_text())
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
    req_text = " ".join(re.findall(r"\*\*REQ-\d+\*\*:(.*)", instr)).lower()
    tokens = {t for t in re.findall(r"[a-z_]{3,}", req_text) if t not in STOP}
    return {"axis": meta["metadata"]["axis"], "files": files, "symbols": symbols, "tokens": tokens}


def run(task_dirs: list[Path]) -> dict[str, Any]:
    feats = {t.name: features(t) for t in task_dirs}
    pairs = []
    for (a, fa), (b, fb) in itertools.combinations(feats.items(), 2):
        jf, js, jt = _jac(fa["files"], fb["files"]), _jac(fa["symbols"], fb["symbols"]), _jac(fa["tokens"], fb["tokens"])
        pairs.append({"a": a, "b": b, "files": round(jf, 3), "symbols": round(js, 3), "requirements": round(jt, 3),
                      "similarity": round((jf + js + jt) / 3, 3)})
    axes = [f["axis"] for f in feats.values()]
    score = 1 - (sum(p["similarity"] for p in pairs) / len(pairs)) if pairs else 0.0
    max_files = C.cfg()["thresholds"]["max_jaccard_files"]
    over = [p for p in pairs if p["symbols"] > max_files]
    return {"check": "diversity", "tasks": list(feats), "axes": axes, "distinct_axes": len(set(axes)) == len(axes),
            "pairs": pairs, "variation_score": round(score, 3),
            "max_symbol_jaccard": max((p["symbols"] for p in pairs), default=0),
            "max_file_jaccard": max((p["files"] for p in pairs), default=0),
            "pairs_over_symbol_threshold": over,
            "touched": {k: {"files": sorted(v["files"]), "symbols": sorted(v["symbols"])} for k, v in feats.items()},
            "passed": len(set(axes)) == len(axes) and not over}
