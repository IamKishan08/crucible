import inspect
import itertools
import random

import click
import pytest
from click.testing import CliRunner


def _make(names, prefix_matching=True, hidden=(), name="cli", **kw):
    grp = click.Group(name, prefix_matching=prefix_matching, **kw)
    for n in names:

        def cb(n=n):
            click.echo(f"ran {n}")

        grp.add_command(click.Command(n, callback=cb, hidden=n in hidden))
    return grp


def _ctx(grp, **kw):
    return click.Context(grp, info_name=grp.name, **kw)


# ---------------------------------------------------------------- REQ-1


def test_req1_constructor_default_and_true():
    """REQ-1; technique: equivalence partitioning"""
    assert click.Group().prefix_matching is False
    assert click.Group(prefix_matching=True).prefix_matching is True
    assert click.Group(prefix_matching=False).prefix_matching is False


def test_req1_signature_position():
    """REQ-1; technique: equivalence partitioning"""
    params = list(inspect.signature(click.Group.__init__).parameters)
    i = params.index("prefix_matching")
    assert params[i - 1] == "result_callback"
    assert params[i + 1] == "kwargs"
    assert (
        inspect.signature(click.Group.__init__).parameters["prefix_matching"].default
        is False
    )


def test_req1_decorators_pass_through():
    """REQ-1; technique: equivalence partitioning"""

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.group(prefix_matching=True)
    def sub():
        pass

    cc = click.CommandCollection(prefix_matching=True)
    assert cli.prefix_matching is True
    assert sub.prefix_matching is True
    assert cc.prefix_matching is True
    assert not hasattr(click, "prefix_matching")


def test_req1_subgroup_does_not_inherit():
    """REQ-1; technique: equivalence partitioning"""

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.group()
    def sub():
        pass

    assert cli.prefix_matching is True
    assert sub.prefix_matching is False


# ---------------------------------------------------------------- REQ-2


def test_req2_default_exact_names_resolve():
    """REQ-2; technique: equivalence partitioning"""
    grp = _make(["start", "status", "stop"], prefix_matching=False)
    ctx = _ctx(grp)
    assert grp.resolve_command(ctx, ["status", "a"]) == (
        "status",
        grp.commands["status"],
        ["a"],
    )
    r = CliRunner().invoke(grp, ["stop"])
    assert r.exit_code == 0
    assert r.output == "ran stop\n"


def test_req2_default_resilient_no_match_returns_none():
    """REQ-2; technique: equivalence partitioning"""
    grp = _make(["start", "status"], prefix_matching=False)
    ctx = _ctx(grp, resilient_parsing=True)
    assert grp.resolve_command(ctx, ["sta", "x"]) == (None, None, ["x"])


def test_req2_default_prefix_is_no_such_command():
    """REQ-2; technique: negative / error cases"""
    grp = _make(["start", "status", "stop"], prefix_matching=False)
    r = CliRunner().invoke(grp, ["sta"])
    assert r.exit_code == 2
    assert "Error: No such command 'sta'." in r.output
    with pytest.raises(click.NoSuchCommand):
        grp.resolve_command(_ctx(grp), ["sta"])


def test_req2_default_unique_prefix_still_fails():
    """REQ-2; technique: negative / error cases"""
    grp = _make(["status"], prefix_matching=False)
    r = CliRunner().invoke(grp, ["stat"])
    assert r.exit_code == 2
    assert "Error: No such command 'stat'." in r.output
    assert "ran" not in r.output


# ---------------------------------------------------------------- REQ-3


@pytest.mark.parametrize(
    "names, normalize, token, expected",
    [
        (["st", "start"], None, "st", "st"),
        (["stop", "stopall"], None, "stop", "stop"),
        (["Start", "start"], str.lower, "Start", "Start"),
        (["start", "startall"], str.lower, "START", "start"),
        (["start", "stop"], None, "sta", "start"),
        (["start", "stop"], str.lower, "STA", "start"),
        (["start", "status"], None, "sta", "AMBIGUOUS"),
        (["start", "stop"], None, "xyz", "NOSUCH"),
        (["start", "stop"], None, "STA", "NOSUCH"),
    ],
)
def test_req3_resolution_decision_table(names, normalize, token, expected):
    """REQ-3; technique: decision table"""
    grp = _make(names)
    ctx = _ctx(grp, token_normalize_func=normalize)
    if expected == "AMBIGUOUS":
        with pytest.raises(click.UsageError) as ei:
            grp.resolve_command(ctx, [token, "rest"])
        assert not isinstance(ei.value, click.NoSuchCommand)
    elif expected == "NOSUCH":
        with pytest.raises(click.NoSuchCommand):
            grp.resolve_command(ctx, [token, "rest"])
    else:
        name, cmd, rest = grp.resolve_command(ctx, [token, "rest"])
        assert cmd is grp.commands[expected]
        assert rest == ["rest"]


