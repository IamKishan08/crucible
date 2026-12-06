import sys

import click
import pytest
from click.testing import CliRunner


def test_req1_result_prompts_attribute_and_constructor():
    from click.testing import Result

    runner = CliRunner()
    r1 = Result(runner, b"", b"", b"", None, 0, None)
    r2 = Result(runner, b"", b"", b"", None, 0, None, None)
    assert r1.prompts == []
    assert r2.prompts == []
    assert r1.prompts is not r2.prompts

    r3 = Result(runner, b"", b"", b"", None, 0, None, prompts=None)
    assert r3.prompts == []

    r4 = Result(runner, b"", b"", b"", None, 0, None, None, prompts=["A: ", "A: "])
    assert r4.prompts == ["A: ", "A: "]

    r5 = Result(
        runner=runner,
        stdout_bytes=b"x",
        stderr_bytes=b"",
        output_bytes=b"x",
        return_value=None,
        exit_code=0,
        exception=None,
        exc_info=None,
        prompts=["B"],
    )
    assert r5.prompts == ["B"]
    assert r5.stdout == "x"
    assert r5.exit_code == 0

    # prompts is keyword-only
    with pytest.raises(TypeError):
        Result(runner, b"", b"", b"", None, 0, None, None, ["x"])

    @click.command()
    def quiet():
        click.echo("hi")

    @click.command()
    def boom():
        raise RuntimeError("fail")

    res = runner.invoke(quiet)
    assert res.exit_code == 0
    assert isinstance(res.prompts, list)
    assert res.prompts == []

    res = runner.invoke(boom)
    assert isinstance(res.exception, RuntimeError)
    assert isinstance(res.prompts, list)
    assert res.prompts == []


def test_req2_prompt_string_composition():
    @click.command()
    def cli():
        click.prompt("Name", prompt_suffix="")
        click.prompt("Name", prompt_suffix=":   ")
        click.prompt("Pick", type=click.Choice(["a", "b"]), default="a")
        click.prompt("Pick", type=click.Choice(["a", "b"]), show_choices=False)
        click.prompt("Size", default="1", show_default=False)
        click.prompt("City", default="Paris")
        click.prompt("Plain")

    result = CliRunner().invoke(cli, input="alice\nbob\nb\na\n3\nRome\nzed\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Name",
        "Name:   ",
        "Pick (a, b) [a]: ",
        "Pick: ",
        "Size: ",
        "City [Paris]: ",
        "Plain: ",
    ]
    for entry in result.prompts:
        assert "\n" not in entry
        for typed in ("alice", "bob", "Rome", "zed"):
            assert typed not in entry


def test_req3_confirm_string_composition():
    @click.command()
    def cli():
        click.confirm("Continue?")
        click.confirm("Continue?", default=True)
        click.confirm("Continue?", default=None)
        click.confirm("Continue?", default=True, show_default=False)
        click.confirm("Continue?", default=False, show_default=False)
        click.confirm("Go", prompt_suffix="? ")

    result = CliRunner().invoke(cli, input="y\nn\ny\ny\nn\ny\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Continue? [y/N]: ",
        "Continue? [Y/n]: ",
        "Continue? [y/n]: ",
        "Continue?: ",
        "Continue?: ",
        "Go [y/N]? ",
    ]


def test_req4_repeated_prompts_and_confirmation():
    @click.command()
    def cli():
        click.prompt("Age", type=int)
        click.prompt("Name")
        click.confirm("Ok?")
        click.prompt("Pin", confirmation_prompt=True)
        click.prompt("Code", confirmation_prompt="Again", prompt_suffix="> ")

    result = CliRunner().invoke(
        cli, input="abc\n30\n\nBob\nmaybe\ny\n1\n2\n3\n3\nx\nx\n"
    )
    assert result.exit_code == 0, result.output
    assert "Error: invalid input" in result.output
    assert "Error: The two entered values do not match." in result.output
    assert result.prompts == [
        "Age: ",
        "Age: ",
        "Name: ",
        "Name: ",
        "Ok? [y/N]: ",
        "Ok? [y/N]: ",
        "Pin: ",
        "Repeat for confirmation: ",
        "Pin: ",
        "Repeat for confirmation: ",
        "Code> ",
        "Again> ",
    ]

    @click.command()
    @click.option("--name", prompt=True, default="World")
    @click.option("--age", prompt="Your age", type=int)
    def example(name, age):
        click.echo(f"{name} {age}")

    r = CliRunner().invoke(example, input="\nabc\n30\n")
    assert r.exit_code == 0
    assert r.prompts == ["Name [World]: ", "Your age: ", "Your age: "]


