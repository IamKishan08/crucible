import re

import click
import pytest
from click.testing import CliRunner


REQ_USER_PW = "Error: Option '--user' requires '--password'."


def _user_password_cli(**pw_attrs):
    @click.command()
    @click.option("-u", "--user", requires=["password"])
    @click.option("--password", **pw_attrs)
    def cli(user, password):
        click.echo(f"{user}:{password}")

    return cli


def test_req1_attributes_normalized_and_info_dict_unchanged():
    plain = click.Option(["--user"])
    assert plain.requires == ()
    assert plain.excludes == ()
    assert isinstance(plain.requires, tuple)
    assert isinstance(plain.excludes, tuple)

    single = click.Option(["--user"], requires="password", excludes="token")
    assert single.requires == ("password",)
    assert single.excludes == ("token",)

    as_list = click.Option(["--user"], requires=["b", "a", "c"], excludes=["z", "y"])
    assert as_list.requires == ("b", "a", "c")
    assert isinstance(as_list.requires, tuple)
    assert as_list.excludes == ("z", "y")
    assert isinstance(as_list.excludes, tuple)

    as_tuple = click.Option(["--user"], requires=("x", "y"), excludes=None)
    assert as_tuple.requires == ("x", "y")
    assert as_tuple.excludes == ()

    @click.command()
    @click.option("--a", requires="b", excludes=["c"])
    @click.option("--b")
    @click.option("--c")
    @click.option("--d")
    def cli(a, b, c, d):
        pass

    params = {p.name: p for p in cli.params}
    assert params["a"].requires == ("b",)
    assert params["a"].excludes == ("c",)
    assert params["d"].requires == ()
    assert params["d"].excludes == ()

    # to_info_dict must not gain new keys
    base_keys = set(click.Option(["--user"]).to_info_dict().keys())
    assert set(single.to_info_dict().keys()) == base_keys
    assert set(params["a"].to_info_dict().keys()) == base_keys
    assert "requires" not in base_keys
    assert "excludes" not in base_keys

    # Help output unchanged by constraints
    @click.command()
    @click.option("--a")
    @click.option("--b")
    def plain_cli(a, b):
        pass

    @click.command(name="plain-cli")
    @click.option("--a", requires="b", excludes=())
    @click.option("--b")
    def constrained_cli(a, b):
        pass

    h1 = CliRunner().invoke(plain_cli, ["--help"], prog_name="x").output
    h2 = CliRunner().invoke(constrained_cli, ["--help"], prog_name="x").output
    assert h1 == h2


def test_req2_req3_requires_rule_and_provided_sources():
    cli = _user_password_cli()
    r = CliRunner().invoke(cli, ["--user", "alice"])
    assert r.exit_code == 2
    assert r.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Option '--user' requires '--password'.\n"
    )

    r = CliRunner().invoke(cli, ["-u", "alice", "--password", "s3"])
    assert r.exit_code == 0
    assert r.output == "alice:s3\n"

    r = CliRunner().invoke(cli, [])
    assert r.exit_code == 0
    assert r.output == "None:None\n"

    # target provided alone, requiring option not provided -> fine
    r = CliRunner().invoke(cli, ["--password", "s3"])
    assert r.exit_code == 0
    assert r.output == "None:s3\n"

    # target default does not count as provided
    cli_def = _user_password_cli(default="dflt")
    r = CliRunner().invoke(cli_def, ["--user", "alice"])
    assert r.exit_code == 2
    assert REQ_USER_PW in r.output

    # default_map does not count as provided
    r = CliRunner().invoke(cli, ["--user", "alice"], default_map={"password": "dm"})
    assert r.exit_code == 2
    assert REQ_USER_PW in r.output

    # prompt does not count as provided
    cli_prompt = _user_password_cli(prompt=True)
    r = CliRunner().invoke(cli_prompt, ["--user", "alice"], input="pw\n")
    assert r.exit_code == 2
    assert REQ_USER_PW in r.output

    # requiring option with a default but not passed -> constraints ignored
    @click.command()
    @click.option("--user", default="x", requires="password")
    @click.option("--password")
    def cli2(user, password):
        click.echo(f"{user}:{password}")

    r = CliRunner().invoke(cli2, [])
    assert r.exit_code == 0
    assert r.output == "x:None\n"
    r = CliRunner().invoke(cli2, [], default_map={"user": "dm"})
    assert r.exit_code == 0
    assert r.output == "dm:None\n"

    # environment variables count as provided
    @click.command()
    @click.option("--user", envvar="APP_USER", requires="password")
    @click.option("--password", envvar="APP_PASSWORD")
    def cli3(user, password):
        click.echo(f"{user}:{password}")

    r1 = CliRunner().invoke(cli3, [], env={"APP_USER": "bob"})
    assert r1.exit_code == 2
    assert r1.output.splitlines()[-1] == REQ_USER_PW
    r2 = CliRunner().invoke(cli3, ["--user", "bob"], env={"APP_PASSWORD": "pw"})
    assert r2.exit_code == 0
    assert r2.output == "bob:pw\n"

    # the UsageError carries the current context
    with pytest.raises(click.UsageError) as exc_info:
        cli.make_context("cli", ["--user", "alice"])
    assert "Option '--user' requires '--password'." in str(exc_info.value)
    assert exc_info.value.ctx is not None
    assert exc_info.value.ctx.command is cli