def test_req3_exact_beats_prefix_cli():
    """REQ-3; technique: decision table"""
    grp = _make(["st", "start"])
    r = CliRunner().invoke(grp, ["st"])
    assert r.exit_code == 0
    assert r.output == "ran st\n"
    grp2 = _make(["stop", "stopall"])
    r2 = CliRunner().invoke(grp2, ["stop"])
    assert r2.exit_code == 0
    assert r2.output == "ran stop\n"


def test_req3_unknown_command_error():
    """REQ-3; technique: negative / error cases"""
    grp = _make(["start", "status", "stop"])
    r = CliRunner().invoke(grp, ["xyz"])
    assert r.exit_code == 2
    assert "Error: No such command 'xyz'." in r.output
    with pytest.raises(click.NoSuchCommand):
        grp.resolve_command(_ctx(grp), ["xyz"])


def test_req3_unknown_output_matches_default_group():
    """REQ-3; technique: negative / error cases"""
    runner = CliRunner()
    for args in (["statsu"], ["xyz"], ["--bogus"]):
        on = runner.invoke(_make(["start", "status", "stop"]), args)
        off = runner.invoke(
            _make(["start", "status", "stop"], prefix_matching=False), args
        )
        assert on.exit_code == off.exit_code == 2
        assert on.output == off.output


# ---------------------------------------------------------------- REQ-4


def test_req4_hidden_excluded_from_candidates():
    """REQ-4; technique: equivalence partitioning"""
    grp = _make(["start", "status"], hidden=("status",))
    runner = CliRunner()
    r = runner.invoke(grp, ["sta"])
    assert r.exit_code == 0
    assert r.output == "ran start\n"
    r = runner.invoke(grp, ["status"])
    assert r.exit_code == 0
    assert r.output == "ran status\n"


def test_req4_only_hidden_match_is_no_such_command():
    """REQ-4; technique: equivalence partitioning"""
    grp = _make(["status", "zzz"], hidden=("status",))
    r = CliRunner().invoke(grp, ["sta"])
    assert r.exit_code == 2
    assert "Error: No such command 'sta'." in r.output
    grp2 = _make(["start", "status", "stop"], hidden=("status",))
    r2 = CliRunner().invoke(grp2, ["st"])
    assert r2.exit_code == 2
    assert "Error: Ambiguous command 'st'. Could be: start, stop." in r2.output


def test_req4_non_alnum_and_case_sensitive_not_matched():
    """REQ-4; technique: equivalence partitioning"""
    grp = _make(["_start", "start"])
    r = CliRunner().invoke(grp, ["_st"])
    assert r.exit_code == 2
    assert "Error: No such command '_st'." in r.output
    r = CliRunner().invoke(grp, ["STA"])
    assert r.exit_code == 2
    assert "Error: No such command 'STA'." in r.output


def test_req4_digit_first_token_and_collection_sources():
    """REQ-4; technique: equivalence partitioning"""
    grp = _make(["1st", "other"])
    r = CliRunner().invoke(grp, ["1"])
    assert r.exit_code == 0
    assert r.output == "ran 1st\n"

    src = _make(["start", "stop"], prefix_matching=False, name="src")
    cc = click.CommandCollection("cli", sources=[src], prefix_matching=True)
    r = CliRunner().invoke(cc, ["sta"])
    assert r.exit_code == 0
    assert r.output == "ran start\n"


@pytest.mark.parametrize(
    "token, expected",
    [
        ("s", "start"),
        ("star", "start"),
        ("start", "start"),
        ("startx", None),
    ],
)
def test_req4_token_length_boundaries(token, expected):
    """REQ-4; technique: boundary values"""
    grp = _make(["start"])
    ctx = _ctx(grp)
    if expected is None:
        with pytest.raises(click.NoSuchCommand):
            grp.resolve_command(ctx, [token])
    else:
        assert grp.resolve_command(ctx, [token]) == (
            expected,
            grp.commands[expected],
            [],
        )


def test_req4_empty_token_not_prefix_matched():
    """REQ-4; technique: boundary values"""
    grp = _make(["start"])
    with pytest.raises(click.NoSuchCommand):
        grp.resolve_command(_ctx(grp), ["", "x"])
    ctx = _ctx(grp, resilient_parsing=True)
    assert grp.resolve_command(ctx, ["", "x"]) == (None, None, ["x"])


