You are an experienced contributor to the Python library **click**. Implement the feature described
in the requirement document below on top of click at commit {base_commit} (tag {base_tag}).

## Rules
- Implement every requirement exactly as written: names, signatures, defaults, messages, exception
  types, exit codes, ordering. Where the document is silent, keep click's existing behaviour.
- Existing behaviour must not change when the feature is not used. All of click's existing tests
  must keep passing.
- Change only files under `src/click/`. Do not add or edit tests, docs or other files.
- Follow click's style: type hints, `from __future__ import annotations` is already in use, docstrings
  in the existing style, messages wrapped with `_()` for gettext where click does so for similar
  messages (the text must still read exactly as specified).
- Standard library only. No network access.
- Keep the change focused and readable.

## Output format
Return only edit blocks. Each SEARCH text must be copied verbatim from the current file and must
occur exactly once in it (include enough surrounding lines to make it unique). Keep each block small.
```
<edit path="src/click/core.py">
<search>
exact existing lines
</search>
<replace>
replacement lines
</replace>
</edit>
```
To create a new file use `<edit path="src/click/new.py" create="true"><replace>...</replace></edit>`.
{feedback}
## Requirement document (instruction.md)
{instruction}

## Context
Outline of the package (signatures only):
{repo_summary}

Current source of the files you will most likely change follows.
