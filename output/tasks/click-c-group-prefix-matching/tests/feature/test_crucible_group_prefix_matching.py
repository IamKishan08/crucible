import click
import pytest
from click.testing import CliRunner


def _make_git_like(**group_kwargs):
    @click.group(prefix_matching=True, **group_kwargs)
    def cli():
        pass

    @cli.command()
    def status():
        click.echo("status!")

    @cli.command()
    def stash():
        click.echo("stash!")

    @cli.command()
    def log():
        click.echo("log!")

    @cli.command()
    def logs():
        click.echo("logs!")

    return cli


def test_req1_constructor_attribute_decorators_and_collection():
    g = click.Group("g", prefix_matching=True)
    assert g.prefix_matching is True
    assert click.Group("h").prefix_matching is False

    @click.group(prefix_matching=True)
    def cli():
        pass

    assert isinstance(cli, click.Group)
    assert cli.prefix_matching is True

    @cli.group(prefix_matching=True)
    def remote():
        pass

    @cli.group()
    def plain():
        pass

    assert remote.prefix_matching is True
    assert plain.prefix_matching is False

    @remote.command()
    def add():
        click.echo("added")

    runner = CliRunner()
    r = runner.invoke(cli, ["rem", "ad"])
    assert r.exit_code == 0, r.output
    assert r.output == "added\n"

    # CommandCollection: considers own commands plus all sources
    src1 = click.Group("src1")
    src2 = click.Group("src2")

    @src1.command()
    def status():
        click.echo("status!")

    @src2.command()
    def configure():
        click.echo("configure!")

    @src2.command()
    def config_show():
        click.echo("show!")

    coll = click.CommandCollection("coll", sources=[src1, src2], prefix_matching=True)
    assert coll.prefix_matching is True

    @coll.command()
    def remote_cmd():
        click.echo("remote!")

    r = runner.invoke(coll, ["sta"])
    assert r.exit_code == 0, r.output
    assert r.output == "status!\n"
    r = runner.invoke(coll, ["configu"])
    assert r.exit_code == 0, r.output
    assert r.output == "configure!\n"
    r = runner.invoke(coll, ["remote"])
    assert r.exit_code == 0, r.output
    assert r.output == "remote!\n"
    r = runner.invoke(coll, ["con"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'con'. Could be: config-show, configure." in r.output


def test_req1_flag_off_unchanged_and_help_identical():
    def build(**kw):
        g = click.Group("cli", help="Top level.", **kw)

        @g.command()
        def status():
            """Show status."""
            click.echo("status!")

        @g.command(hidden=True)
        def secret():
            pass

        return g

    plain = build()
    flagged = build(prefix_matching=True)
    runner = CliRunner()

    assert runner.invoke(plain, ["--help"]).output == runner.invoke(
        flagged, ["--help"]
    ).output

    r = runner.invoke(plain, ["sta"])
    assert r.exit_code == 2
    assert "Error: No such command 'sta'." in r.output

    with click.Context(plain, info_name="cli", resilient_parsing=True) as ctx:
        assert plain.resolve_command(ctx, ["sta", "x"]) == (None, None, ["x"])

    with click.Context(plain, info_name="cli") as ctx:
        assert "prefix_matching" not in plain.to_info_dict(ctx)


def test_req2_exact_precedence_normalization_and_skips():
    cli = _make_git_like()
    runner = CliRunner()
    r = runner.invoke(cli, ["stat"])
    assert r.exit_code == 0, r.output
    assert r.output == "status!\n"
    # exact match wins over prefix of 'logs'
    r = runner.invoke(cli, ["log"])
    assert r.exit_code == 0, r.output
    assert r.output == "log!\n"

    # step (b): normalized exact match wins too
    cli2 = _make_git_like(context_settings={"token_normalize_func": str.lower})
    r = runner.invoke(cli2, ["LOG"])
    assert r.exit_code == 0, r.output
    assert r.output == "log!\n"
    r = runner.invoke(cli2, ["STAT"])
    assert r.exit_code == 0, r.output
    assert r.output == "status!\n"

    # empty token skips prefix matching (would otherwise match the only command)
    single = click.Group("cli", prefix_matching=True)

    @single.command()
    def status():
        click.echo("status!")

    r = runner.invoke(single, [""])
    assert r.exit_code == 2
    assert "Error: No such command ''." in r.output
    assert "status!" not in r.output

    # token starting with '-' skips prefix matching
    dash = click.Group("cli", prefix_matching=True)
    dash.add_command(click.Command("-xyz", callback=lambda: None), "-xyz")
    with click.Context(dash, info_name="cli", resilient_parsing=True) as ctx:
        assert dash.resolve_command(ctx, ["-x"]) == (None, None, [])
    with click.Context(dash, info_name="cli") as ctx:
        with pytest.raises(click.UsageError):
            dash.resolve_command(ctx, ["-x"])


def test_req3_candidate_collection_rules():
    runner = CliRunner()

    # hidden never prefix-matched but exact still works; deprecated is a candidate
    cli = click.Group("cli", prefix_matching=True)

    @cli.command(hidden=True)
    def secret():
        click.echo("secret!")

    @cli.command()
    def status():
        click.echo("status!")

    @cli.command(hidden=True)
    def stash():
        click.echo("stash!")

    @cli.command(deprecated=True)
    def deploy():
        click.echo("deploy!")

    r = runner.invoke(cli, ["st"])
    assert r.exit_code == 0, r.output
    assert r.output == "status!\n"
    r = runner.invoke(cli, ["sec"])
    assert r.exit_code == 2
    assert "Error: No such command 'sec'." in r.output
    r = runner.invoke(cli, ["secret"])
    assert r.exit_code == 0, r.output
    assert r.output == "secret!\n"
    r = runner.invoke(cli, ["dep"])
    assert r.exit_code == 0, r.output
    assert "deploy!" in r.output

    # two names for the same Command object are two candidates
    alias = click.Group("cli", prefix_matching=True)
    cmd = click.Command("status", callback=lambda: click.echo("status!"))
    alias.add_command(cmd, "status")
    alias.add_command(cmd, "stat2")
    r = runner.invoke(alias, ["sta"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'sta'. Could be: stat2, status." in r.output

    # duplicate names from list_commands considered once
    class DupGroup(click.Group):
        def list_commands(self, ctx):
            return ["status", "status", "push"]

    dup = DupGroup("cli", prefix_matching=True)

    @dup.command()
    def status():  # noqa: F811
        click.echo("status!")

    @dup.command()
    def push():
        click.echo("push!")

    r = runner.invoke(dup, ["st"])
    assert r.exit_code == 0, r.output
    assert r.output == "status!\n"

    # exact-after-normalization reduces candidates
    norm = click.Group(
        "cli",
        prefix_matching=True,
        context_settings={"token_normalize_func": str.lower},
    )
    norm.add_command(click.Command("Log", callback=lambda: click.echo("Log!")), "Log")
    norm.add_command(
        click.Command("Logs", callback=lambda: click.echo("Logs!")), "Logs"
    )
    r = runner.invoke(norm, ["log"])
    assert r.exit_code == 0, r.output
    assert r.output == "Log!\n"
    with click.Context(norm, info_name="cli", token_normalize_func=str.lower) as ctx:
        name, c, rest = norm.resolve_command(ctx, ["log", "a"])
        assert name == "Log"
        assert c is norm.commands["Log"]
        assert rest == ["a"]
    r = runner.invoke(norm, ["lo"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'lo'. Could be: Log, Logs." in r.output


def test_req4_canonical_name_everywhere():
    @click.group(prefix_matching=True)
    @click.pass_context
    def cli(ctx):
        pass

    @cli.command()
    @click.option("--count", default=1)
    @click.pass_context
    def status(ctx, count):
        click.echo(
            f"{ctx.info_name}|{ctx.command_path}|{ctx.parent.invoked_subcommand}|{count}"
        )

    @cli.command(deprecated=True)
    def deploy():
        click.echo("deploy!")

    runner = CliRunner()
    r = runner.invoke(cli, ["sta"])
    assert r.exit_code == 0, r.output
    assert r.output == "status|cli status|status|1\n"

    r = runner.invoke(cli, ["sta", "--help"])
    assert r.exit_code == 0
    assert r.output.splitlines()[0] == "Usage: cli status [OPTIONS]"

    r = runner.invoke(cli, ["sta", "--bogus"])
    assert r.exit_code == 2
    assert "Usage: cli status [OPTIONS]" in r.output

    with click.Context(cli, info_name="cli") as ctx:
        assert cli.resolve_command(ctx, ["st", "--count", "3"]) == (
            "status",
            cli.commands["status"],
            ["--count", "3"],
        )

    full = runner.invoke(cli, ["deploy"])
    pref = runner.invoke(cli, ["depl"])
    assert full.exit_code == pref.exit_code == 0
    assert pref.output == full.output
    assert "deploy!" in pref.output


def test_req5_parameter_sources_default_map_and_envvar():
    from click.core import ParameterSource

    seen = {}

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    @click.option("--count", default=1, type=int)
    @click.pass_context
    def status(ctx, count):
        seen["count"] = count
        seen["source"] = ctx.get_parameter_source("count")
        seen["prefix"] = ctx.auto_envvar_prefix

    @cli.command()
    def push():
        pass

    runner = CliRunner()
    r = runner.invoke(cli, ["sta"], default_map={"status": {"count": 5}})
    assert r.exit_code == 0, r.output
    assert seen["count"] == 5
    assert seen["source"] == ParameterSource.DEFAULT_MAP

    seen.clear()
    r = runner.invoke(
        cli, ["sta"], auto_envvar_prefix="APP", env={"APP_STATUS_COUNT": "7"}
    )
    assert r.exit_code == 0, r.output
    assert seen["prefix"] == "APP_STATUS"
    assert seen["count"] == 7
    assert seen["source"] == ParameterSource.ENVIRONMENT

    seen.clear()
    r = runner.invoke(
        cli,
        ["sta", "--count", "9"],
        auto_envvar_prefix="APP",
        env={"APP_STATUS_COUNT": "7"},
        default_map={"status": {"count": 5}},
    )
    assert r.exit_code == 0, r.output
    assert seen["count"] == 9
    assert seen["source"] == ParameterSource.COMMANDLINE


def test_req6_ambiguity_error():
    cli = _make_git_like()
    runner = CliRunner()
    r = runner.invoke(cli, ["st"])
    assert r.exit_code == 2
    assert r.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Ambiguous command 'st'. Could be: stash, status.\n"
    )
    assert "status!" not in r.output and "stash!" not in r.output

    with pytest.raises(click.UsageError) as exc_info:
        cli.main(["s"], prog_name="cli", standalone_mode=False)
    assert exc_info.value.format_message() == (
        "Ambiguous command 's'. Could be: stash, status."
    )
    assert exc_info.value.ctx.command is cli

    # original token in message, case-sensitive sorted names
    norm = click.Group(
        "cli",
        prefix_matching=True,
        context_settings={"token_normalize_func": str.lower},
    )
    norm.add_command(click.Command("sa", callback=lambda: None), "sa")
    norm.add_command(click.Command("sB", callback=lambda: None), "sB")
    with click.Context(norm, info_name="cli", token_normalize_func=str.lower) as ctx:
        with pytest.raises(click.UsageError) as exc_info:
            norm.resolve_command(ctx, ["S"])
        assert exc_info.value.ctx is ctx
    assert exc_info.value.format_message() == (
        "Ambiguous command 'S'. Could be: sB, sa."
    )


def test_req7_no_match_behaviour():
    cli = _make_git_like()
    runner = CliRunner()
    r = runner.invoke(cli, ["xyz"])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1] == "Error: No such command 'xyz'."
    r = runner.invoke(cli, [""])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1] == "Error: No such command ''."

    norm = _make_git_like(context_settings={"token_normalize_func": str.lower})
    with pytest.raises(click.UsageError) as exc_info:
        norm.main(["XYZ"], prog_name="cli", standalone_mode=False)
    assert exc_info.value.format_message().startswith("No such command ")


def test_req8_nested_non_inheritance_and_chain():
    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.group()
    def remote():
        pass

    @remote.command()
    def add():
        click.echo("added")

    runner = CliRunner()
    r = runner.invoke(cli, ["rem", "add"])
    assert r.exit_code == 0, r.output
    assert r.output == "added\n"
    r = runner.invoke(cli, ["rem", "ad"])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1].startswith("Error: No such command 'ad'.")
    assert "added" not in r.output

    calls = []

    @click.group(prefix_matching=True, chain=True)
    def chained():
        pass

    for name in ("push", "pull", "status", "stash"):
        chained.command(name)(lambda name=name: calls.append(name))

    r = runner.invoke(chained, ["stat", "pul", "pus"])
    assert r.exit_code == 0, r.output
    assert calls == ["status", "pull", "push"]

    calls.clear()
    r = runner.invoke(chained, ["push", "st"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'st'. Could be: stash, status." in r.output
    assert calls == []

    calls.clear()
    r = runner.invoke(chained, ["pu", "status"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'pu'. Could be: pull, push." in r.output
    assert calls == []


def test_req9_resilient_parsing_and_shell_completion(capsys):
    from click.shell_completion import ShellComplete

    def build(**kw):
        g = click.Group("cli", **kw)

        @g.command()
        @click.option("--count", default=1)
        def status(count):
            pass

        @g.command()
        def stash():
            pass

        @g.command()
        def push():
            pass

        return g

    cli = build(prefix_matching=True)

    with click.Context(cli, info_name="cli", resilient_parsing=True) as ctx:
        assert cli.resolve_command(ctx, ["st", "x"]) == (None, None, ["x"])
        assert cli.resolve_command(ctx, ["stat"]) == (
            "status",
            cli.commands["status"],
            [],
        )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""

    def values(group, args, incomplete):
        comp = ShellComplete(group, {}, "cli", "_CLI_COMPLETE")
        return [c.value for c in comp.get_completions(args, incomplete)]

    full = values(cli, ["status"], "--")
    assert "--count" in full
    assert values(cli, ["stat"], "--") == full
    assert values(cli, ["st"], "--") == values(cli, ["nope"], "--")
    assert "--count" not in values(cli, ["st"], "--")

    plain = build()
    assert values(cli, [], "st") == values(plain, [], "st")
    assert values(cli, [], "") == values(plain, [], "")


def test_req10_to_info_dict():
    cli = click.Group("cli", prefix_matching=True)
    plain_twin = click.Group("cli")
    sub_pm = click.Group("a", prefix_matching=True)
    sub_plain = click.Group("b")
    leaf = click.Command("leaf", callback=lambda: None)
    for g in (cli, plain_twin):
        g.add_command(sub_pm)
        g.add_command(sub_plain)
        g.add_command(leaf)

    with click.Context(cli, info_name="cli") as ctx:
        info = cli.to_info_dict(ctx)
    with click.Context(plain_twin, info_name="cli") as ctx:
        plain_info = plain_twin.to_info_dict(ctx)

    assert info["prefix_matching"] is True
    assert "prefix_matching" not in plain_info
    assert info["commands"]["a"]["prefix_matching"] is True
    assert "prefix_matching" not in info["commands"]["b"]
    assert "prefix_matching" not in info["commands"]["leaf"]

    stripped = dict(info)
    del stripped["prefix_matching"]
    assert stripped == plain_info

    coll = click.CommandCollection("coll", sources=[sub_plain], prefix_matching=True)
    plain_coll = click.CommandCollection("coll", sources=[sub_plain])
    with click.Context(coll, info_name="coll") as ctx:
        assert coll.to_info_dict(ctx)["prefix_matching"] is True
    with click.Context(plain_coll, info_name="coll") as ctx:
        assert "prefix_matching" not in plain_coll.to_info_dict(ctx)
