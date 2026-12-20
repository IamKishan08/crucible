import ast

import pytest

from crucible import edits, techniques
from crucible.pipeline import check_patch_paths, check_tests_module


def test_edit_apply_exactly_once_and_paths(tmp_path):
    (tmp_path / "src/pkg").mkdir(parents=True)
    (tmp_path / "src/pkg/a.py").write_text("x = 1\ny = 2\n")
    resp = ('<edit path="src/pkg/a.py">\n<search>\ny = 2\n</search>\n<replace>\ny = 3\n</replace>\n</edit>\n'
            '<edit path="src/pkg/b.py" create="true">\n<replace>\nz = 1\n</replace>\n</edit>')
    assert edits.apply(tmp_path, edits.parse(resp), ("src/",)) == ["src/pkg/a.py", "src/pkg/b.py"]
    assert (tmp_path / "src/pkg/a.py").read_text() == "x = 1\ny = 3\n"
    assert (tmp_path / "src/pkg/b.py").read_text() == "z = 1\n"


@pytest.mark.parametrize("resp,msg", [
    ('<edit path="src/a.py"><search>q</search><replace>r</replace></edit>', "matched 0 times"),
    ('<edit path="tests/t.py" create="true"><replace>r</replace></edit>', "outside the allowed"),
    ('<edit path="src/../x.py" create="true"><replace>r</replace></edit>', "illegal path"),
    ("no blocks", "no <edit> blocks"),
])
def test_edit_errors(tmp_path, resp, msg):
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.py").write_text("x\nx\n")
    with pytest.raises(edits.EditError, match=msg):
        edits.apply(tmp_path, edits.parse(resp), ("src/",))
    assert (tmp_path / "src/a.py").read_text() == "x\nx\n"  # nothing partially written


MODEL = {
    "kind": "supplied_rules", "name": "rx", "decision_table_req": "REQ-2", "permutation_req": "REQ-3",
    "command_source": "@click.command()\n@click.option('--a')\ndef cli(a):\n    click.echo('ok')",
    "inputs": {"a": ["--a", "1"], "b": ["--b"], "c": ["--c"]},
    "rules": [{"type": "requires", "if": "a", "then": "b", "message": "A needs B"},
              {"type": "excludes", "if": "a", "then": "c", "message": "A conflicts C"}],
    "success_output": "ok", "error_exit_code": 2,
}


def test_decision_table_outcomes_computed_in_python():
    techniques.validate(MODEL, {"REQ-1", "REQ-2", "REQ-3"})
    rows = {r["id"]: r for r in techniques.decision_table(MODEL)}
    assert len(rows) == 8
    assert rows["none"]["exit_code"] == 0 and rows["b+c"]["success"]
    assert rows["a"]["any_of"] == ["A needs B"] and rows["a"]["none_of"] == ["A conflicts C"]
    assert rows["a+b"]["exit_code"] == 0
    assert rows["a+c"]["any_of"] == ["A conflicts C", "A needs B"]
    assert rows["a+b+c"]["any_of"] == ["A conflicts C"]


def test_permutations_cover_every_order():
    perms = {p["id"]: p for p in techniques.permutations(MODEL)}
    assert len(perms["a+b+c"]["argvs"]) == 6
    assert ["--c", "--b", "--a", "1"] in perms["a+b+c"]["argvs"]


def test_rendered_module_is_valid_and_traceable():
    src = techniques.render(MODEL)
    ast.parse(src)
    assert check_tests_module(src, {"REQ-2", "REQ-3"}, set()) == []
    assert techniques.covered_pairs([MODEL]) == {("REQ-2", "decision table"), ("REQ-3", "order / permutation")}


def test_validate_rejects_unknown_input():
    bad = dict(MODEL, rules=[{"type": "requires", "if": "a", "then": "zz", "message": "m"}])
    with pytest.raises(techniques.ModelError):
        techniques.validate(bad, {"REQ-2", "REQ-3"})


def test_tests_module_checker():
    src = ('from click import Duration\n'
           'def test_req1_x():\n    """REQ-2; technique: magic"""\n'
           'def test_bad():\n    pass\n')
    problems = " ".join(check_tests_module(src, {"REQ-1", "REQ-2"}, set()))
    for frag in ("REQ-1 but docstring says REQ-2", "unknown technique", "test_reqN", "Duration"):
        assert frag in problems


def test_patch_paths():
    assert check_patch_paths("diff --git a/tests/x.py b/tests/x.py\n")[0].startswith("solution touches")
    assert check_patch_paths("diff --git a/src/click/x.py b/src/click/x.py\n") == []