def test_req4_excludes_rule_not_symmetric_and_self_ignored():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, excludes="as_yaml")
    @click.option("--yaml", "as_yaml", is_flag=True, default=True)
    def cli(as_json, as_yaml):
        click.echo(f"json={as_json} yaml={as_yaml}")

    r = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert r.exit_code == 2
    assert (
        r.output.splitlines()[-1]
        == "Error: Option '--json' cannot be used together with '--yaml'."
    )
    r = CliRunner().invoke(cli, ["--json"])
    assert r.exit_code == 0
    assert r.output == "json=True yaml=True\n"

    # default_map for excluded option does not count
    r = CliRunner().invoke(cli, ["--json"], default_map={"as_yaml": True})
    assert r.exit_code == 0

    # Not symmetric: only the option listing the name is checked.
    @click.command()
    @click.option("--a", excludes="b")
    @click.option("--b")
    def cli2(a, b):
        click.echo(f"{a}:{b}")

    r = CliRunner().invoke(cli2, ["--b", "2"])
    assert r.exit_code == 0
    assert r.output == "None:2\n"
    r = CliRunner().invoke(cli2, ["--b", "2", "--a", "1"])
    assert r.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--b'." in r.output

    @click.command()
    @click.option("--a")
    @click.option("--b", excludes="c")
    @click.option("--c")
    def cli3(a, b, c):
        click.echo("ok")

    # a and c together: neither lists the other
    r = CliRunner().invoke(cli3, ["--a", "1", "--c", "3"])
    assert r.exit_code == 0
    assert r.output == "ok\n"

    # environment variable for excluded option counts as provided
    @click.command()
    @click.option("--a", excludes="b")
    @click.option("--b", envvar="APP_B")
    def cli4(a, b):
        click.echo("ok")

    r = CliRunner().invoke(cli4, ["--a", "1"], env={"APP_B": "x"})
    assert r.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--b'." in r.output

    # Own name is ignored in both requires and excludes
    @click.command()
    @click.option("--solo", requires="solo", excludes=["solo"])
    def cli5(solo):
        click.echo(f"solo={solo}")

    r = CliRunner().invoke(cli5, ["--solo", "v"])
    assert r.exit_code == 0
    assert r.output == "solo=v\n"


