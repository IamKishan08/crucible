import click
import pytest
from click.testing import CliRunner


def test_req1_result_prompts_attribute_and_fresh_lists():
    from click.testing import Result

    runner = CliRunner()
    r1 = Result(runner, b"", b"", b"", None, 0, None)
    r2 = Result(runner, b"", b"", b"", None, 0, None, None)
    assert r1.prompts == []
    assert isinstance(r1.prompts, list)
    assert r2.prompts == []
    assert r1.prompts is not r2.prompts
    r3 = Result(runner, b"", b"", b"", None, 0, None, prompts=None)
    assert r3.prompts == []
    given = ["Name: ", "Continue? [y/N]: "]
    r4 = Result(runner, b"", b"", b"", None, 0, None, None, given)
    assert r4.prompts == ["Name: ", "Continue? [y/N]: "]
    assert r4.prompts is given
    r5 = Result(
        runner, b"o", b"", b"o", 5, 0, None, exc_info=None, prompts=["X: "]
    )
    assert r5.prompts == ["X: "]
    assert r5.return_value == 5
    assert r5.exit_code == 0

    @click.command()
    def plain():
        click.echo("hello")

    res = runner.invoke(plain)
    assert res.exit_code == 0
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
    c = runner.invoke(plain)
    assert c.prompts == []


def test_req2_prompt_full_rendered_text():
    @click.command()
    def cli():
        click.prompt("Name")
        click.prompt("Count", default=3)
        click.prompt("Name", prompt_suffix="? ")
        click.prompt("Pick", type=click.Choice(["a", "b"]))
        click.prompt("Pick", type=click.Choice(["a", "b"]), show_choices=False)
        click.prompt("Hid", default="q", show_default=False)
        click.prompt(click.style("Hi", fg="red"))

    result = CliRunner().invoke(
        cli, input="Ada\n7\nBob\na\nb\n\nzz\n"
    )
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Name: ",
        "Count [3]: ",
        "Name? ",
        "Pick (a, b): ",
        "Pick: ",
        "Hid: ",
        click.style("Hi", fg="red") + ": ",
    ]
    for entry in result.prompts:
        assert "\n" not in entry
        assert "Ada" not in entry


def test_req3_confirm_rendered_text():
    @click.command()
    def cli():
        click.confirm("Continue?")
        click.confirm("Continue?", default=True)
        click.confirm("Continue?", default=None)
        click.confirm("Continue?", show_default=False)

    result = CliRunner().invoke(cli, input="y\ny\ny\ny\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Continue? [y/N]: ",
        "Continue? [Y/n]: ",
        "Continue? [y/n]: ",
        "Continue?: ",
    ]


def test_req4_repeated_displays_and_order():
    @click.command()
    def cli():
        n = click.prompt("Number", type=int)
        ok = click.confirm("Sure?")
        name = click.prompt("Name", default="bob")
        click.echo(f"{n} {ok} {name}")

    result = CliRunner().invoke(cli, input="abc\nx\n3\nwhat\nmaybe\ny\n\n")
    assert result.exit_code == 0, result.output
    assert "Error: 'abc' is not a valid integer." in result.output
    assert "Error: invalid input" in result.output
    assert result.prompts == [
        "Number: ",
        "Number: ",
        "Number: ",
        "Sure? [y/N]: ",
        "Sure? [y/N]: ",
        "Sure? [y/N]: ",
        "Name [bob]: ",
    ]
    assert result.output.splitlines()[-1] == "3 True bob"

    @click.command()
    @click.option("--n", prompt="Number", type=int)
    def cli2(n):
        click.echo(n)

    runner = CliRunner()
    assert runner.invoke(cli2, ["--n", "5"]).prompts == []
    assert runner.invoke(cli2, input="abc\n3\n").prompts == ["Number: ", "Number: "]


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

    @click.command()
    def cli2():
        v = click.prompt("Code", confirmation_prompt="Again")
        h = click.prompt("Pin", hide_input=True)
        click.echo(f"{v}-{h}")

    result2 = CliRunner().invoke(cli2, input="x\nx\n1234\n")
    assert result2.exit_code == 0, result2.output
    assert result2.prompts == ["Code: ", "Again: ", "Pin: "]
    assert result2.output.splitlines()[-1] == "x-1234"


