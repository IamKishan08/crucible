"""Requirement <-> test traceability from test names (test_reqN_...)."""
from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any


def run(task_dir: Path, requirements: list[str]) -> dict[str, Any]:
    feature = next((task_dir / "tests" / "feature").glob("test_*.py"))
    tree = ast.parse(feature.read_text(encoding="utf-8"))
    tests = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
    req_ids = {r.upper().replace("REQ-", "") for r in requirements}
    matrix: dict[str, list[str]] = {f"REQ-{r}": [] for r in sorted(req_ids, key=int)}
    orphans = []
    for t in tests:
        ids = re.findall(r"req(\d+)", t, re.I)
        valid = [i for i in ids if i in req_ids]
        if not valid:
            orphans.append(t)
        for i in valid:
            matrix[f"REQ-{i}"].append(t)
    uncovered = [r for r, ts in matrix.items() if not ts]
    return {"check": "traceability", "tests": len(tests), "requirements": len(matrix), "matrix": matrix,
            "uncovered_requirements": uncovered, "orphan_tests": orphans,
            "coverage": round(1 - len(uncovered) / max(1, len(matrix)), 3),
            "passed": not uncovered and not orphans}
