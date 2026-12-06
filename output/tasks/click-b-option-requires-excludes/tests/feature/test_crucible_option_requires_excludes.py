import click
import pytest
from click.testing import CliRunner


def test_req1_normalization_and_decorator_forwarding():
    opt = click.Option(["--a"])
    assert opt.requires == ()
    assert opt.excludes == ()
    assert opt.show_constraints is False

    opt = click.Option(["--a"], requires="password", excludes=None)
    assert opt.requires == ("password",)
    assert isinstance(opt.requires, tuple)
    assert opt.excludes == ()

    opt = click.Option(["--a"], excludes=["b", "a2", "b"], requires=("x", "y", "x", "z"))
    assert opt.excludes == ("b", "a2")
    assert opt.requires == ("x", "y", "z")

    opt = click.Option(["--a"], requires=["pw"], show_constraints=True)
    assert opt.show_constraints is True

    @click.command()
    @click.option(
        "--json",
        "as_json",
        is_flag=True,
        excludes=["as_csv", "as_yaml", "as_csv"],
        requires="out",
        show_constraints=True,
    )
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--yaml", "as_yaml", is_flag=True)
    @click.option("--out")
    def cli(as_json, as_csv, as_yaml, out):
        pass

    p = cli.params[0]
    assert p.name == "as_json"
    assert p.excludes == ("as_csv", "as_yaml")
    assert p.requires == ("out",)
    assert p.show_constraints is True
    assert cli.params[1].requires == ()
    assert cli.params[1].excludes == ()
    assert cli.params[1].show_constraints is False


def test_req2_constructor_validation_messages_and_order():
    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], requires=["b", 1])
    assert str(ei.value) == "'requires' must contain only parameter names (str), got int."

    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], excludes=["b", None])
    assert str(ei.value) == "'excludes' must contain only parameter names (str), got NoneType."

    # requires is checked before excludes
    with pytest.raises(TypeError) as ei:
        click.Option(["--a"], requires=["b", 3], excludes=[2.5])
    assert str(ei.value) == "'requires' must contain only parameter names (str), got int."

    # type check (a) happens before self check (b)
    with pytest.raises(TypeError):
        click.Option(["--a"], requires=["a", 3])

    with pytest.raises(ValueError) as ei:
        click.Option(["--a"], requires=["a"])
    assert str(ei.value) == "Option 'a' cannot require or exclude itself."

    # name computed from declarations before validation
    with pytest.raises(ValueError) as ei:
        click.Option(["--json", "as_json"], excludes="as_json")
    assert str(ei.value) == "Option 'as_json' cannot require or exclude itself."

    # self check (b) before both check (c)
    with pytest.raises(ValueError) as ei:
        click.Option(["--a"], requires=["b", "a"], excludes=["b"])
    assert str(ei.value) == "Option 'a' cannot require or exclude itself."

    with pytest.raises(ValueError) as ei:
        click.Option(["--a"], requires=["c", "b"], excludes=["b", "c"])
    assert str(ei.value) == "Option 'a' cannot both require and exclude 'c'."

    # decorator also validates
    with pytest.raises(ValueError) as ei:

        @click.command()
        @click.option("--x", requires="y", excludes=["y"])
        @click.option("--y")
        def cli(x, y):
            pass

    assert str(ei.value) == "Option 'x' cannot both require and exclude 'y'."