def test_req6_indirect_option_prompts_and_envvars():
    @click.command()
    @click.option("--name", prompt=True, envvar="MY_NAME_VAR")
    @click.option("--count", prompt="How many", default=1, type=int)
    @click.option("--force", is_flag=True, default=False, prompt="Force it")
    def cli(name, count, force):
        click.echo(f"{name} {count} {force}")

    runner = CliRunner()
    result = runner.invoke(cli, input="Ada\n\ny\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == ["Name: ", "How many [1]: ", "Force it [y/N]: "]
    assert result.output.splitlines()[-1] == "Ada 1 True"

    r2 = runner.invoke(cli, ["--name", "x", "--count", "2", "--force"])
    assert r2.exit_code == 0, r2.output
    assert r2.prompts == []

    r3 = runner.invoke(
        cli, ["--count", "2", "--force"], env={"MY_NAME_VAR": "envy"}
    )
    assert r3.exit_code == 0, r3.output
    assert r3.prompts == []
    assert r3.output.splitlines()[-1] == "envy 2 True"

    @click.command()
    @click.option("--city", prompt=True)
    def cli_auto(city):
        click.echo(city)

    r4 = runner.invoke(cli_auto, auto_envvar_prefix="APP", env={"APP_CITY": "Rome"})
    assert r4.exit_code == 0, r4.output
    assert r4.prompts == []
    assert "Rome" in r4.output

    @click.command()
    def cli_err():
        click.prompt("Err", err=True)
        click.confirm("Ok?", err=True)

    r5 = runner.invoke(cli_err, input="v\ny\n")
    assert r5.exit_code == 0, r5.output
    assert r5.prompts == ["Err: ", "Ok? [y/N]: "]
    assert "Err: " in r5.stderr


def test_req7_prompts_kept_on_failure():
    runner = CliRunner()

    @click.command()
    def exhaust():
        click.prompt("A")
        click.prompt("B")
        click.prompt("C")

    r1 = runner.invoke(exhaust, input="x\n")
    assert r1.exit_code == 1
    assert r1.prompts == ["A: ", "B: "]

    @click.command()
    def delete():
        click.confirm("Delete?", abort=True)
        click.echo("deleted")

    r2 = runner.invoke(delete, input="maybe\nn\n")
    assert r2.exit_code == 1
    assert "Error: invalid input" in r2.output
    assert "deleted" not in r2.output
    assert r2.prompts == ["Delete? [y/N]: ", "Delete? [y/N]: "]

    @click.command()
    def boom():
        click.prompt("Name")
        click.confirm("Go?")
        raise RuntimeError("kaboom")

    r3 = runner.invoke(boom, input="a\ny\n", catch_exceptions=True)
    assert isinstance(r3.exception, RuntimeError)
    assert r3.exit_code == 1
    assert r3.prompts == ["Name: ", "Go? [y/N]: "]


def test_req8_behaviour_unchanged_and_restored():
    orig_prompt = click.termui.prompt
    orig_confirm = click.termui.confirm
    orig_top_prompt = click.prompt
    orig_top_confirm = click.confirm
    orig_visible = click.termui.visible_prompt_func
    orig_hidden = click.termui.hidden_prompt_func

    @click.command()
    @click.option("--name", prompt=True)
    @click.option("--count", prompt="How many", default=1, type=int)
    def cli(name, count):
        click.echo(f"{name} x{count}")

    runner = CliRunner()
    result = runner.invoke(cli, input="Ada\n\n")
    assert result.exit_code == 0
    assert result.prompts == ["Name: ", "How many [1]: "]
    assert result.output == "Name: Ada\nHow many [1]: \nAda x1\n"
    assert result.stdout == "Name: Ada\nHow many [1]: \nAda x1\n"
    assert result.stderr == ""

    @click.command()
    def other():
        click.echo("Name: ")
        c = click.getchar()
        click.pause()
        click.echo(c)

    r2 = runner.invoke(other, input="x")
    assert r2.prompts == []

    @click.command()
    def failing():
        click.prompt("Q")
        raise ValueError("bad")

    r3 = runner.invoke(failing, input="a\n")
    assert isinstance(r3.exception, ValueError)
    assert r3.prompts == ["Q: "]

    with pytest.raises(ValueError):
        runner.invoke(failing, input="a\n", catch_exceptions=False)

    assert click.termui.prompt is orig_prompt
    assert click.termui.confirm is orig_confirm
    assert click.prompt is orig_top_prompt
    assert click.confirm is orig_top_confirm
    assert click.termui.visible_prompt_func is orig_visible
    assert click.termui.hidden_prompt_func is orig_hidden

    r4 = runner.invoke(cli, ["--name", "z", "--count", "4"])
    assert r4.prompts == []
    assert r4.output == "z x4\n"
