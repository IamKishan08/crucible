import dataclasses
import itertools
import random
import string
import typing

import click
import pytest
from click.testing import CliRunner


# ---------------------------------------------------------------- helpers


def _record(**kw):
    from click.testing import PromptRecord

    base = dict(hidden=False, aborted=False)
    base.update(kw)
    return PromptRecord(**base)


def _plain_result(**extra):
    from click.testing import Result

    return Result(
        runner=CliRunner(),
        stdout_bytes=b"",
        stderr_bytes=b"",
        output_bytes=b"",
        return_value=None,
        exit_code=0,
        exception=None,
        **extra,
    )


# ---------------------------------------------------------------- REQ-1


def test_req1_frozen_dataclass_fields_in_order():
    """REQ-1; technique: equivalence partitioning"""
    from click.testing import PromptRecord

    assert dataclasses.is_dataclass(PromptRecord)
    names = [f.name for f in dataclasses.fields(PromptRecord)]
    assert names == ["kind", "text", "inputs", "value", "hidden", "aborted"]


def test_req1_keyword_construction_and_equality():
    """REQ-1; technique: equivalence partitioning"""
    from click.testing import PromptRecord

    a = PromptRecord(
        kind="prompt", text="Name: ", inputs=("Ann",), value="Ann",
        hidden=False, aborted=False,
    )
    b = PromptRecord(
        kind="prompt", text="Name: ", inputs=("Ann",), value="Ann",
        hidden=False, aborted=False,
    )
    c = PromptRecord(
        kind="confirm", text="Name: ", inputs=("Ann",), value="Ann",
        hidden=False, aborted=False,
    )
    assert a.kind == "prompt"
    assert a.text == "Name: "
    assert a.inputs == ("Ann",)
    assert a.value == "Ann"
    assert a.hidden is False
    assert a.aborted is False
    assert a == b
    assert a != c


def test_req1_not_exported_from_top_level_click():
    """REQ-1; technique: equivalence partitioning"""
    import click.testing

    assert hasattr(click.testing, "PromptRecord")
    assert not hasattr(click, "PromptRecord")


@pytest.mark.parametrize("field", ["kind", "text", "inputs", "value", "hidden", "aborted"])
def test_req1_assignment_raises_frozen_instance_error(field):
    """REQ-1; technique: negative / error cases"""
    rec = _record(kind="confirm", text="Go? [y/N]: ", inputs=("y",), value=True)
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(rec, field, "changed")
    assert rec == _record(kind="confirm", text="Go? [y/N]: ", inputs=("y",), value=True)


# ---------------------------------------------------------------- REQ-2


def test_req2_invocations_record_independently():
    """REQ-2; technique: state / sequence"""

    @click.command()
    def cli():
        click.prompt("Name")

    @click.command()
    def quiet():
        click.echo("hi")

    runner = CliRunner()
    r1 = runner.invoke(cli, input="Ann\n")
    r2 = runner.invoke(cli, input="Bob\n")
    r3 = runner.invoke(quiet)
    r4 = runner.invoke(cli, input="Cy\n")
    assert r1.prompts == (_record(kind="prompt", text="Name: ", inputs=("Ann",), value="Ann"),)
    assert r2.prompts == (_record(kind="prompt", text="Name: ", inputs=("Bob",), value="Bob"),)
    assert r3.prompts == ()
    assert r4.prompts == (_record(kind="prompt", text="Name: ", inputs=("Cy",), value="Cy"),)
    # earlier results are not modified by later invocations
    assert len(r1.prompts) == 1 and r1.prompts[0].value == "Ann"