def test_req5_hidden_and_stderr_prompts_in_one_list():
    @click.command()
    def cli():
        click.prompt("Secret", hide_input=True)
        click.prompt("A", err=True)
        click.prompt("B")
        click.confirm("C?", err=True)
        click.prompt("Pw", hide_input=True, confirmation_prompt=True)

    result = CliRunner().invoke(cli, input="s3cret\n1\n2\ny\na\nb\nc\nc\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Secret: ",
        "A: ",
        "B: ",
        "C? [y/N]: ",
        "Pw: ",
        "Repeat for confirmation: ",
        "Pw: ",
        "Repeat for confirmation: ",
    ]
    assert not any("s3cret" in p for p in result.prompts)


def test_req5_prompt_recorded_before_abort():
    runner = CliRunner()

    @click.command()
    def cli():
        click.prompt("First")
        click.prompt("Second")

    r = runner.invoke(cli, input="x\n")
    assert r.exit_code == 1
    assert "Aborted!" in r.output
    assert r.prompts == ["First: ", "Second: "]

    @click.command()
    def hidden():
        click.prompt("Hidden", hide_input=True)

    r = runner.invoke(hidden)
    assert r.exit_code == 1
    assert r.prompts == ["Hidden: "]

    @click.command()
    def sure():
        click.confirm("Sure?", abort=True)
        click.echo("after")

    r = runner.invoke(sure, input="n\n")
    assert r.exit_code == 1
    assert "after" not in r.output
    assert r.prompts == ["Sure? [y/N]: "]

    @click.command()
    @click.option("--token", prompt=True, envvar="REQ5_CLICK_TOKEN_VAR")
    def tok(token):
        click.echo(token)

    r = runner.invoke(tok)
    assert r.exit_code == 1
    assert r.prompts == ["Token: "]


def test_req6_ansi_styling_depends_on_color():
    @click.command()
    def cli():
        click.prompt(click.style("Name", fg="red"))
        click.confirm(click.style("Go?", fg="green"))

    runner = CliRunner()
    r = runner.invoke(cli, input="a\ny\n")
    assert r.exit_code == 0, r.output
    assert r.prompts == ["Name: ", "Go? [y/N]: "]

    r = runner.invoke(cli, input="a\ny\n", color=False)
    assert r.prompts == ["Name: ", "Go? [y/N]: "]

    r = runner.invoke(cli, input="a\ny\n", color=True)
    assert r.exit_code == 0, r.output
    assert r.prompts == [
        "\x1b[31mName\x1b[0m: ",
        "\x1b[32mGo?\x1b[0m [y/N]: ",
    ]


def test_req7_option_prompt_forms():
    @click.command()
    @click.option("--user-name", prompt=True)
    @click.option("--level", prompt=True, default="low")
    @click.option("--force", is_flag=True, prompt="Force?")
    def cli(user_name, level, force):
        click.echo(f"{user_name}|{level}|{force}")

    runner = CliRunner()
    r = runner.invoke(cli, input="bob\n\ny\n")
    assert r.exit_code == 0, r.output
    assert "bob|low|True" in r.output
    assert r.prompts == ["User name: ", "Level [low]: ", "Force? [y/N]: "]

    r = runner.invoke(cli, ["--level", "high", "--force"], input="bob\n")
    assert r.exit_code == 0, r.output
    assert r.prompts == ["User name: "]


