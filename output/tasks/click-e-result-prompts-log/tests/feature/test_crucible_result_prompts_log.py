import inspect

import click


def test_req1_result_init_and_fresh_lists():
    from click.testing import CliRunner
    from click.testing import Result

    runner = CliRunner()
    r1 = Result(runner, b"o", b"", b"o", 42, 0, None)
    r2 = Result(runner, b"o", b"", b"o", 42, 0, None, None)
    assert r1.prompts == []
    assert isinstance(r1.prompts, list)
    assert r2.prompts == []
    assert r1.prompts is not r2.prompts
    assert r1.return_value == 42
    assert r1.exit_code == 0
    assert r1.exception is None

    given = ["A: ", "B [1]: "]
    r3 = Result(runner, b"", b"", b"", None, 0, None, exc_info=None, prompts=given)
    assert r3.prompts is given
    assert r3.prompts == ["A: ", "B [1]: "]
    r4 = Result(runner, b"", b"", b"", None, 0, None, None, given)
    assert r4.prompts is given

    params = list(inspect.signature(Result.__init__).parameters)
    assert "prompts" in params
    assert params.index("prompts") == params.index("exc_info") + 1

    @click.command()
    def quiet():
        click.echo("hi")

    a = runner.invoke(quiet)
    b = runner.invoke(quiet)
    assert a.prompts == []
    assert isinstance(a.prompts, list)
    assert a.prompts is not b.prompts

    @click.command()
    def ask():
        click.prompt("Name")

    c = runner.invoke(ask, input="x\n")
    d = runner.invoke(ask, input="y\n")
    assert c.prompts == ["Name: "]
    assert d.prompts == ["Name: "]
    assert c.prompts is not d.prompts
    assert a.prompts == [] and b.prompts == []


def test_req2_prompt_rendering():
    from click.testing import CliRunner

    styled = click.style("Styled", fg="red")

    @click.command()
    def cli():
        click.prompt("Name")
        click.prompt("Count", default=3)
        click.prompt("Name", prompt_suffix="? ")
        click.prompt("Pick", type=click.Choice(["a", "b"]))
        click.prompt("Pick", type=click.Choice(["a", "b"]), show_choices=False)
        click.prompt("X", default="d", show_default="dee")
        click.prompt("Y", default="d", show_default=False)
        click.prompt(styled)
        click.prompt("Err", err=True)

    result = CliRunner().invoke(cli, input="n\n7\nm\na\nb\nq\nr\ns\ne\n")
    assert result.exit_code == 0, result.output
    assert len(result.prompts) == 9
    expected = {
        0: "Name: ",
        1: "Count [3]: ",
        2: "Name? ",
        3: "Pick (a, b): ",
        4: "Pick: ",
        6: "Y: ",
        7: styled + ": ",
        8: "Err: ",
    }
    for idx, value in expected.items():
        assert result.prompts[idx] == value

    # show_default given as a string: the recorded entry is exactly what
    # Click rendered to the terminal, containing the string in brackets.
    x_entry = result.prompts[5]
    assert x_entry.startswith("X [")
    assert x_entry.endswith("]: ")
    assert "dee" in x_entry
    assert x_entry + "q\n" in result.output

    for entry in result.prompts:
        assert "\n" not in entry


def test_req3_confirm_rendering():
    from click.testing import CliRunner

    @click.command()
    def cli():
        click.confirm("Continue?")
        click.confirm("Continue?", default=True)
        click.confirm("Continue?", default=None)
        click.confirm("Continue?", show_default=False)

    result = CliRunner().invoke(cli, input="y\nn\ny\nn\n")
    assert result.exit_code == 0, result.output
    assert result.prompts == [
        "Continue? [y/N]: ",
        "Continue? [Y/n]: ",
        "Continue? [y/n]: ",
        "Continue?: ",
    ]


def test_req4_repeated_prompts_in_order():
    from click.testing import CliRunner

    @click.command()
    def cli():
        n = click.prompt("Number", type=int)
        ok = click.confirm("Sure?")
        d = click.prompt("Dflt", default="z")
        click.echo(f"{n} {ok} {d}")

    result = CliRunner().invoke(cli, input="abc\n3\nmaybe\ny\n\n")
    assert result.exit_code == 0, result.output
    assert "Error: 'abc' is not a valid integer." in result.output
    assert "Error: invalid input" in result.output
    assert result.prompts == [
        "Number: ",
        "Number: ",
        "Sure? [y/N]: ",
        "Sure? [y/N]: ",
        "Dflt [z]: ",
    ]
    assert result.output.splitlines()[-1] == "3 True z"

    @click.command()
    @click.option("--n", prompt="Number", type=int)
    def opt(n):
        click.echo(n)

    runner = CliRunner()
    assert runner.invoke(opt, ["--n", "5"]).prompts == []
    assert runner.invoke(opt, input="abc\n3\n").prompts == ["Number: ", "Number: "]