def test_req2_zero_one_many_prompts():
    """REQ-2; technique: boundary values"""

    @click.command()
    @click.option("--n", type=int, default=0)
    def cli(n):
        for i in range(n):
            click.prompt(f"Q{i}")

    runner = CliRunner()
    r0 = runner.invoke(cli, ["--n", "0"])
    assert r0.prompts == ()
    assert isinstance(r0.prompts, tuple)

    r1 = runner.invoke(cli, ["--n", "1"], input="a\n")
    assert r1.prompts == (_record(kind="prompt", text="Q0: ", inputs=("a",), value="a"),)

    r5 = runner.invoke(cli, ["--n", "5"], input="".join(f"v{i}\n" for i in range(5)))
    assert isinstance(r5.prompts, tuple)
    assert r5.prompts == tuple(
        _record(kind="prompt", text=f"Q{i}: ", inputs=(f"v{i}",), value=f"v{i}")
        for i in range(5)
    )


def test_req2_result_constructor_prompts_parameter():
    """REQ-2; technique: boundary values"""
    rec = _record(kind="prompt", text="A: ", inputs=("x",), value="x")
    rec2 = _record(kind="confirm", text="B [y/N]: ", inputs=("y",), value=True)

    assert _plain_result().prompts == ()
    assert _plain_result(prompts=None).prompts == ()
    assert _plain_result(prompts=[]).prompts == ()
    one = _plain_result(prompts=[rec])
    assert one.prompts == (rec,)
    assert isinstance(one.prompts, tuple)
    many = _plain_result(prompts=(r for r in [rec, rec2, rec]))
    assert many.prompts == (rec, rec2, rec)
    assert isinstance(many.prompts, tuple)


def test_req2_option_prompt_and_confirmations_recorded():
    """REQ-2; technique: state / sequence"""

    @click.command()
    @click.option("--name", prompt=True)
    def hello(name):
        click.echo(name)

    runner = CliRunner()
    assert runner.invoke(hello, input="Ann\n").prompts == (
        _record(kind="prompt", text="Name: ", inputs=("Ann",), value="Ann"),
    )
    assert runner.invoke(hello, ["--name", "Ann"]).prompts == ()

    @click.command()
    @click.confirmation_option()
    def drop():
        click.echo("dropped")

    res = runner.invoke(drop, input="y\n")
    assert len(res.prompts) == 1
    assert res.prompts[0].kind == "confirm"
    assert res.prompts[0].inputs == ("y",)
    assert res.prompts[0].value is True

    @click.command()
    @click.option("--force", is_flag=True, prompt="Force it")
    def flag(force):
        click.echo(force)

    res = runner.invoke(flag, input="y\n")
    assert len(res.prompts) == 1
    assert res.prompts[0].kind == "confirm"
    assert res.prompts[0].inputs == ("y",)
    assert res.prompts[0].value is True


def test_req2_records_follow_call_order_in_every_permutation():
    """REQ-2; technique: order / permutation"""
    calls = {
        "a": (lambda: click.prompt("A", default="x"), "\n",
              _record(kind="prompt", text="A [x]: ", inputs=("",), value="x")),
        "b": (lambda: click.confirm("B"), "y\n",
              _record(kind="confirm", text="B [y/N]: ", inputs=("y",), value=True)),
        "c": (lambda: click.prompt("C", type=int), "5\n",
              _record(kind="prompt", text="C: ", inputs=("5",), value=5)),
    }

    def make_cli(order):
        @click.command()
        def cli():
            for key in order:
                calls[key][0]()

        return cli

    runner = CliRunner()
    seen = []
    for order in itertools.permutations("abc"):
        res = runner.invoke(make_cli(order), input="".join(calls[k][1] for k in order))
        assert res.exit_code == 0
        assert res.prompts == tuple(calls[k][2] for k in order)
        seen.append(sorted(res.prompts, key=lambda r: r.text))
    assert all(s == seen[0] for s in seen)


# ---------------------------------------------------------------- REQ-3


