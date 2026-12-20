import click
import pytest
from click.testing import CliRunner


def _run_body(body, input=None, **kwargs):
    @click.command()
    def cli():
        body()

    return CliRunner().invoke(cli, input=input, **kwargs)


def test_req1_result_init_and_fresh_lists():
    from click.testing import Result

    runner = CliRunner()
    r1 = Result(runner, b"", b"", b"", None, 0, None)
    r2 = Result(runner, b"", b"", b"", None, 0, None)
    assert r1.prompts == []
    assert isinstance(r1.prompts, list)
    assert r1.prompts is not r2.prompts

    given = ["A: ", "B: "]
    r3 = Result(runner, b"", b"", b"", None, 0, None, None, given)
    assert r3.prompts is given
    r4 = Result(
        runner, b"x", b"", b"x", 5, 0, None, exc_info=None, prompts=["Q: "]
    )
    assert r4.prompts == ["Q: "]
    assert r4.return_value == 5
    assert r4.exit_code == 0
    assert r4.stdout_bytes == b"x"
    r5 = Result(runner, b"", b"", b"", None, 0, None, prompts=None)
    assert r5.prompts == []

    @click.command()
    def quiet():
        click.echo("hi")

    res = runner.invoke(quiet)
    assert isinstance(res.prompts, list)
    assert res.prompts == []

    @click.command()
    def asks():
        click.prompt("Name")

    a = runner.invoke(asks, input="x\n")
    b = runner.invoke(asks, input="y\n")
    assert a.prompts == ["Name: "]
    assert b.prompts == ["Name: "]
    assert a.prompts is not b.prompts
    c = runner.invoke(quiet)
    assert c.prompts == []
    assert a.prompts == ["Name: "]


def test_req2_prompt_rendering_variants():
    def body():
        click.prompt("Name")
        click.prompt("Count", default=3)
        click.prompt("Name", prompt_suffix="? ")
        click.prompt("Color", type=click.Choice(["red", "blue"]))
        click.prompt("Color", type=click.Choice(["red", "blue"]), show_choices=False)
        click.prompt("Y", default="a", show_default=False)
        click.prompt("Size", default="big", type=click.Choice(["big", "small"]))

    result = _run_body(body, input="Ada\n\nBob\nred\nblue\n\n\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Name: ",
        "Count [3]: ",
        "Name? ",
        "Color (red, blue): ",
        "Color: ",
        "Y: ",
        "Size (big, small) [big]: ",
    ]
    for p in result.prompts:
        assert "Ada" not in p and "Bob" not in p
        assert "\n" not in p


def test_req2_ansi_text_recorded_unchanged():
    styled = click.style("Hi", fg="red")

    def body():
        click.prompt(styled)

    result = _run_body(body, input="x\n")
    assert result.exit_code == 0
    assert result.prompts == [styled + ": "]


def test_req3_confirm_rendering():
    def body():
        click.confirm("Continue?")
        click.confirm("Continue?", default=True)
        click.confirm("Continue?", default=None)
        click.confirm("Continue?", show_default=False)

    result = _run_body(body, input="y\n\ny\nn\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Continue? [y/N]: ",
        "Continue? [Y/n]: ",
        "Continue? [y/n]: ",
        "Continue?: ",
    ]


def test_req4_repeated_and_ordered_prompts():
    def body():
        click.prompt("Num", type=int)
        click.confirm("Sure?")
        click.prompt("Count", default=3)
        click.confirm("Again?", default=None)

    result = _run_body(body, input="abc\n7\nmaybe\ny\n\n\nyes\n")
    assert result.exit_code == 0, result.output
    assert "Error: 'abc' is not a valid integer." in result.output
    assert "Error: invalid input" in result.output
    assert result.prompts == [
        "Num: ",
        "Num: ",
        "Sure? [y/N]: ",
        "Sure? [y/N]: ",
        "Count [3]: ",
        "Again? [y/n]: ",
        "Again? [y/n]: ",
    ]

    @click.command()
    @click.option("--n", prompt="Number", type=int)
    def cli(n):
        click.echo(n)

    runner = CliRunner()
    assert runner.invoke(cli, ["--n", "5"]).prompts == []
    assert runner.invoke(cli, input="abc\n3\n").prompts == ["Number: ", "Number: "]


def test_req5_hidden_and_confirmation_prompts():
    @click.command()
    def cli():
        pw = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        click.echo(f"len={len(pw)}")

    result = CliRunner().invoke(cli, input="a\nb\nsecret\nsecret\n")
    assert result.exit_code == 0, result.output
    assert "Error: The two entered values do not match." in result.output
    assert result.prompts == [
        "Password: ",
        "Repeat for confirmation: ",
        "Password: ",
        "Repeat for confirmation: ",
    ]
    assert result.output.splitlines()[-1] == "len=6"

    def body():
        click.prompt("Token", hide_input=True)
        click.prompt("Code", confirmation_prompt="Again")

    result2 = _run_body(body, input="t\nc\nc\n")
    assert result2.exit_code == 0, result2.output
    assert result2.prompts == ["Token: ", "Code: ", "Again: "]