def test_req3_only_commandline_and_environment_count_as_provided():
    def make(**pw_kwargs):
        @click.command()
        @click.option("--user", requires="password")
        @click.option("--password", **pw_kwargs)
        def cli(user, password):
            click.echo(f"ok:{password}")

        return cli

    runner = CliRunner()
    expected = "Error: Option '--user' requires '--password'."

    r = runner.invoke(make(envvar="APP_PW"), ["--user", "bob"], env={"APP_PW": "s"})
    assert r.exit_code == 0, r.output
    assert "ok:s" in r.output

    r = runner.invoke(make(envvar="APP_PW"), ["--user", "bob"])
    assert r.exit_code == 2
    assert expected in r.output

    r = runner.invoke(
        make(),
        ["--user", "bob"],
        auto_envvar_prefix="APP",
        env={"APP_PASSWORD": "s2"},
    )
    assert r.exit_code == 0, r.output
    assert "ok:s2" in r.output

    r = runner.invoke(make(), ["--user", "bob"], default_map={"password": "dm"})
    assert r.exit_code == 2
    assert expected in r.output

    r = runner.invoke(make(default="d"), ["--user", "bob"])
    assert r.exit_code == 2
    assert expected in r.output

    r = runner.invoke(make(prompt=True), ["--user", "bob"], input="pw\n")
    assert r.exit_code == 2
    assert expected in r.output

    r = runner.invoke(make(), ["--user", "bob", "--password", "p"])
    assert r.exit_code == 0
    assert "ok:p" in r.output


def test_req3_req7_secondary_flag_count_and_multiple():
    @click.command()
    @click.option("--shout/--no-shout", default=False, requires="target")
    @click.option("-v", "--verbose", count=True, excludes="tag")
    @click.option("--tag", multiple=True)
    @click.option("--target")
    def cli(shout, verbose, tag, target):
        click.echo("ran")

    runner = CliRunner()
    r = runner.invoke(cli, ["--no-shout"])
    assert r.exit_code == 2
    assert "Error: Option '--shout' requires '--target'." in r.output
    assert "--no-shout'" not in r.output.splitlines()[-1]

    r = runner.invoke(cli, ["--no-shout", "--target", "t"])
    assert r.exit_code == 0, r.output

    r = runner.invoke(cli, ["-v", "--tag", "x"])
    assert r.exit_code == 2
    assert "Error: Option '--verbose' cannot be used with '--tag'." in r.output

    r = runner.invoke(cli, ["-v"])
    assert r.exit_code == 0, r.output

    # count default (0) is not provided, so --tag alone is fine
    r = runner.invoke(cli, ["--tag", "x", "--tag", "y"])
    assert r.exit_code == 0, r.output

    @click.command()
    @click.option("--x", is_flag=True, requires=["verbose", "tag"])
    @click.option("-v", "--verbose", count=True)
    @click.option("--tag", multiple=True)
    def cli2(x, verbose, tag):
        click.echo("ran")

    r = runner.invoke(cli2, ["--x"])
    assert r.exit_code == 2
    assert "Error: Option '--x' requires '--verbose', '--tag'." in r.output
    r = runner.invoke(cli2, ["--x", "-vv", "--tag", "a"])
    assert r.exit_code == 0, r.output