@pytest.mark.parametrize(
    "call, inp, expected",
    [
        (lambda: click.prompt("Name", default="bob"), "\n", "Name [bob]: "),
        (lambda: click.prompt("Age", type=int), "3\n", "Age: "),
        (lambda: click.confirm("Continue?"), "y\n", "Continue? [y/N]: "),
        (lambda: click.confirm("Continue?", default=None), "y\n", "Continue? [y/n]: "),
        (lambda: click.prompt("Pick", type=click.Choice(["a", "b"])), "a\n", "Pick (a, b): "),
    ],
)
def test_req3_text_examples(call, inp, expected):
    """REQ-3; technique: equivalence partitioning"""

    @click.command()
    def cli():
        call()

    res = CliRunner().invoke(cli, input=inp)
    assert res.exit_code == 0
    assert len(res.prompts) == 1
    assert res.prompts[0].text == expected
    assert expected in click.unstyle(res.output)


@pytest.mark.parametrize("color", [False, True])
def test_req3_ansi_removed_whatever_color(color):
    """REQ-3; technique: equivalence partitioning"""

    @click.command()
    def cli():
        click.prompt(click.style("Name", fg="red"), default="bob")

    res = CliRunner().invoke(cli, input="\n", color=color)
    assert res.exit_code == 0
    assert res.prompts[0].text == "Name [bob]: "
    assert "\x1b" not in res.prompts[0].text
    assert "Name [bob]: " in click.unstyle(res.output)


def test_req3_reprompts_not_recorded_as_separate_texts():
    """REQ-3; technique: equivalence partitioning"""

    @click.command()
    def cli():
        click.prompt("Code", confirmation_prompt=True)
        click.prompt("Age", type=int)

    res = CliRunner().invoke(cli, input="a\na\nx\n7\n")
    assert res.exit_code == 0
    assert [r.text for r in res.prompts] == ["Code: ", "Age: "]


# ---------------------------------------------------------------- REQ-4


def test_req4_invalid_lines_recorded_in_order():
    """REQ-4; technique: state / sequence"""

    @click.command()
    def cli():
        click.prompt("Age", type=int)
        click.confirm("Go?")

    res = CliRunner().invoke(cli, input="x\nnope\n42\nmaybe\ny\n")
    assert res.exit_code == 0
    assert res.prompts[0].inputs == ("x", "nope", "42")
    assert res.prompts[0].value == 42
    assert res.prompts[1].inputs == ("maybe", "y")
    assert res.prompts[1].value is True


def test_req4_confirmation_lines_recorded():
    """REQ-4; technique: state / sequence"""

    @click.command()
    def cli():
        click.prompt("Code", confirmation_prompt=True)

    runner = CliRunner()
    res = runner.invoke(cli, input="a\na\n")
    assert res.prompts[0].inputs == ("a", "a")
    assert res.prompts[0].value == "a"

    res = runner.invoke(cli, input="a\nb\nc\nc\n")
    assert res.exit_code == 0
    assert res.prompts[0].inputs == ("a", "b", "c", "c")
    assert res.prompts[0].value == "c"


def test_req4_empty_one_and_many_lines():
    """REQ-4; technique: boundary values"""

    @click.command()
    def cli():
        click.prompt("Age", type=int, default=5)

    runner = CliRunner()
    # input runs out before any line
    res = runner.invoke(cli, input="")
    assert res.prompts[0].inputs == ()
    # one empty line accepts default
    res = runner.invoke(cli, input="\n")
    assert res.prompts[0].inputs == ("",)
    assert res.prompts[0].value == 5
    # many lines
    bad = [f"bad{i}" for i in range(10)]
    res = runner.invoke(cli, input="".join(b + "\n" for b in bad) + "9\n")
    assert res.prompts[0].inputs == tuple(bad) + ("9",)
    assert res.prompts[0].value == 9


def test_req4_lines_recorded_unmodified():
    """REQ-4; technique: equivalence partitioning"""

    @click.command()
    def cli():
        click.confirm("Go?")
        click.prompt("Name")

    res = CliRunner().invoke(cli, input=" Y \n  Ann Lee  \n")
    assert res.exit_code == 0
    assert res.prompts[0].inputs == (" Y ",)
    assert res.prompts[0].value is True
    assert res.prompts[1].inputs == ("  Ann Lee  ",)