def test_req5_display_names_options_and_arguments():
    @click.command()
    @click.option("-v", requires="password")
    @click.option("--password")
    def cli(v, password):
        click.echo("ok")

    r = CliRunner().invoke(cli, ["-v", "1"])
    assert r.exit_code == 2
    assert "Error: Option '-v' requires '--password'." in r.output

    # first '--' opt in declaration order, for both sides of the message
    @click.command()
    @click.option("-x", "--ex", "--extra", "ex", requires="target")
    @click.option("-t", "--tgt", "--target-long", "target")
    def cli2(ex, target):
        click.echo("ok")

    r = CliRunner().invoke(cli2, ["-x", "1"])
    assert r.exit_code == 2
    assert "Error: Option '--ex' requires '--tgt'." in r.output

    @click.command()
    @click.option("--long", "-l", "long_", excludes="short")
    @click.option("-s", "short")
    def cli3(long_, short):
        click.echo("ok")

    r = CliRunner().invoke(cli3, ["-l", "1", "-s", "2"])
    assert r.exit_code == 2
    assert "Error: Option '--long' cannot be used together with '-s'." in r.output

    # Arguments as targets
    @click.command()
    @click.option("--force", is_flag=True, requires="file")
    @click.argument("file", required=False)
    def cli4(force, file):
        click.echo(f"{force}:{file}")

    r = CliRunner().invoke(cli4, ["--force"])
    assert r.exit_code == 2
    assert "Error: Option '--force' requires 'FILE'." in r.output
    r = CliRunner().invoke(cli4, ["--force", "a.txt"])
    assert r.exit_code == 0
    assert r.output == "True:a.txt\n"

    @click.command()
    @click.option("--stdin", is_flag=True, excludes=["file"])
    @click.argument("file", required=False)
    def cli5(stdin, file):
        click.echo(f"{stdin}:{file}")

    r = CliRunner().invoke(cli5, ["--stdin", "a.txt"])
    assert r.exit_code == 2
    assert "Error: Option '--stdin' cannot be used together with 'FILE'." in r.output
    r = CliRunner().invoke(cli5, ["--stdin"])
    assert r.exit_code == 0
    assert r.output == "True:None\n"
    r = CliRunner().invoke(cli5, ["a.txt"])
    assert r.exit_code == 0
    assert r.output == "False:a.txt\n"


