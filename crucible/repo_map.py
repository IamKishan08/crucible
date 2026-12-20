"""AST index of the target package at a given commit (cached per commit sha).

The index records, per module: classes (bases, methods with parameter names, attributes including
`self.x` assignments and properties), functions (parameters), module-level names, and the public
names re-exported by the package `__init__`. It is used by the spec writer (context), the planner
and the novelty gate (symbol presence), and the diversity check (symbols touched)."""

from __future__ import annotations

import ast
import gzip
import json
from pathlib import Path

from . import gitutil
from .config import Config

INDEX_VERSION = 1


def _params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    a = fn.args
    names = [p.arg for p in a.posonlyargs + a.args]
    if a.vararg:
        names.append("*" + a.vararg.arg)
    names += [p.arg for p in a.kwonlyargs]
    if a.kwarg:
        names.append("**" + a.kwarg.arg)
    return names


def _signature(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    try:
        args = ast.unparse(fn.args)
    except Exception:  # pragma: no cover - defensive
        args = ", ".join(_params(fn))
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns is not None else ""
    return f"{fn.name}({args}){ret}"


def _targets(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Assign):
        out = []
        for t in node.targets:
            out += [n.id for n in ast.walk(t) if isinstance(n, ast.Name)]
        return out
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    return []


def _class_info(cls: ast.ClassDef) -> dict:
    methods: dict[str, dict] = {}
    attributes: set[str] = set()
    for item in cls.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decos = [ast.unparse(d) for d in item.decorator_list]
            methods.setdefault(item.name, {
                "params": _params(item),
                "signature": _signature(item),
                "lineno": item.lineno,
                "end_lineno": item.end_lineno,
                "decorators": decos,
            })
            if any(d.endswith("property") or d.endswith(".setter") for d in decos):
                attributes.add(item.name)
            # self.<attr> = ... anywhere in the method body
            for node in ast.walk(item):
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    tgts = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for t in tgts:
                        for sub in ast.walk(t):
                            if (isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name)
                                    and sub.value.id == "self"):
                                attributes.add(sub.attr)
        else:
            attributes.update(_targets(item))
    return {
        "bases": [ast.unparse(b) for b in cls.bases],
        "lineno": cls.lineno,
        "end_lineno": cls.end_lineno,
        "doc": (ast.get_docstring(cls) or "").split("\n\n")[0][:300],
        "methods": methods,
        "attributes": sorted(attributes),
    }


