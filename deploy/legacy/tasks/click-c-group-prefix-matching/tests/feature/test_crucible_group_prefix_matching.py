import click
import pytest
from click.testing import CliRunner


def _make_cli(prefix_matching=True, names=("status", "push"), **group_kwargs):
    @click.group(prefix_matching=prefix_matching, **group_kwargs)
    def cli():
        pass

    for n in names:

        def make(name):
            @cli.command(name)
            def _cmd():
                click.echo(f"ran {name} as {click.get_current_context().command_path}")

        make(n)
    return cli


def test_req1_flag_accepted_and_default_unchanged():
    assert click.Group().prefix_matching is False
    assert click.Group(prefix_matching=True).prefix_matching is True

    @click.group(prefix_matching=True)
    def cli():
        pass

    assert cli.prefix_matching is True

    @cli.group(prefix_matching=True)
    def sub():
        pass

    assert sub.prefix_matching is True

    @cli.group()
    def sub2():
        pass

    assert sub2.prefix_matching is False

    coll = click.CommandCollection(name="c", sources=[cli], prefix_matching=True)
    assert coll.prefix_matching is True
    assert click.CommandCollection(name="c", sources=[cli]).prefix_matching is False

    @click.group()
    def plain():
        pass

    assert plain.prefix_matching is False

    @plain.command()
    def status():
        pass

    result = CliRunner().invoke(plain, ["st"])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == "Error: No such command 'st'."


def test_req2_exact_match_wins_including_normalized():
    cli = _make_cli(names=("stat", "status"))
    runner = CliRunner()
    r = runner.invoke(cli, ["stat"])
    assert r.exit_code == 0, r.output
    assert r.output == "ran stat as cli stat\n"
    r = runner.invoke(cli, ["statu"])
    assert r.exit_code == 0, r.output
    assert r.output == "ran status as cli status\n"

    cli2 = _make_cli(
        names=("stat", "status"),
        context_settings={"token_normalize_func": lambda s: s.lower()},
    )
    r = runner.invoke(cli2, ["STAT"])
    assert r.exit_code == 0, r.output
    assert "ran stat" in r.output
    assert "Ambiguous" not in r.output


def test_req3_candidate_selection_rules():
    runner = CliRunner()

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    def status():
        click.echo("status")

    @cli.command(hidden=True)
    def stash():
        click.echo("stash")

    r = runner.invoke(cli, ["sta"])
    assert r.exit_code == 0, r.output
    assert r.output == "status\n"
    # hidden only invocable by exact name
    r = runner.invoke(cli, ["stash"])
    assert r.exit_code == 0, r.output
    assert r.output == "stash\n"
    r = runner.invoke(cli, ["stas"])
    assert r.exit_code == 2
    assert "No such command 'stas'." in r.output
    # empty token never prefix matches
    r = runner.invoke(cli, [""])
    assert r.exit_code == 2
    assert "No such command ''." in r.output

    # candidates for which get_command returns None are skipped
    class PhantomGroup(click.Group):
        def list_commands(self, ctx):
            return sorted(list(super().list_commands(ctx)) + ["stale"])

    @click.group(cls=PhantomGroup, prefix_matching=True)
    def pg():
        pass

    @pg.command()
    def status():  # noqa: F811
        click.echo("status")

    r = runner.invoke(pg, ["st"])
    assert r.exit_code == 0, r.output
    assert r.output == "status\n"

    # normalized token used, candidate names not normalized
    norm = {"token_normalize_func": lambda s: s.lower()}
    cli2 = _make_cli(names=("status", "push"), context_settings=norm)
    r = runner.invoke(cli2, ["ST"])
    assert r.exit_code == 0, r.output
    assert "ran status as cli status" in r.output

    cli3 = _make_cli(names=("Status", "push"), context_settings=norm)
    r = runner.invoke(cli3, ["ST"])
    assert r.exit_code == 2
    assert "No such command 'ST'." in r.output


def test_req4_unique_prefix_uses_full_name_and_passes_args():
    runner = CliRunner()

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    @click.option("--count", type=int, default=1)
    @click.argument("items", nargs=-1)
    def status(count, items):
        ctx = click.get_current_context()
        click.echo(f"{ctx.info_name}|{ctx.command_path}|{count}|{','.join(items)}")

    @cli.command()
    def push():
        click.echo("pushing")

    r = runner.invoke(cli, ["st", "--count", "3", "a", "b"])
    assert r.exit_code == 0, r.output
    assert r.output == "status|cli status|3|a,b\n"

    r = runner.invoke(cli, ["st", "--help"])
    assert r.exit_code == 0, r.output
    assert "Usage: cli status" in r.output

    ctx = click.Context(cli, info_name="cli")
    name, cmd, rest = cli.resolve_command(ctx, ["st", "x", "--y"])
    assert name == "status"
    assert cmd is cli.commands["status"]
    assert rest == ["x", "--y"]