# ---------------------------------------------------------------- REQ-5


def test_req5_resolve_command_returns_full_name():
    """REQ-5; technique: equivalence partitioning"""
    grp = _make(["start", "status", "stop"])
    ctx = _ctx(grp)
    assert grp.resolve_command(ctx, ["stat", "a", "b"]) == (
        "status",
        grp.commands["status"],
        ["a", "b"],
    )


def test_req5_invoked_subcommand_is_full_name():
    """REQ-5; technique: equivalence partitioning"""

    @click.group(prefix_matching=True)
    @click.pass_context
    def h(ctx):
        click.echo(f"sub={ctx.invoked_subcommand}")

    @h.command()
    def deploy():
        click.echo("deploying")

    r = CliRunner().invoke(h, ["dep"])
    assert r.exit_code == 0
    assert r.output == "sub=deploy\ndeploying\n"


def test_req5_info_name_and_args_passed():
    """REQ-5; technique: equivalence partitioning"""

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    @click.argument("name")
    @click.pass_context
    def status(ctx, name):
        click.echo(f"{ctx.info_name}:{name}")

    @cli.command()
    def start():
        pass

    runner = CliRunner()
    r = runner.invoke(cli, ["stat", "alice"])
    assert r.exit_code == 0
    assert r.output == "status:alice\n"
    r = runner.invoke(cli, ["stat", "--help"])
    assert r.exit_code == 0
    assert "Usage: cli status" in r.output


def test_req5_unique_prefix_property():
    """REQ-5; technique: property"""
    rng = random.Random(1234)
    checked = 0
    attempts = 0
    while checked < 200 and attempts < 5000:
        attempts += 1
        names = set()
        for _ in range(rng.randint(1, 6)):
            names.add("".join(rng.choice("abc") for _ in range(rng.randint(1, 5))))
        names = sorted(names)
        grp = _make(names)
        ctx = _ctx(grp)
        name = rng.choice(names)
        prefix = name[: rng.randint(1, len(name))]
        cands = [n for n in names if n.startswith(prefix)]
        if cands != [name]:
            continue
        rest = ["x", str(checked)]
        assert grp.resolve_command(ctx, [prefix] + rest) == (
            name,
            grp.commands[name],
            rest,
        )
        checked += 1
    assert checked > 50


# ---------------------------------------------------------------- REQ-6


def test_req6_ambiguous_cli_output():
    """REQ-6; technique: negative / error cases"""
    grp = _make(["start", "status", "stop"])
    r = CliRunner().invoke(grp, ["sta"])
    assert r.exit_code == 2
    assert r.output.splitlines() == [
        "Usage: cli [OPTIONS] COMMAND [ARGS]...",
        "Try 'cli --help' for help.",
        "",
        "Error: Ambiguous command 'sta'. Could be: start, status.",
    ]
    r = CliRunner().invoke(grp, ["s"])
    assert r.exit_code == 2
    assert r.output.splitlines()[-1] == (
        "Error: Ambiguous command 's'. Could be: start, status, stop."
    )


def test_req6_ambiguous_exception_type_message_ctx():
    """REQ-6; technique: negative / error cases"""
    grp = _make(["start", "status", "stop"])
    ctx = _ctx(grp)
    with pytest.raises(click.UsageError) as ei:
        grp.resolve_command(ctx, ["st"])
    assert type(ei.value) is click.UsageError
    assert ei.value.ctx is ctx
    assert ei.value.format_message() == (
        "Ambiguous command 'st'. Could be: start, status, stop."
    )


