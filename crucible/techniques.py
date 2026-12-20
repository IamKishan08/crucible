"""Code-generated test cases (technique-driven testing).

The spec writer declares a small model in spec.json; this module enumerates the cases and computes
every expected outcome with plain Python. The LLM never states an expected outcome here.

Supported model kind: "supplied_rules" - boolean rules over which inputs the user supplied.

    {
      "kind": "supplied_rules",
      "name": "requires_excludes",            # identifier, used in test names
      "decision_table_req": "REQ-4",          # REQ covered by the full decision table
      "permutation_req": "REQ-5",             # REQ covered by order permutations (optional)
      "command_source": "@click.command()\n@click.option(...)\ndef cli(...):\n    click.echo('ok')",
      "inputs": {"a": ["--a", "1"], "b": ["--b"]},       # argv tokens that supply each input
      "rules": [
        {"type": "requires", "if": "a", "then": "b", "message": "exact error text"},
        {"type": "excludes", "if": "a", "then": "c", "message": "exact error text"}
      ],
      "success_output": "ok",                 # printed by the command when it runs
      "error_exit_code": 2,
      "permutation_cases": [["a", "b"], ["a", "b", "c"]]   # optional
    }

Rule semantics (evaluated on S = the set of supplied inputs):
    requires: violated when `if` in S and `then` not in S
    excludes: violated when `if` in S and `then` in S
"""

from __future__ import annotations

import itertools
import random
import textwrap

MAX_INPUTS = 6
MAX_PERMS_PER_CASE = 24
SEED = 1234


class ModelError(ValueError):
    pass


def validate(model: dict, req_ids: set[str]) -> None:
    if model.get("kind") != "supplied_rules":
        raise ModelError(f"unsupported technique model kind {model.get('kind')!r}")
    for key in ("name", "decision_table_req", "command_source", "inputs", "rules", "success_output"):
        if key not in model:
            raise ModelError(f"technique model missing {key!r}")
    if not model["name"].isidentifier():
        raise ModelError(f"model name {model['name']!r} must be a python identifier")
    inputs = model["inputs"]
    if not 1 <= len(inputs) <= MAX_INPUTS:
        raise ModelError(f"model must have 1..{MAX_INPUTS} inputs")
    for r in model["rules"]:
        if r.get("type") not in ("requires", "excludes"):
            raise ModelError(f"unknown rule type {r.get('type')!r}")
        if r["if"] not in inputs or r["then"] not in inputs:
            raise ModelError(f"rule refers to unknown input: {r}")
        if not r.get("message"):
            raise ModelError(f"rule without message: {r}")
    for req in (model["decision_table_req"], model.get("permutation_req")):
        if req is not None and req not in req_ids:
            raise ModelError(f"model refers to unknown requirement {req}")
    for case in model.get("permutation_cases", []):
        if any(name not in inputs for name in case):
            raise ModelError(f"permutation case uses unknown input: {case}")


def violated(model: dict, supplied: set[str]) -> list[dict]:
    out = []
    for r in model["rules"]:
        if r["if"] not in supplied:
            continue
        if r["type"] == "requires" and r["then"] not in supplied:
            out.append(r)
        elif r["type"] == "excludes" and r["then"] in supplied:
            out.append(r)
    return out


def expected(model: dict, supplied: set[str]) -> dict:
    bad = violated(model, supplied)
    must = sorted({r["message"] for r in bad})
    others = {r["message"] for r in model["rules"]} - set(must)
    # never forbid a message that is a substring of an expected one
    must_not = sorted(m for m in others if not any(m in x for x in must))
    if bad:
        return {"exit_code": int(model.get("error_exit_code", 2)), "any_of": must, "none_of": must_not,
                "success": False}
    return {"exit_code": 0, "any_of": [], "none_of": must_not, "success": True}


def decision_table(model: dict) -> list[dict]:
    names = list(model["inputs"])
    rows = []
    for mask in range(2 ** len(names)):
        supplied = [n for i, n in enumerate(names) if mask >> i & 1]
        argv = [tok for n in supplied for tok in model["inputs"][n]]
        rows.append({"id": "+".join(supplied) or "none", "argv": argv, **expected(model, set(supplied))})
    return rows