def test_req4_check_timing_precedence_and_group_scoping():
    calls = []

    @click.command()
    @click.option("--user", is_flag=True, requires="password")
    @click.option("--password")
    @click.option("--name")
    @click.option("--n", type=int)
    def cli(user, password, name, n):
        calls.append("cli")

    runner = CliRunner()
    r = runner.invoke(cli, ["--user"])
    assert r.exit_code == 2
    assert "Error: Option '--user' requires '--password'." in r.output
    assert calls == []

    r = runner.invoke(cli, ["--user", "--help"])
    assert r.exit_code == 0
    assert "Usage:" in r.output
    assert "requires '--password'" not in r.output

    with pytest.raises(click.BadParameter):
        cli.main(["--user", "--n", "abc"], standalone_mode=False)

    with pytest.raises(click.UsageError) as ei:
        cli.main(["--user", "extra"], standalone_mode=False)
    assert "unexpected extra argument" in ei.value.message
    assert "requires" not in ei.value.message

    @click.command()
    @click.option("--user", is_flag=True, requires="password")
    @click.option("--password")
    @click.option("--name", required=True)
    def cli_req(user, password, name):
        pass

    with pytest.raises(click.MissingParameter):
        cli_req.main(["--user"], standalone_mode=False)

    # group options checked before subcommand runs
    calls.clear()

    @click.group()
    @click.option("--verbose", is_flag=True, requires="config")
    @click.option("--config")
    def grp(verbose, config):
        calls.append("grp")

    @grp.command()
    def sub():
        calls.append("sub")

    r = runner.invoke(grp, ["--verbose", "sub"])
    assert r.exit_code == 2
    assert "Error: Option '--verbose' requires '--config'." in r.output
    assert calls == []

    with pytest.raises(click.UsageError) as ei:
        grp.main(["--verbose", "sub"], standalone_mode=False)
    assert ei.value.ctx.command is grp

    r = runner.invoke(grp, ["--verbose", "--config", "c", "sub"])
    assert r.exit_code == 0, r.output
    assert calls == ["grp", "sub"]

    # names never resolve against the parent context
    @click.group()
    @click.option("--config")
    def grp2(config):
        pass

    @grp2.command()
    @click.option("--a", is_flag=True, requires="config")
    def sub2(a):
        pass

    r = runner.invoke(grp2, ["--config", "c", "sub2", "--a"])
    assert isinstance(r.exception, TypeError)
    assert str(r.exception) == "Option 'a' references unknown parameter 'config'."

    # chained subcommands check in their own context
    @click.group(chain=True)
    def ch():
        pass

    @ch.command()
    @click.option("--a", is_flag=True, requires="b")
    @click.option("--b", is_flag=True)
    def one(a, b):
        click.echo("one")

    @ch.command()
    @click.option("--b", is_flag=True)
    def two(b):
        click.echo("two")

    r = runner.invoke(ch, ["one", "--a", "two", "--b"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires '--b'." in r.output

    r = runner.invoke(ch, ["one", "--a", "--b", "two"])
    assert r.exit_code == 0, r.output
    assert "one" in r.output and "two" in r.output


def test_req5_requires_semantics():
    @click.command()
    @click.option("--a", is_flag=True, requires=["b", "c", "d"])
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli(a, b, c, d):
        click.echo("ran")

    runner = CliRunner()
    r = runner.invoke(cli, ["--a", "--c"])
    assert r.exit_code == 2
    assert "Usage: cli [OPTIONS]" in r.output
    assert "Try 'cli --help' for help." in r.output
    assert r.output.splitlines()[-1] == "Error: Option '--a' requires '--b', '--d'."

    # not provided -> requires ignored
    r = runner.invoke(cli, ["--b"])
    assert r.exit_code == 0
    r = runner.invoke(cli, [])
    assert r.exit_code == 0
    r = runner.invoke(cli, ["--d", "--c", "--b", "--a"])
    assert r.exit_code == 0

    with pytest.raises(click.UsageError) as ei:
        cli.main(["--a"], standalone_mode=False)
    assert type(ei.value) is click.UsageError
    assert ei.value.message == "Option '--a' requires '--b', '--c', '--d'."
    assert ei.value.ctx.command is cli

    # not transitive
    @click.command()
    @click.option("--x", is_flag=True, requires="y")
    @click.option("--y", is_flag=True, requires="z")
    @click.option("--z", is_flag=True)
    def chain(x, y, z):
        pass

    with pytest.raises(click.UsageError) as ei:
        chain.main(["--x"], standalone_mode=False)
    assert ei.value.message == "Option '--x' requires '--y'."
    with pytest.raises(click.UsageError) as ei:
        chain.main(["--x", "--y"], standalone_mode=False)
    assert ei.value.message == "Option '--y' requires '--z'."


def test_req6_excludes_semantics():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, excludes=["as_csv", "as_yaml", "as_csv"])
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--yaml", "as_yaml", is_flag=True, envvar="OUT_YAML")
    def cli(as_json, as_csv, as_yaml):
        click.echo("ran")

    runner = CliRunner()
    with pytest.raises(click.UsageError) as ei:
        cli.main(["--yaml", "--json", "--csv"], standalone_mode=False)
    assert ei.value.message == "Option '--json' cannot be used with '--csv', '--yaml'."
    assert ei.value.ctx.command is cli

    # declared on one side only; declaring option named first
    r = runner.invoke(cli, ["--csv", "--json"])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1] == "Error: Option '--json' cannot be used with '--csv'."

    r = runner.invoke(cli, ["--json"], env={"OUT_YAML": "1"})
    assert r.exit_code == 2
    assert "Error: Option '--json' cannot be used with '--yaml'." in r.output

    r = runner.invoke(cli, ["--csv", "--yaml"])
    assert r.exit_code == 0
    r = runner.invoke(cli, ["--json"])
    assert r.exit_code == 0
    assert "ran" in r.output
    r = runner.invoke(cli, ["--json"], default_map={"as_csv": True})
    assert r.exit_code == 0, r.output


