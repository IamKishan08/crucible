"""AST index of Click's public API and extension points (feeds the planner/generator prompts)."""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path
from typing import Any

from . import config as C

EXTENSION_BASES = {"ParamType", "Parameter", "Option", "Argument", "Command", "Group", "Context",
                   "HelpFormatter", "CliRunner", "Result"}


def _sig(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    try:
        args = ast.unparse(fn.args)
    except Exception:  # pragma: no cover
        args = "..."
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns else ""
    return f"{fn.name}({args}){ret}"


def _doc(node: ast.AST) -> str:
    d = ast.get_docstring(node) or ""
    return d.strip().split("\n\n")[0].replace("\n", " ")[:160]


def module_outline(path: Path) -> dict[str, Any]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    classes, functions = [], []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            methods = []
            for b in node.body:
                if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                        not b.name.startswith("_") or b.name in ("__init__", "__call__")):
                    methods.append(_sig(b))
            bases = [ast.unparse(b) for b in node.bases]
            classes.append({"name": node.name, "bases": bases, "doc": _doc(node), "methods": methods,
                            "lineno": node.lineno,
                            "extension_point": bool(set(bases) & EXTENSION_BASES) or node.name in EXTENSION_BASES})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            functions.append({"sig": _sig(node), "doc": _doc(node), "lineno": node.lineno})
    return {"classes": classes, "functions": functions}


def build(root: Path | None = None) -> dict[str, Any]:
    root = root or C.CLICK
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    src = root / "src" / "click"
    mods = {}
    for f in sorted(src.glob("*.py")):
        if f.name.startswith("_") and f.name != "__init__.py":
            continue
        mods[f"click/{f.name}"] = module_outline(f)
    tests = {}
    for t in sorted((root / "tests").rglob("test_*.py")):
        tests[str(t.relative_to(root)).replace("\\", "/")] = t.read_text(encoding="utf-8").count("\ndef test_")
    exported = []
    init = (src / "__init__.py").read_text(encoding="utf-8")
    for line in init.splitlines():
        if line.startswith("from ") and " import " in line:
            exported.append(line.split(" import ")[1].split(" as ")[-1].strip())
    return {"commit": head, "modules": mods, "test_files": tests, "exported": exported}


def outline_text(repo_map: dict[str, Any], modules: list[str] | None = None) -> str:
    """Compact human-readable outline for prompts."""
    lines = []
    for mod, info in repo_map["modules"].items():
        if modules and not any(mod.endswith(m) for m in modules):
            continue
        lines.append(f"# {mod}")
        for c in info["classes"]:
            mark = " [extension point]" if c["extension_point"] else ""
            lines.append(f"class {c['name']}({', '.join(c['bases'])}){mark}: {c['doc']}")
            for m in c["methods"][:30]:
                lines.append(f"    def {m}")
        for f in info["functions"]:
            lines.append(f"def {f['sig']}: {f['doc']}")
    return "\n".join(lines)


def ensure() -> dict[str, Any]:
    path = C.OUTPUT / "repo_map.json"
    if path.exists():
        return C.read_json(path)
    m = build()
    C.write_json(path, m)
    return m