def permutations(model: dict) -> list[dict]:
    names = list(model["inputs"])
    cases = model.get("permutation_cases") or [
        list(c) for k in range(2, len(names) + 1) for c in itertools.combinations(names, k)]
    rng = random.Random(SEED)
    out = []
    for case in cases:
        orders = list(itertools.permutations(case))
        if len(orders) > MAX_PERMS_PER_CASE:
            orders = rng.sample(orders, MAX_PERMS_PER_CASE)
        argvs = [[tok for n in order for tok in model["inputs"][n]] for order in orders]
        out.append({"id": "+".join(case), "argvs": argvs, **expected(model, set(case))})
    return out


def _req_num(req: str) -> str:
    return req.split("-")[1]


def render(model: dict) -> str:
    """Render a self-contained pytest module for one model."""
    name = model["name"]
    body = textwrap.indent(model["command_source"].strip("\n"), "    ")
    table = decision_table(model)
    perms = permutations(model) if model.get("permutation_req") else []
    lines = [
        f'"""Generated by crucible.techniques from the declarative model {name!r}.',
        "",
        "Cases are enumerated and expected outcomes computed by plain Python rule evaluation.",
        '"""',
        "",
        "import click",
        "import pytest",
        "from click.testing import CliRunner",
        "",
        "",
        f"def _make_cli_{name}():",
        body,
        "    return cli",
        "",
        "",
        f"def _check_{name}(result, exit_code, any_of, none_of, success):",
        "    assert result.exit_code == exit_code, result.output",
        "    if success:",
        f"        assert {model['success_output']!r} in result.output, result.output",
        "    if any_of:",
        "        assert any(m in result.output for m in any_of), result.output",
        "    for m in none_of:",
        "        assert m not in result.output, result.output",
        "",
        "",
        f"DECISION_TABLE_{name.upper()} = [",
    ]
    for row in table:
        lines.append(f"    pytest.param({row['argv']!r}, {row['exit_code']!r}, {row['any_of']!r}, "
                     f"{row['none_of']!r}, {row['success']!r}, id={row['id']!r}),")
    lines += [
        "]",
        "",
        "",
        f'@pytest.mark.parametrize("argv,exit_code,any_of,none_of,success", DECISION_TABLE_{name.upper()})',
        f"def test_req{_req_num(model['decision_table_req'])}_decision_table_{name}(argv, exit_code, any_of, none_of, success):",
        f'    """{model["decision_table_req"]}; technique: decision table"""',
        f"    result = CliRunner().invoke(_make_cli_{name}(), argv)",
        f"    _check_{name}(result, exit_code, any_of, none_of, success)",
    ]
    if perms:
        lines += ["", "", f"PERMUTATIONS_{name.upper()} = ["]
        for p in perms:
            lines.append(f"    pytest.param({p['argvs']!r}, {p['exit_code']!r}, {p['any_of']!r}, "
                         f"{p['none_of']!r}, {p['success']!r}, id={p['id']!r}),")
        lines += [
            "]",
            "",
            "",
            f'@pytest.mark.parametrize("argvs,exit_code,any_of,none_of,success", PERMUTATIONS_{name.upper()})',
            f"def test_req{_req_num(model['permutation_req'])}_order_permutations_{name}(argvs, exit_code, any_of, none_of, success):",
            f'    """{model["permutation_req"]}; technique: order / permutation"""',
            "    for argv in argvs:",
            f"        result = CliRunner().invoke(_make_cli_{name}(), argv)",
            f"        _check_{name}(result, exit_code, any_of, none_of, success)",
        ]
    return "\n".join(lines) + "\n"


def covered_pairs(models: list[dict]) -> set[tuple[str, str]]:
    """(REQ, technique) pairs that generated tests already cover."""
    out = set()
    for m in models:
        out.add((m["decision_table_req"], "decision table"))
        if m.get("permutation_req"):
            out.add((m["permutation_req"], "order / permutation"))
    return out