def test_req7_display_names():
    @click.command(context_settings={"token_normalize_func": lambda t: t.lower()})
    @click.option("-x", is_flag=True, requires=["user", "v", "src"])
    @click.option("-u", "--user")
    @click.option("-v", is_flag=True)
    @click.argument("src", required=False)
    def cli(x, user, v, src):
        pass

    with pytest.raises(click.UsageError) as ei:
        cli.main(["-x"], standalone_mode=False)
    assert ei.value.message == "Option '-x' requires '--user', '-v', 'SRC'."

    @click.command(context_settings={"token_normalize_func": lambda t: t.lower()})
    @click.option("-u", "--user", requires="password")
    @click.option("--password")
    def cli2(user, password):
        pass

    r = CliRunner().invoke(cli2, ["--USER", "bob"])
    assert r.exit_code == 2
    assert "Error: Option '--user' requires '--password'." in r.output
    r = CliRunner().invoke(cli2, ["-u", "bob"])
    assert "Error: Option '--user' requires '--password'." in r.output


def test_req8_evaluation_order_first_violation_only():
    @click.command()
    @click.option("--a", is_flag=True, excludes="b")
    @click.option("--b", is_flag=True, excludes="a")
    def cli(a, b):
        pass

    r = CliRunner().invoke(cli, ["--b", "--a"])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1] == "Error: Option '--a' cannot be used with '--b'."

    @click.command()
    @click.option("--p", is_flag=True, requires="c", excludes="q")
    @click.option("--q", is_flag=True, requires="d")
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli2(p, q, c, d):
        pass

    with pytest.raises(click.UsageError) as ei:
        cli2.main(["--q", "--p"], standalone_mode=False)
    assert ei.value.message == "Option '--p' requires '--c'."

    with pytest.raises(click.UsageError) as ei:
        cli2.main(["--q", "--p", "--c"], standalone_mode=False)
    assert ei.value.message == "Option '--p' cannot be used with '--q'."

    r = CliRunner().invoke(cli2, ["--q", "--p"])
    assert "'--d'" not in r.output
    assert r.output.count("Error:") == 1