# ---------------------------------------------------------------- REQ-5


def test_req5_values_on_normal_return():
    """REQ-5; technique: equivalence partitioning"""
    returned = {}

    @click.command()
    def cli():
        returned["age"] = click.prompt("Age", type=int)
        returned["name"] = click.prompt("Name", default="bob")
        returned["yes"] = click.confirm("Yes?")
        returned["no"] = click.confirm("No?")
        returned["dflt"] = click.confirm("Dflt?", default=True)

    res = CliRunner().invoke(cli, input="42\n\ny\nn\n\n")
    assert res.exit_code == 0
    values = [r.value for r in res.prompts]
    assert values == [42, "bob", True, False, True]
    assert type(values[0]) is int
    assert values[0] is returned["age"] or values[0] == returned["age"]
    assert values[1] == returned["name"]
    assert values[2] is True and values[3] is False and values[4] is True
    assert all(r.aborted is False for r in res.prompts)


def test_req5_input_runs_out_aborts():
    """REQ-5; technique: negative / error cases"""

    @click.command()
    def ask():
        click.prompt("Name")

    res = CliRunner().invoke(ask, input="")
    assert res.exit_code == 1
    assert "Aborted!" in res.output
    assert res.prompts == (
        _record(kind="prompt", text="Name: ", inputs=(), value=None, aborted=True),
    )


def test_req5_confirm_abort_true_negative():
    """REQ-5; technique: negative / error cases"""

    @click.command()
    def rm():
        click.confirm("Delete?", abort=True)
        click.echo("deleted")

    res = CliRunner().invoke(rm, input="n\n")
    assert res.exit_code == 1
    assert "Aborted!" in res.output
    assert "deleted" not in res.output
    r = res.prompts[0]
    assert r.kind == "confirm"
    assert r.inputs == ("n",)
    assert r.value is None
    assert r.aborted is True


def test_req5_other_exception_propagates_and_is_recorded():
    """REQ-5; technique: negative / error cases"""

    class Boom(Exception):
        pass

    def proc(value):
        raise Boom("bad")

    @click.command()
    def cli():
        click.prompt("Thing", value_proc=proc)

    res = CliRunner().invoke(cli, input="x\n")
    assert isinstance(res.exception, Boom)
    assert res.exit_code == 1
    assert len(res.prompts) == 1
    assert res.prompts[0].value is None
    assert res.prompts[0].aborted is True
    assert res.prompts[0].inputs == ("x",)


# ---------------------------------------------------------------- REQ-6


@pytest.mark.parametrize("hide", [True, False])
@pytest.mark.parametrize("confirm_prompt", [True, False])
@pytest.mark.parametrize("aborts", [True, False])
def test_req6_decision_table(hide, confirm_prompt, aborts):
    """REQ-6; technique: decision table"""

    @click.command()
    def cli():
        click.prompt("Pw", hide_input=hide, confirmation_prompt=confirm_prompt)

    if aborts:
        inp = "s3cr3t\n" if confirm_prompt else ""
        raw = ("s3cr3t",) if confirm_prompt else ()
    else:
        inp = "s3cr3t\ns3cr3t\n" if confirm_prompt else "s3cr3t\n"
        raw = ("s3cr3t", "s3cr3t") if confirm_prompt else ("s3cr3t",)

    res = CliRunner().invoke(cli, input=inp)
    r = res.prompts[0]
    assert r.kind == "prompt"
    assert r.hidden is hide
    assert r.aborted is aborts
    if hide:
        assert r.inputs == tuple("***" for _ in raw)
    else:
        assert r.inputs == raw
    if aborts:
        assert r.value is None
        assert res.exit_code == 1
    else:
        assert r.value == ("***" if hide else "s3cr3t")
        assert res.exit_code == 0
    if hide:
        assert "s3cr3t" not in repr(r)