def test_req6_option_prompts_envvars_and_stderr():
    @click.command()
    @click.option("--name", prompt=True)
    @click.option("--count", prompt="How many", default=1, type=int)
    def cli(name, count):
        click.echo(f"{name} x{count}")

    runner = CliRunner()
    result = runner.invoke(cli, input="Ada\n\n")
    assert result.prompts == ["Name: ", "How many [1]: "]
    assert result.output == "Name: Ada\nHow many [1]: \nAda x1\n"

    assert runner.invoke(cli, ["--name", "Bo", "--count", "2"]).prompts == []
    r_auto = runner.invoke(
        cli, auto_envvar_prefix="APP", env={"APP_NAME": "Cy", "APP_COUNT": "4"}
    )
    assert r_auto.exit_code == 0, r_auto.output
    assert r_auto.prompts == []
    assert "Cy x4" in r_auto.output

    @click.command()
    @click.option("--val", prompt="Value", envvar="MY_TEST_VAL")
    def cli_env(val):
        click.echo(val)

    r_env = runner.invoke(cli_env, env={"MY_TEST_VAL": "q"})
    assert r_env.prompts == []
    assert r_env.output == "q\n"

    @click.command()
    @click.option("--force", is_flag=True, default=False, prompt="Force it")
    def cli_flag(force):
        click.echo(f"force={force}")

    r_flag = runner.invoke(cli_flag, input="y\n")
    assert r_flag.exit_code == 0, r_flag.output
    assert len(r_flag.prompts) == 1
    assert r_flag.prompts[0].startswith("Force it [")
    assert r_flag.prompts[0].endswith("]: ")

    def body():
        click.prompt("Secret", err=True)
        click.confirm("Ok?", err=True)

    r_err = _run_body(body, input="s\ny\n")
    assert r_err.exit_code == 0, r_err.output
    assert r_err.prompts == ["Secret: ", "Ok? [y/N]: "]


def test_req7_prompts_kept_on_failure():
    def exhausted():
        click.prompt("A")
        click.prompt("B")

    r1 = _run_body(exhausted, input="x\n")
    assert r1.exit_code == 1
    assert r1.prompts == ["A: ", "B: "]

    def aborting():
        click.confirm("Delete?", abort=True)
        click.echo("deleted")

    r2 = _run_body(aborting, input="maybe\nn\n")
    assert r2.prompts == ["Delete? [y/N]: ", "Delete? [y/N]: "]
    assert r2.exit_code == 1
    assert "Error: invalid input" in r2.output
    assert "deleted" not in r2.output

    def raising():
        click.prompt("First")
        click.confirm("Second?")
        raise RuntimeError("boom")

    r3 = _run_body(raising, input="a\ny\n", catch_exceptions=True)
    assert isinstance(r3.exception, RuntimeError)
    assert r3.prompts == ["First: ", "Second? [y/N]: "]


def test_req8_behaviour_unchanged_and_restored(monkeypatch):
    before = (
        click.prompt,
        click.confirm,
        click.termui.prompt,
        click.termui.confirm,
        click.termui.visible_prompt_func,
        click.termui.hidden_prompt_func,
    )

    def body():
        click.prompt("Name")
        click.pause()
        click.confirm("Go?")

    result = _run_body(body, input="Ada\ny\n")
    assert result.exit_code == 0, result.output
    assert result.output == "Name: Ada\nGo? [y/N]: y\n"
    assert result.prompts == ["Name: ", "Go? [y/N]: "]

    def failing():
        click.prompt("Q")
        raise ValueError("x")

    r_fail = _run_body(failing, input="v\n")
    assert isinstance(r_fail.exception, ValueError)

    after = (
        click.prompt,
        click.confirm,
        click.termui.prompt,
        click.termui.confirm,
        click.termui.visible_prompt_func,
        click.termui.hidden_prompt_func,
    )
    for b, a in zip(before, after):
        assert a is b

    # Outside invoke: prompting works as before and nothing is recorded.
    # Finite answers: 'val' for the prompt, 'n' for the confirm; any extra
    # read raises EOFError (-> Abort) instead of looping forever.
    answers = ["val", "n"]

    def fake_input(text):
        if not answers:
            raise EOFError()
        return answers.pop(0)

    monkeypatch.setattr(click.termui, "visible_prompt_func", fake_input)
    assert click.prompt("Outside") == "val"
    assert click.confirm("Outside?") is False
    assert answers == []
    assert result.prompts == ["Name: ", "Go? [y/N]: "]
    assert r_fail.prompts == ["Q: "]

    r_again = _run_body(lambda: click.echo("none"))
    assert r_again.prompts == []