def test_req5_hidden_and_confirmation_prompts():
    from click.testing import CliRunner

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
        click.prompt("Token", hide_input=True)
        click.prompt("Code", confirmation_prompt="Again")
        click.prompt("Pin", confirmation_prompt="Again", prompt_suffix="> ")

    result2 = CliRunner().invoke(cli2, input="t\nc\nc\np\np\n")
    assert result2.exit_code == 0, result2.output
    assert result2.prompts == ["Token: ", "Code: ", "Again: ", "Pin> ", "Again> "]


def test_req6_option_prompts_and_sources():
    from click.testing import CliRunner

    @click.command()
    @click.option("--name", prompt=True)
    @click.option("--count", prompt="How many", default=1, type=int)
    def cli(name, count):
        click.echo(f"{name} x{count}")

    runner = CliRunner()
    result = runner.invoke(cli, input="Ada\n\n")
    assert result.prompts == ["Name: ", "How many [1]: "]
    assert result.output == "Name: Ada\nHow many [1]: \nAda x1\n"

    assert runner.invoke(cli, ["--name", "B", "--count", "2"]).prompts == []
    assert runner.invoke(cli, ["--name", "B"], input="\n").prompts == [
        "How many [1]: "
    ]

    @click.command()
    @click.option("--force", is_flag=True, prompt="Force it?")
    def flag(force):
        click.echo(f"force={force}")

    r = runner.invoke(flag, input="y\n")
    assert r.exit_code == 0, r.output
    assert len(r.prompts) == 1
    assert r.prompts[0].startswith("Force it? [")
    assert r.prompts[0].endswith("]: ")
    assert r.output.splitlines()[-1] == "force=True"

    @click.command()
    def errp():
        click.prompt("Secret", err=True)
        click.confirm("Go?", err=True)

    r = runner.invoke(errp, input="s\ny\n")
    assert r.prompts == ["Secret: ", "Go? [y/N]: "]

    @click.command()
    @click.option("--name", prompt=True, envvar="MY_TEST_NAME")
    def env(name):
        click.echo(name)

    r = runner.invoke(env, env={"MY_TEST_NAME": "zed"})
    assert r.prompts == []
    assert r.output == "zed\n"

    @click.command()
    @click.option("--name", prompt=True)
    def auto(name):
        click.echo(name)

    r = runner.invoke(auto, auto_envvar_prefix="APPX", env={"APPX_NAME": "q"})
    assert r.prompts == []
    assert r.output == "q\n"


def test_req7_prompts_kept_on_failure():
    from click.testing import CliRunner

    runner = CliRunner()

    @click.command()
    def two():
        click.prompt("First")
        click.prompt("Second")

    r = runner.invoke(two, input="a\n")
    assert r.exit_code == 1
    assert r.prompts == ["First: ", "Second: "]

    r = runner.invoke(two)
    assert r.exit_code == 1
    assert r.prompts == ["First: "]

    @click.command()
    def cli():
        click.confirm("Delete?", abort=True)
        click.echo("deleted")

    r = runner.invoke(cli, input="maybe\nn\n")
    assert r.prompts == ["Delete? [y/N]: ", "Delete? [y/N]: "]
    assert r.exit_code == 1
    assert "Error: invalid input" in r.output
    assert "deleted" not in r.output

    @click.command()
    def boom():
        click.prompt("A")
        click.confirm("B?")
        raise RuntimeError("kaboom")

    r = runner.invoke(boom, input="x\ny\n", catch_exceptions=True)
    assert isinstance(r.exception, RuntimeError)
    assert r.prompts == ["A: ", "B? [y/N]: "]


def test_req8_output_unchanged_and_recording_restored(monkeypatch, capsys):
    from click.testing import CliRunner

    runner = CliRunner()

    @click.command()
    def ask():
        click.prompt("Name")
        click.echo("done")

    result = runner.invoke(ask, input="Ada\n")
    assert result.output == "Name: Ada\ndone\n"
    assert result.stdout == "Name: Ada\ndone\n"
    assert result.prompts == ["Name: "]

    @click.command()
    def boom():
        click.prompt("Inside")
        raise RuntimeError("x")

    failed = runner.invoke(boom, input="v\n")
    assert failed.prompts == ["Inside: "]

    # Outside invoke: nothing is recorded into earlier results.
    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda p: "val")
    assert click.prompt("Outside") == "val"
    monkeypatch.setattr(click.termui, "visible_prompt_func", lambda p: "y")
    assert click.confirm("Out?") is True
    capsys.readouterr()
    monkeypatch.undo()
    assert result.prompts == ["Name: "]
    assert failed.prompts == ["Inside: "]

    # A fresh invocation afterwards still records only its own prompts.
    again = runner.invoke(ask, input="Bo\n")
    assert again.prompts == ["Name: "]
    assert again.output == "Name: Bo\ndone\n"

    # pause and getchar are not recorded
    @click.command()
    def misc():
        click.pause()
        click.getchar()
        click.echo("ok")

    r = runner.invoke(misc, input="x")
    assert r.prompts == []