def index_module(source: str) -> dict:
    tree = ast.parse(source)
    classes, functions, names, imports = {}, {}, set(), {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes[node.name] = _class_info(node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions[node.name] = {"params": _params(node), "signature": _signature(node),
                                    "lineno": node.lineno, "end_lineno": node.end_lineno,
                                    "doc": (ast.get_docstring(node) or "").split("\n\n")[0][:300]}
        elif isinstance(node, ast.ImportFrom) and node.level >= 1 and node.module:
            for alias in node.names:
                imports[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        names.update(_targets(node))
    return {"classes": classes, "functions": functions, "names": sorted(names), "relative_imports": imports,
            "lines": source.count("\n") + 1}


def read_sources(repo: Path, commit: str, prefix: str) -> dict[str, str]:
    return {p: gitutil.show(repo, commit, p) for p in gitutil.list_files(repo, commit, prefix)
            if p.endswith(".py")}


def index_from_sources(sources: dict[str, str], commit: str, source_dir: str, package: str,
                       test_sources: dict[str, str] | None = None) -> dict:
    modules: dict[str, dict] = {}
    for path in sorted(sources):
        if not (path.endswith(".py") and path.startswith(source_dir.rstrip("/") + "/")):
            continue
        rel = Path(path).relative_to(source_dir)
        modname = ".".join((package, *rel.with_suffix("").parts))
        if modname.endswith(".__init__"):
            modname = modname[: -len(".__init__")]
        info = index_module(sources[path])
        info["path"] = path
        modules[modname] = info
    exports = sorted(modules.get(package, {}).get("relative_imports", {}).keys())
    tests = {}
    for path, src in sorted((test_sources or {}).items()):
        if Path(path).name.startswith("test_"):
            tests[path] = sum(1 for n in ast.walk(ast.parse(src))
                              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                              and n.name.startswith("test"))
    return {"version": INDEX_VERSION, "commit": commit, "package": package, "modules": modules,
            "exports": exports, "tests": tests}


def build_index(repo: Path, commit: str, source_dir: str, package: str, tests_dir: str = "tests") -> dict:
    return index_from_sources(read_sources(repo, commit, source_dir), commit, source_dir, package,
                              read_sources(repo, commit, tests_dir))


def load_or_build(cfg: Config, commit: str | None = None, repo: Path | None = None) -> dict:
    """Index for `commit` (default: base commit). Cached as cache/repo_map/<sha>.json.gz."""
    commit = commit or cfg.base_commit
    path = cfg.cache_dir / "repo_map" / f"{commit}.json.gz"
    if path.exists():
        idx = json.loads(gzip.decompress(path.read_bytes()))
        if idx.get("version") == INDEX_VERSION:
            return idx
    r = cfg.repo
    idx = build_index(repo or cfg.repo_path, commit, r["source_dir"], r["package"], r["tests_dir"])
    save(path, idx)
    return idx


def save(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    path.write_bytes(gzip.compress(data, mtime=0))  # mtime=0: byte-identical across runs


# ---------------------------------------------------------------------------- queries
def resolve(index: dict, dotted: str) -> bool:
    """True if `dotted` names an existing module, class, function, module-level name, class method
    or class attribute (following one level of package re-exports)."""
    mods = index["modules"]
    parts = dotted.split(".")
    for cut in range(len(parts), 0, -1):
        mod = ".".join(parts[:cut])
        if mod not in mods:
            continue
        rest = parts[cut:]
        m = mods[mod]
        if not rest:
            return True
        head, tail = rest[0], rest[1:]
        if head in m["relative_imports"] and mod == index["package"]:
            target = m["relative_imports"][head]
            return resolve(index, ".".join([index["package"], target, *tail])) if not tail else True
        if head in m["classes"]:
            if not tail:
                return True
            c = m["classes"][head]
            return len(tail) == 1 and (tail[0] in c["methods"] or tail[0] in c["attributes"])
        if head in m["functions"] or head in m["names"]:
            return not tail
        return False
    return False


def has_param(index: dict, spec: str) -> bool:
    """spec: "<module>.<Class>.<method>:<param>" or "<module>.<function>:<param>"."""
    target, param = spec.split(":")
    parts = target.split(".")
    for cut in range(len(parts), 0, -1):
        mod = ".".join(parts[:cut])
        if mod in index["modules"]:
            m, rest = index["modules"][mod], parts[cut:]
            if len(rest) == 2 and rest[0] in m["classes"]:
                meth = m["classes"][rest[0]]["methods"].get(rest[1])
                return bool(meth) and param in [p.lstrip("*") for p in meth["params"]]
            if len(rest) == 1 and rest[0] in m["functions"]:
                return param in [p.lstrip("*") for p in m["functions"][rest[0]]["params"]]
            return False
    return False


def public_symbols(index: dict) -> set[str]:
    """Flat set of dotted public names (used by the novelty gate and diversity metric)."""
    out: set[str] = set()
    for mod, m in index["modules"].items():
        for cname, c in m["classes"].items():
            if cname.startswith("_"):
                continue
            out.add(f"{mod}.{cname}")
            out.update(f"{mod}.{cname}.{a}" for a in c["attributes"] if not a.startswith("_"))
            for meth, info in c["methods"].items():
                if not meth.startswith("_") or meth == "__init__":
                    out.add(f"{mod}.{cname}.{meth}")
                    out.update(f"{mod}.{cname}.{meth}:{p.lstrip('*')}" for p in info["params"]
                               if p not in ("self", "cls"))
        for fname, f in m["functions"].items():
            if not fname.startswith("_"):
                out.add(f"{mod}.{fname}")
                out.update(f"{mod}.{fname}:{p.lstrip('*')}" for p in f["params"])
    return out


def summary(index: dict, modules: list[str] | None = None) -> str:
    """Compact, prompt-friendly outline of the package (signatures, no bodies)."""
    lines = [f"# {index['package']} @ {index['commit'][:12]}",
             f"exports: {', '.join(index['exports'])}"]
    for mod in sorted(index["modules"]):
        if modules and mod not in modules:
            continue
        m = index["modules"][mod]
        lines.append(f"\n## {mod}  ({m['path']}, {m['lines']} lines)")
        for fname, f in m["functions"].items():
            lines.append(f"def {f['signature']}")
        for cname, c in m["classes"].items():
            base = f"({', '.join(c['bases'])})" if c["bases"] else ""
            lines.append(f"class {cname}{base}:  # L{c['lineno']}-{c['end_lineno']}")
            for meth, info in c["methods"].items():
                lines.append(f"    def {info['signature']}")
    return "\n".join(lines)