def test_req9_unknown_names_and_resilient_parsing():
    @click.command()
    @click.option("--p", is_flag=True, requires="c")
    @click.option("--a", is_flag=True, requires=["c", "zz1"], excludes=["zz0"])
    @click.option("--b", is_flag=True, excludes="zz2")
    @click.option("--c", is_flag=True)
    def cli(p, a, b, c):
        click.echo("ran")

    runner = CliRunner()
    r = runner.invoke(cli, [])
    assert isinstance(r.exception, TypeError)
    assert not isinstance(r.exception, click.UsageError)
    assert str(r.exception) == "Option 'a' references unknown parameter 'zz1'."
    assert "ran" not in r.output

    # unknown-name check happens before violations are evaluated
    with pytest.raises(TypeError) as ei:
        cli.main(["--p"], standalone_mode=False)
    assert str(ei.value) == "Option 'a' references unknown parameter 'zz1'."

    with pytest.raises(TypeError) as ei:
        cli.main(["--p"])
    assert str(ei.value) == "Option 'a' references unknown parameter 'zz1'."

    @click.command()
    @click.option("--a", is_flag=True, excludes=["zz0"])
    def cli2(a):
        pass

    with pytest.raises(TypeError) as ei:
        cli2.main([], standalone_mode=False)
    assert str(ei.value) == "Option 'a' references unknown parameter 'zz0'."

    # resilient parsing skips everything
    ctx = cli.make_context("cli", ["--p", "--a"], resilient_parsing=True)
    assert ctx.params["p"] is True

    @click.command()
    @click.option("--json", "as_json", is_flag=True, excludes="as_csv")
    @click.option("--csv", "as_csv", is_flag=True)
    def cli3(as_json, as_csv):
        pass

    ctx = cli3.make_context("cli3", ["--json", "--csv"], resilient_parsing=True)
    assert ctx.params["as_json"] is True
    with pytest.raises(click.UsageError):
        cli3.make_context("cli3", ["--json", "--csv"])


def test_req10_info_dict_help_extra_and_help_output():
    @click.command()
    @click.option(
        "--mode",
        default="fast",
        show_default=True,
        envvar="MODE",
        show_envvar=True,
        required=True,
        requires=["out_dir", "ghost"],
        excludes="quiet",
        show_constraints=True,
        help="Mode.",
    )
    @click.option("-o", "--out-dir")
    @click.option("-q", "--quiet", is_flag=True, hidden=True)
    @click.option("--plain", requires="out_dir")
    @click.option("--shown", show_constraints=True)
    def cli(mode, out_dir, quiet, plain, shown):
        pass

    mode, out_dir, quiet, plain, shown = cli.params[:5]
    info = mode.to_info_dict()
    assert info["requires"] == ["out_dir", "ghost"]
    assert info["excludes"] == ["quiet"]
    assert info["name"] == "mode"
    # For an unconstrained option the keys may be omitted so that existing
    # exact info-dict comparisons in Click's own test suite keep passing.
    assert out_dir.to_info_dict().get("requires", []) == []
    assert out_dir.to_info_dict().get("excludes", []) == []
    assert plain.to_info_dict()["requires"] == ["out_dir"]

    ctx = click.Context(cli)
    extra = mode.get_help_extra(ctx)
    assert extra["requires"] == ["--out-dir", "ghost"]
    assert extra["excludes"] == ["--quiet"]
    p_extra = plain.get_help_extra(ctx)
    assert "requires" not in p_extra and "excludes" not in p_extra
    s_extra = shown.get_help_extra(ctx)
    assert "requires" not in s_extra and "excludes" not in s_extra

    record = mode.get_help_record(ctx)
    assert record is not None
    help_text = record[1]
    assert help_text.startswith("Mode.  [")
    assert help_text.endswith("; required; requires: --out-dir, ghost; excludes: --quiet]")
    assert help_text.index("MODE") < help_text.index("fast") < help_text.index("requires:")

    r = CliRunner().invoke(cli, ["--help"])
    assert r.exit_code == 0
    assert "requires:" in r.output

    def build(**kw):
        @click.command()
        @click.option("--json", "as_json", is_flag=True, help="Emit JSON.", **kw)
        @click.option("--csv", "as_csv", is_flag=True, help="Emit CSV.")
        def cli(as_json, as_csv):
            pass

        return cli

    runner = CliRunner()
    base = runner.invoke(build(), ["--help"]).output
    assert runner.invoke(build(excludes="as_csv"), ["--help"]).output == base
    assert runner.invoke(build(show_constraints=True), ["--help"]).output == base
    out = runner.invoke(build(excludes="as_csv", show_constraints=True), ["--help"]).output
    assert out == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --json  Emit JSON.  [excludes: --csv]\n"
        "  --csv   Emit CSV.\n"
        "  --help  Show this message and exit.\n"
    )