def test_req5_ambiguous_prefix_errors():
    runner = CliRunner()

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    def status():
        pass

    @cli.command()
    def start():
        pass

    r = runner.invoke(cli, ["st"])
    assert r.exit_code == 2
    assert r.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Ambiguous command 'st'. Could be: start, status.\n"
    )

    @cli.command()
    def stack():
        pass

    r = runner.invoke(cli, ["sta"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'sta'. Could be: stack, start, status." in r.output

    ctx = click.Context(cli, info_name="cli")
    with pytest.raises(click.UsageError) as ei:
        cli.resolve_command(ctx, ["st"])
    assert ei.value.ctx is ctx
    assert str(ei.value.message) == "Ambiguous command 'st'. Could be: stack, start, status."

    rctx = click.Context(cli, info_name="cli", resilient_parsing=True)
    with pytest.raises(click.UsageError):
        cli.resolve_command(rctx, ["st"])

    # original, un-normalized token in message
    cli2 = _make_cli(
        names=("status", "start"),
        context_settings={"token_normalize_func": lambda s: s.lower()},
    )
    r = runner.invoke(cli2, ["ST"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'ST'. Could be: start, status." in r.output


def test_req6_no_match_path_unchanged():
    runner = CliRunner()
    cli = _make_cli(names=("status", "push"))
    r = runner.invoke(cli, ["xyz"])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1] == "Error: No such command 'xyz'."

    ctx = click.Context(cli, info_name="cli", resilient_parsing=True)
    name, cmd, rest = cli.resolve_command(ctx, ["xyz", "a"])
    assert cmd is None
    assert rest == ["a"]

    ctx = click.Context(cli, info_name="cli")
    with pytest.raises(click.UsageError) as ei:
        cli.resolve_command(ctx, ["xyz"])
    assert "No such command 'xyz'." in str(ei.value.message)


def test_req7_not_inherited_by_nested_groups():
    runner = CliRunner()

    @click.group(prefix_matching=True)
    def outer():
        pass

    @outer.group()
    def db():
        pass

    @db.command()
    def migrate():
        click.echo("migrated")

    r = runner.invoke(outer, ["d", "migrate"])
    assert r.exit_code == 0, r.output
    assert r.output == "migrated\n"
    r = runner.invoke(outer, ["db", "mig"])
    assert r.exit_code == 2
    assert "No such command 'mig'." in r.output

    @click.group()
    def cli():
        pass

    @click.group(prefix_matching=True)
    def database():
        pass

    @database.command()
    def migrate():  # noqa: F811
        click.echo("migrated")

    cli.add_command(database)
    r = runner.invoke(cli, ["database", "mig"])
    assert r.exit_code == 0, r.output
    assert r.output == "migrated\n"
    r = runner.invoke(cli, ["dat", "mig"])
    assert r.exit_code == 2
    assert "No such command 'dat'." in r.output


def test_req8_chain_collection_and_no_help_info_completion_changes():
    from click.shell_completion import ShellComplete

    runner = CliRunner()

    @click.group(chain=True, prefix_matching=True)
    def chained():
        pass

    @chained.command()
    def status():
        click.echo("status")

    @chained.command()
    def push():
        click.echo("push")

    r = runner.invoke(chained, ["st", "pu"])
    assert r.exit_code == 0, r.output
    assert r.output == "status\npush\n"

    @click.group()
    def src1():
        pass

    @src1.command()
    def status():  # noqa: F811
        click.echo("status")

    @click.group()
    def src2():
        pass

    @src2.command()
    def push():  # noqa: F811
        click.echo("push")

    @src2.command()
    def start():
        click.echo("start")

    coll = click.CommandCollection(name="cli", sources=[src1, src2], prefix_matching=True)
    r = runner.invoke(coll, ["pu"])
    assert r.exit_code == 0, r.output
    assert r.output == "push\n"
    r = runner.invoke(coll, ["stat"])
    assert r.exit_code == 0, r.output
    assert r.output == "status\n"
    r = runner.invoke(coll, ["st"])
    assert r.exit_code == 2
    assert "Ambiguous command 'st'. Could be: start, status." in r.output

    on = _make_cli(prefix_matching=True, names=("status", "start", "push"))
    off = _make_cli(prefix_matching=False, names=("status", "start", "push"))
    h_on = runner.invoke(on, ["--help"])
    h_off = runner.invoke(off, ["--help"])
    assert h_on.exit_code == 0 and h_off.exit_code == 0
    assert h_on.output == h_off.output

    with click.Context(on) as c1, click.Context(off) as c2:
        assert on.to_info_dict(c1) == off.to_info_dict(c2)

    def comps(cli, args, incomplete):
        sc = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
        return [c.value for c in sc.get_completions(args, incomplete)]

    assert comps(on, [], "st") == comps(off, [], "st")
    assert comps(on, [], "") == comps(off, [], "")
