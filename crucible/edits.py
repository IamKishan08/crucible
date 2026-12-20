"""Search/replace edit blocks produced by the engineer role, applied strictly.

Format (one or more blocks):

    <edit path="src/click/core.py">
    <search>
    exact existing lines
    </search>
    <replace>
    new lines
    </replace>
    </edit>

    <edit path="src/click/new_module.py" create="true">
    <replace>
    full file content
    </replace>
    </edit>

Every <search> must occur exactly once in the current file content. Paths must stay inside the
allowed prefixes (source only, never tests)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

EDIT_RE = re.compile(r'<edit\s+path="([^"]+)"(\s+create="true")?\s*>(.*?)</edit>', re.S)
SEARCH_RE = re.compile(r"<search>\n?(.*?)</search>", re.S)
REPLACE_RE = re.compile(r"<replace>\n?(.*?)</replace>", re.S)


class EditError(ValueError):
    pass


@dataclass
class Edit:
    path: str
    search: str | None
    replace: str
    create: bool


def parse(text: str) -> list[Edit]:
    edits = []
    for m in EDIT_RE.finditer(text):
        path, create, body = m.group(1).strip(), bool(m.group(2)), m.group(3)
        s = SEARCH_RE.search(body)
        r = REPLACE_RE.search(body)
        if r is None:
            raise EditError(f"edit for {path} has no <replace> block")
        if not create and s is None:
            raise EditError(f"edit for {path} has no <search> block (use create=\"true\" for new files)")
        edits.append(Edit(path, s.group(1) if s else None, r.group(1), create))
    if not edits:
        raise EditError("no <edit> blocks found in the response")
    return edits


def apply(root: Path, edits: list[Edit], allowed_prefixes: tuple[str, ...]) -> list[str]:
    """Apply edits under `root`. Returns the list of touched paths. Raises EditError (nothing is
    partially left behind: all edits are validated in memory before any file is written)."""
    contents: dict[str, str] = {}
    for e in edits:
        norm = Path(e.path).as_posix()
        if norm.startswith("/") or ".." in Path(norm).parts:
            raise EditError(f"illegal path {e.path!r}")
        if not norm.startswith(allowed_prefixes):
            raise EditError(f"edit to {norm!r} is outside the allowed paths {allowed_prefixes}")
        if norm not in contents:
            f = root / norm
            contents[norm] = f.read_text(encoding="utf-8") if f.exists() else None  # type: ignore[assignment]
        current = contents[norm]
        if e.create:
            if current is not None:
                raise EditError(f"create=\"true\" but {norm} already exists")
            contents[norm] = e.replace
            continue
        if current is None:
            raise EditError(f"{norm} does not exist")
        n = current.count(e.search)
        if n != 1:
            snippet = e.search.strip().splitlines()[0][:120] if e.search.strip() else "<empty>"
            raise EditError(f"search block for {norm} matched {n} times (must be exactly 1); "
                            f"first line: {snippet!r}")
        contents[norm] = current.replace(e.search, e.replace, 1)
    for norm, text in contents.items():
        p = root / norm
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
    return sorted(contents)