def test_req6_message_uses_normalized_lookup_token():
    """REQ-6; technique: negative / error cases"""
    grp = _make(["start", "stop"], context_settings={"token_normalize_func": str.lower})
    r = CliRunner().invoke(grp, ["ST"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'st'. Could be: start, stop." in r.output


def test_req6_candidates_sorted_regardless_of_order():
    """REQ-6; technique: order / permutation"""
    base = ["sb", "sA", "sC", "sa"]
    expected = "Ambiguous command 's'. Could be: " + ", ".join(sorted(base)) + "."
    for perm in itertools.permutations(base):
        grp = _make(list(perm))
        with pytest.raises(click.UsageError) as ei:
            grp.resolve_command(_ctx(grp), ["s"])
        assert ei.value.format_message() == expected


def test_req6_collection_source_order_irrelevant():
    """REQ-6; technique: order / permutation"""
    a = _make(["stop", "status"], prefix_matching=False, name="a")
    b = _make(["start"], prefix_matching=False, name="b")
    outputs = set()
    for sources in ([a, b], [b, a]):
        cc = click.CommandCollection("cli", sources=sources, prefix_matching=True)
        r = CliRunner().invoke(cc, ["st"])
        assert r.exit_code == 2
        assert "Error: Ambiguous command 'st'. Could be: start, status, stop." in (
            r.output
        )
        outputs.add(r.output)
    assert len(outputs) == 1


@pytest.mark.parametrize(
    "names, token, outcome",
    [
        (["start"], "sta", "start"),
        (["start", "status"], "sta", "Could be: start, status."),
        (["start", "status"], "star", "start"),
        (["sa", "sb", "sc", "sd", "se"], "s", "Could be: sa, sb, sc, sd, se."),
    ],
)
def test_req6_candidate_count_boundaries(names, token, outcome):
    """REQ-6; technique: boundary values"""
    grp = _make(names)
    r = CliRunner().invoke(grp, [token])
    if outcome.startswith("Could be"):
        assert r.exit_code == 2
        assert f"Error: Ambiguous command '{token}'. {outcome}" in r.output
    else:
        assert r.exit_code == 0
        assert r.output == f"ran {outcome}\n"


# ---------------------------------------------------------------- REQ-7


def test_req7_resilient_unique_prefix_resolves():
    """REQ-7; technique: equivalence partitioning"""
    grp = _make(["start", "status", "stop"])
    ctx = _ctx(grp, resilient_parsing=True)
    assert grp.resolve_command(ctx, ["stat", "x"]) == (
        "status",
        grp.commands["status"],
        ["x"],
    )
    assert grp.resolve_command(ctx, ["stop", "y"]) == (
        "stop",
        grp.commands["stop"],
        ["y"],
    )


def test_req7_resilient_ambiguous_no_error():
    """REQ-7; technique: negative / error cases"""
    grp = _make(["start", "status", "stop"])
    ctx = _ctx(grp, resilient_parsing=True)
    assert grp.resolve_command(ctx, ["st", "x", "y"]) == (None, None, ["x", "y"])


def test_req7_resilient_no_match_returns_none():
    """REQ-7; technique: negative / error cases"""
    grp = _make(["start", "status", "stop"])
    ctx = _ctx(grp, resilient_parsing=True)
    assert grp.resolve_command(ctx, ["xyz", "x"]) == (None, None, ["x"])


# ---------------------------------------------------------------- REQ-8


def test_req8_chain_sequence_of_prefixes():
    """REQ-8; technique: state / sequence"""
    grp = _make(["start", "stop"], chain=True)
    runner = CliRunner()
    r = runner.invoke(grp, ["sta", "sto"])
    assert r.exit_code == 0
    assert r.output == "ran start\nran stop\n"
    r = runner.invoke(grp, ["sto", "start", "sta"])
    assert r.exit_code == 0
    assert r.output == "ran stop\nran start\nran start\n"


def test_req8_chain_ambiguous_token_errors():
    """REQ-8; technique: state / sequence"""
    grp = _make(["start", "stop"], chain=True)
    runner = CliRunner()
    r = runner.invoke(grp, ["sta", "st"])
    assert r.exit_code == 2
    assert "Error: Ambiguous command 'st'. Could be: start, stop." in r.output
    # repeated invocation after an error still works
    r = runner.invoke(grp, ["sta"])
    assert r.exit_code == 0
    assert r.output == "ran start\n"


def test_req8_nested_each_group_uses_own_flag():
    """REQ-8; technique: equivalence partitioning"""
    outer = click.Group("cli", prefix_matching=True)
    inner = _make(["start", "stop"], prefix_matching=False, name="data")
    outer.add_command(inner)
    runner = CliRunner()
    r = runner.invoke(outer, ["da", "start"])
    assert r.exit_code == 0
    assert r.output == "ran start\n"
    r = runner.invoke(outer, ["da", "sta"])
    assert r.exit_code == 2
    assert "Error: No such command 'sta'." in r.output


def test_req8_nested_inner_enabled_outer_disabled():
    """REQ-8; technique: equivalence partitioning"""
    outer = click.Group("cli")
    inner = _make(["start", "stop"], prefix_matching=True, name="data")
    outer.add_command(inner)
    runner = CliRunner()
    r = runner.invoke(outer, ["data", "sta"])
    assert r.exit_code == 0
    assert r.output == "ran start\n"
    r = runner.invoke(outer, ["da", "sta"])
    assert r.exit_code == 2
    assert "Error: No such command 'da'." in r.output