def test_req6_confirm_never_hidden_and_masking_types():
    """REQ-6; technique: decision table"""

    @click.command()
    def cli():
        click.confirm("Go?")
        click.prompt("Pin", hide_input=True, type=int)
        click.prompt("Pw", hide_input=True, default="dflt")

    res = CliRunner().invoke(cli, input="y\nx\n1234\n\n")
    assert res.exit_code == 0
    c, pin, pw = res.prompts
    assert c.hidden is False and c.inputs == ("y",)
    assert pin.hidden is True
    assert pin.inputs == ("***", "***")
    assert pin.value == "***"
    assert pw.hidden is True
    assert pw.inputs == ("***",)
    assert pw.value == "***"


def test_req6_secret_never_recorded_property():
    """REQ-6; technique: property"""
    rng = random.Random(1234)
    runner = CliRunner()
    alphabet = string.ascii_letters + string.digits + " !?-_"
    for _ in range(60):
        secret = "SECRET-" + "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 12)))
        use_confirm = rng.choice([True, False])
        use_empty = rng.choice([True, False])

        @click.command()
        def cli():
            click.prompt(
                "Pw", hide_input=True, confirmation_prompt=use_confirm,
                default="DEFAULT-xyz" if use_empty else None,
            )

        if use_empty:
            lines = [""] * (2 if use_confirm else 1)
        else:
            lines = [secret] * (2 if use_confirm else 1)
        res = runner.invoke(cli, input="".join(l + "\n" for l in lines))
        assert res.exit_code == 0
        r = res.prompts[0]
        assert r.hidden is True
        assert r.aborted is False
        assert r.inputs == tuple("***" for _ in lines)
        assert r.value == "***"
        assert secret not in repr(r)
        assert "DEFAULT-xyz" not in repr(r)


# ---------------------------------------------------------------- REQ-7


def test_req7_output_and_return_value_unchanged_property():
    """REQ-7; technique: property"""
    rng = random.Random(1234)

    @click.command()
    def cli():
        age = click.prompt("Age", type=int)
        click.echo(age + 1)
        return age + 1

    runner = CliRunner()
    for _ in range(50):
        n = rng.randint(-10**6, 10**6)
        res = runner.invoke(cli, input=f"{n}\n", standalone_mode=False)
        assert res.exit_code == 0
        assert res.return_value == n + 1
        assert res.output == f"Age: {n}\n{n + 1}\n"
        assert res.stdout == f"Age: {n}\n{n + 1}\n"
        assert res.stderr == ""


def test_req7_error_messages_unchanged():
    """REQ-7; technique: equivalence partitioning"""

    @click.command()
    def cli():
        click.prompt("Age", type=int)
        click.confirm("Go?")

    res = CliRunner().invoke(cli, input="x\n4\nmaybe\ny\n")
    assert res.exit_code == 0
    assert "Error: 'x' is not a valid integer." in res.output
    assert "Error: invalid input" in res.output


def test_req7_isolation_outside_invoke_unchanged():
    """REQ-7; technique: equivalence partitioning"""
    runner = CliRunner()
    with runner.isolation(input="Ann\ny\n") as outs:
        assert isinstance(outs, tuple)
        assert len(outs) == 3
        assert click.prompt("Name") == "Ann"
        assert click.confirm("Go?") is True

    @click.command()
    def quiet():
        click.echo("hi")

    res = runner.invoke(quiet)
    assert res.prompts == ()
    assert res.output == "hi\n"


def test_req7_abort_behaviour_unchanged():
    """REQ-7; technique: equivalence partitioning"""

    @click.command()
    def cli():
        click.prompt("Name")

    res = CliRunner().invoke(cli, input="")
    assert res.exit_code == 1
    assert "Aborted!" in res.output
    assert "Name: " in res.output