def test_req6_ordering_first_violation_and_timing():
    # declaration order and is_eager do not matter
    @click.command()
    @click.option("--password")
    @click.option("--user", is_eager=True, requires="password")
    def cli(user, password):
        click.echo(f"{user}:{password}")

    r = CliRunner().invoke(cli, ["--password", "p", "--user", "u"])
    assert r.exit_code == 0
    assert r.output == "u:p\n"
    r = CliRunner().invoke(cli, ["--user", "u"])
    assert r.exit_code == 2
    assert REQ_USER_PW in r.output

    # only first violation; requires checked in order, before excludes
    @click.command()
    @click.option("--a", requires=["b", "c"], excludes=["d"])
    @click.option("--b")
    @click.option("--c")
    @click.option("--d")
    def cli2(a, b, c, d):
        click.echo("called")

    r = CliRunner().invoke(cli2, ["--a", "1", "--d", "4"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires '--b'." in r.output
    assert "'--c'" not in r.output
    assert "cannot be used together" not in r.output
    assert "called" not in r.output

    r = CliRunner().invoke(cli2, ["--a", "1", "--b", "2", "--d", "4"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires '--c'." in r.output
    assert "cannot be used together" not in r.output

    r = CliRunner().invoke(cli2, ["--a", "1", "--b", "2", "--c", "3", "--d", "4"])
    assert r.exit_code == 2
    assert "Error: Option '--a' cannot be used together with '--d'." in r.output

    # options checked in get_params order (declaration order), not command-line order
    @click.command()
    @click.option("--first", requires="z")
    @click.option("--second", requires="z")
    @click.option("--z")
    def cli3(first, second, z):
        click.echo("called")

    r = CliRunner().invoke(cli3, ["--second", "2", "--first", "1"])
    assert r.exit_code == 2
    assert "Error: Option '--first' requires '--z'." in r.output
    assert "'--second'" not in r.output

    # runs after all parameter callbacks
    def bad_level(ctx, param, value):
        if value is not None:
            raise click.BadParameter("bad level value")
        return value

    @click.command()
    @click.option("--user", requires="password")
    @click.option("--password")
    @click.option("--level", callback=bad_level)
    def cli4(user, password, level):
        click.echo("called")

    r = CliRunner().invoke(cli4, ["--user", "u", "--level", "1"])
    assert r.exit_code == 2
    assert "bad level value" in r.output
    assert "requires" not in r.output

    # before unexpected extra arguments check
    @click.command()
    @click.option("--user", requires="password")
    @click.option("--password")
    def cli5(user, password):
        click.echo("called")

    r = CliRunner().invoke(cli5, ["--user", "u", "extra"])
    assert r.exit_code == 2
    assert REQ_USER_PW in r.output
    assert "unexpected extra argument" not in r.output

    # groups and subcommands, each against their own params
    @click.group()
    @click.option("--ga", requires="gb")
    @click.option("--gb")
    def grp(ga, gb):
        click.echo("group")

    @grp.command()
    @click.option("--x", excludes="y")
    @click.option("--y")
    def sub(x, y):
        click.echo("sub")

    r = CliRunner().invoke(grp, ["--ga", "1", "sub"])
    assert r.exit_code == 2
    assert "Error: Option '--ga' requires '--gb'." in r.output
    assert "group" not in r.output.replace("Error", "")

    r = CliRunner().invoke(grp, ["sub", "--x", "1", "--y", "2"])
    assert r.exit_code == 2
    assert "Error: Option '--x' cannot be used together with '--y'." in r.output
    assert "sub\n" not in r.output

    r = CliRunner().invoke(grp, ["--ga", "1", "--gb", "2", "sub", "--x", "1"])
    assert r.exit_code == 0
    assert r.output == "group\nsub\n"


def test_req6_req7_resilient_parsing_skips_validation():
    @click.command()
    @click.option("--user", requires="password")
    @click.option("--password")
    @click.option("--other", excludes="nonexistent_name")
    def cli(user, password, other):
        pass

    ctx = cli.make_context("cli", ["--user", "u"], resilient_parsing=True)
    assert ctx.params["user"] == "u"

    with pytest.raises(ValueError):
        cli.make_context("cli", ["--user", "u"])


def test_req7_unknown_names_raise_value_error():
    opt = click.Option(["--user"], requires="pasword")
    assert opt.requires == ("pasword",)
    assert opt.excludes == ()

    @click.command(params=[opt, click.Option(["--password"])])
    def cli(user, password):
        pass

    r = CliRunner().invoke(cli, [])
    assert type(r.exception) is ValueError
    assert str(r.exception) == "Option '--user' references unknown parameter 'pasword'."

    with pytest.raises(ValueError) as exc_info:
        cli.make_context("cli", [])
    assert not isinstance(exc_info.value, click.UsageError)

    # unknown excludes name, display name from REQ-5
    @click.command()
    @click.option("-j", "--json", "as_json", is_flag=True, excludes=["yml"])
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli2(as_json, as_yaml):
        pass

    with pytest.raises(
        ValueError,
        match=re.escape("Option '--json' references unknown parameter 'yml'."),
    ):
        cli2.make_context("cli2", [])

    # checked for all options before any rule: a requires violation on an
    # earlier option must not win over an unknown name on a later option
    @click.command()
    @click.option("--user", requires="password")
    @click.option("--password")
    @click.option("--other", excludes=["password", "missing_one"])
    def cli3(user, password, other):
        pass

    with pytest.raises(ValueError) as exc_info:
        cli3.make_context("cli3", ["--user", "u"])
    assert not isinstance(exc_info.value, click.UsageError)
    assert str(exc_info.value) == (
        "Option '--other' references unknown parameter 'missing_one'."
    )

    # argument names are known parameters
    @click.command()
    @click.option("--force", is_flag=True, requires="src")
    @click.argument("src")
    def cli4(force, src):
        click.echo(src)

    r = CliRunner().invoke(cli4, ["--force", "a"])
    assert r.exit_code == 0
    assert r.output == "a\n"