def test_req7_option_prompt_skipped_by_envvar_and_nested_order():
    @click.command()
    @click.option("--token", prompt=True, envvar="REQ7_CLICK_TOKEN_VAR")
    @click.option("--name", prompt=True)
    def cli(token, name):
        click.echo(f"{token}|{name}")

    runner = CliRunner()
    r = runner.invoke(cli, input="t\nn\n")
    assert r.exit_code == 0, r.output
    assert r.prompts == ["Token: ", "Name: "]

    r = runner.invoke(cli, input="n\n", env={"REQ7_CLICK_TOKEN_VAR": "x"})
    assert r.exit_code == 0, r.output
    assert r.prompts == ["Name: "]

    r = runner.invoke(
        cli,
        input="t\n",
        env={"REQ7CLICKAPP_NAME": "auto"},
        auto_envvar_prefix="REQ7CLICKAPP",
    )
    assert r.exit_code == 0, r.output
    assert "t|auto" in r.output
    assert r.prompts == ["Token: "]

    r = CliRunner(env={"REQ7_CLICK_TOKEN_VAR": "y"}).invoke(cli, input="n\n")
    assert r.exit_code == 0, r.output
    assert r.prompts == ["Name: "]

    r = runner.invoke(cli, ["--name", "z"], env={"REQ7_CLICK_TOKEN_VAR": "x"})
    assert r.exit_code == 0, r.output
    assert r.prompts == []

    @click.group()
    @click.option("--org", prompt=True)
    def grp(org):
        pass

    @grp.command()
    @click.option("--repo", prompt=True)
    def sub(repo):
        click.echo(repo)

    r = runner.invoke(grp, ["sub"], input="o\nr\n")
    assert r.exit_code == 0, r.output
    assert r.prompts == ["Org: ", "Repo: "]


def test_req8_resilient_parsing_records_nothing():
    @click.command()
    @click.option("--name", prompt=True)
    def cli(name):
        click.echo(f"name={name}")

    runner = CliRunner()
    r = runner.invoke(
        cli,
        prog_name="cli",
        env={"_CLI_COMPLETE": "bash_complete", "COMP_WORDS": "cli ", "COMP_CWORD": "1"},
    )
    assert r.prompts == []

    r = runner.invoke(cli, resilient_parsing=True)
    assert r.prompts == []

    # sanity: without resilient parsing it does prompt
    r = runner.invoke(cli, input="a\n")
    assert r.prompts == ["Name: "]


def test_req9_prompts_kept_on_exceptions_and_standalone_false():
    runner = CliRunner()

    @click.command()
    def crash():
        click.prompt("Name")
        raise RuntimeError("boom")

    r = runner.invoke(crash, input="a\n")
    assert isinstance(r.exception, RuntimeError)
    assert r.prompts == ["Name: "]

    @click.command()
    @click.pass_context
    def leave(ctx):
        click.confirm("Exit?")
        ctx.exit(3)

    r = runner.invoke(leave, input="y\n")
    assert r.exit_code == 3
    assert r.prompts == ["Exit? [y/N]: "]

    @click.command()
    def sysexit():
        click.prompt("Code", type=int)
        sys.exit(5)

    r = runner.invoke(sysexit, input="x\n4\n")
    assert r.exit_code == 5
    assert r.prompts == ["Code: ", "Code: "]

    @click.command()
    def ret():
        a = click.prompt("A")
        b = click.prompt("B", type=int)
        return f"{a}-{b}"

    r = runner.invoke(ret, input="x\nbad\n4\n", standalone_mode=False)
    assert r.return_value == "x-4"
    assert r.prompts == ["A: ", "B: ", "B: "]


def test_req10_isolation_between_invocations(monkeypatch):
    @click.command()
    @click.option("--name", prompt=True)
    def cli(name):
        click.echo(name)

    runner = CliRunner()
    r1 = runner.invoke(cli, input="a\n")
    r2 = runner.invoke(cli, input="\nb\n")
    assert r1.prompts == ["Name: "]
    assert r2.prompts == ["Name: ", "Name: "]
    assert r1.prompts is not r2.prompts
    r3 = runner.invoke(cli, ["--name", "c"])
    assert r3.prompts == []
    assert r1.prompts == ["Name: "]
    assert r2.prompts == ["Name: ", "Name: "]

    @click.command()
    def crash():
        click.prompt("Before")
        raise ValueError("propagate")

    with pytest.raises(ValueError):
        runner.invoke(crash, input="v\n", catch_exceptions=False)

    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda prompt: "y")
    assert click.prompt("Outside") == "y"
    assert click.confirm("Outside?") is True
    monkeypatch.undo()

    r4 = runner.invoke(cli, input="d\n")
    assert r4.exit_code == 0, r4.output
    assert r4.prompts == ["Name: "]
    assert r1.prompts == ["Name: "]
    assert r2.prompts == ["Name: ", "Name: "]
    assert r3.prompts == []
    for res in (r1, r2, r3, r4):
        assert not any("Outside" in p or "Before" in p for p in res.prompts)
