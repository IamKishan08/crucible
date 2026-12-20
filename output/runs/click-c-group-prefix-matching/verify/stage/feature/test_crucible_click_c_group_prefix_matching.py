"""Acceptance tests for opt-in prefix matching of group subcommands."""

import inspect
import itertools
import random

import click
import pytest
from click.testing import CliRunner


# ---------------------------------------------------------------------------
# Helpers (use only existing public click API; new keywords are passed via
# **kwargs so that the new name is only ever touched inside test bodies).
# ---------------------------------------------------------------------------


def _cmd(name, hidden=False):
    def callback():
        click.echo(name)

    return click.Command(name, callback=callback, hidden=hidden)


def _group(names, name="cli", hidden=(), **kwargs):
    grp = click.Group(name, **kwargs)
    for n in names:
        grp.add_command(_cmd(n, hidden=n in hidden))
    return grp


# ---------------------------------------------------------------------------
# REQ-1: Public API
# ---------------------------------------------------------------------------


def test_req1_group_attribute_default_and_true():
    """REQ-1; technique: equivalence partitioning
    The attribute defaults to False and stores True when passed."""
    assert click.Group().prefix_matching is False
    assert click.Group(prefix_matching=True).prefix_matching is True
    assert click.Group("cli", prefix_matching=False).prefix_matching is False


def test_req1_signature_position_and_default():
    """REQ-1; technique: equivalence partitioning
    prefix_matching sits after result_callback and before **kwargs, default False."""
    params = inspect.signature(click.Group.__init__).parameters
    names = list(params)
    assert "prefix_matching" in names
    assert names.index("result_callback") < names.index("prefix_matching")
    assert names.index("prefix_matching") < names.index("kwargs")
    assert params["kwargs"].kind is inspect.Parameter.VAR_KEYWORD
    assert params["prefix_matching"].default is False
    assert "prefix_matching" not in dir(click)


def test_req1_decorators_and_collection_pass_through():
    """REQ-1; technique: equivalence partitioning
    click.group, Group.group and CommandCollection forward the flag."""

    @click.group(prefix_matching=True)
    def cli():
        pass

    assert isinstance(cli, click.Group)
    assert cli.prefix_matching is True

    @click.group()
    def root():
        pass

    @root.group(prefix_matching=True)
    def sub():
        pass

    assert sub.prefix_matching is True
    assert root.prefix_matching is False

    src = _group(["start", "stop"], name="src")
    coll = click.CommandCollection(name="cli", sources=[src], prefix_matching=True)
    assert coll.prefix_matching is True
    result = CliRunner().invoke(coll, ["sta"])
    assert result.exit_code == 0
    assert result.output == "start\n"


def test_req1_subgroups_do_not_inherit():
    """REQ-1; technique: equivalence partitioning
    A subgroup has prefix_matching=False unless passed explicitly."""

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.group()
    def admin():
        pass

    @admin.command()
    def users():
        click.echo("users")

    assert cli.prefix_matching is True
    assert admin.prefix_matching is False

    result = CliRunner().invoke(cli, ["adm", "users"])
    assert result.exit_code == 0
    assert result.output == "users\n"

    result = CliRunner().invoke(cli, ["adm", "us"])
    assert result.exit_code == 2
    assert "Error: No such command 'us'." in result.output


# ---------------------------------------------------------------------------
# REQ-2: Default behaviour unchanged
# ---------------------------------------------------------------------------


def test_req2_exact_name_resolves_with_flag_false():
    """REQ-2; technique: equivalence partitioning
    With explicit prefix_matching=False exact names still resolve normally."""
    g = _group(["status", "stop"], prefix_matching=False)
    assert g.prefix_matching is False
    ctx = click.Context(g, info_name="cli")
    assert g.resolve_command(ctx, ["status", "x", "y"]) == (
        "status",
        g.get_command(ctx, "status"),
        ["x", "y"],
    )
    result = CliRunner().invoke(g, ["stop"])
    assert result.exit_code == 0
    assert result.output == "stop\n"


def test_req2_resolve_command_unknown_prefix_raises_no_such_command():
    """REQ-2; technique: negative / error cases
    resolve_command with 'sta' raises NoSuchCommand when the flag is False."""
    g = _group(["status", "stop"], prefix_matching=False)
    assert g.prefix_matching is False
    ctx = click.Context(g, info_name="cli")
    with pytest.raises(click.NoSuchCommand) as ei:
        g.resolve_command(ctx, ["sta"])
    assert "No such command 'sta'." in ei.value.format_message()


def test_req2_unique_prefix_still_fails_without_flag():
    """REQ-2; technique: negative / error cases
    A unique prefix is not matched when prefix_matching=False."""
    g = _group(["status", "stop"], prefix_matching=False)
    assert g.prefix_matching is False
    result = CliRunner().invoke(g, ["sta"])
    assert result.exit_code == 2
    assert "Error: No such command 'sta'." in result.output


def test_req2_default_prefix_is_no_such_command():
    """REQ-2; technique: negative / error cases
    Commands start/status/stop: 'sta' fails by default; contrast with the flag on."""
    g = _group(["start", "status", "stop"], prefix_matching=False)
    assert g.prefix_matching is False
    result = CliRunner().invoke(g, ["sta"])
    assert result.exit_code == 2
    assert "Error: No such command 'sta'." in result.output

    on = _group(["start", "status", "stop"], prefix_matching=True)
    result = CliRunner().invoke(on, ["star"])
    assert result.exit_code == 0
    assert result.output == "start\n"


def test_req2_decorator_default_is_false():
    """REQ-2; technique: equivalence partitioning
    click.group() without the flag has prefix_matching False and no prefix matching."""

    @click.group()
    def plain():
        pass

    @plain.command()
    def status():
        click.echo("status")

    assert plain.prefix_matching is False
    result = CliRunner().invoke(plain, ["stat"])
    assert result.exit_code == 2
    assert "Error: No such command 'stat'." in result.output


# ---------------------------------------------------------------------------
# REQ-3: Resolution order
# ---------------------------------------------------------------------------

_REQ3_CASES = [
    # (names, use_normalizer, token, exit_code, expected)
    (["st", "start"], False, "st", 0, "st\n"),
    (["stop", "stopall"], False, "stop", 0, "stop\n"),
    (["Go", "go", "gone"], True, "Go", 0, "Go\n"),
    (["start", "starter"], True, "START", 0, "start\n"),
    (["start", "stop"], False, "sta", 0, "start\n"),
    (["start", "stop"], True, "STA", 0, "start\n"),
    (
        ["start", "stop"],
        False,
        "st",
        2,
        "Error: Ambiguous command 'st'. Could be: start, stop.",
    ),
    (
        ["start", "stop"],
        True,
        "ST",
        2,
        "Error: Ambiguous command 'st'. Could be: start, stop.",
    ),
    (["start", "stop"], False, "STA", 2, "Error: No such command 'STA'."),
    (["start", "stop"], True, "XYZ", 2, "Error: No such command 'XYZ'."),
]


@pytest.mark.parametrize(
    "names, use_normalizer, token, exit_code, expected",
    _REQ3_CASES,
    ids=[
        "exact_wins_over_prefix",
        "full_name_that_is_prefix_of_other",
        "exact_before_normalized",
        "normalized_exact_before_prefix",
        "prefix_unique_no_normalizer",
        "prefix_unique_on_normalized_token",
        "prefix_ambiguous_no_normalizer",
        "prefix_ambiguous_normalized_token",
        "miss_case_sensitive_without_normalizer",
        "miss_with_normalizer_reports_original",
    ],
)
def test_req3_resolution_order_table(names, use_normalizer, token, exit_code, expected):
    """REQ-3; technique: decision table
    Exact, normalized exact, prefix (on lookup token), then NoSuchCommand."""
    kwargs = {"prefix_matching": True}
    if use_normalizer:
        kwargs["context_settings"] = {"token_normalize_func": str.lower}
    g = _group(names, **kwargs)
    result = CliRunner().invoke(g, [token])
    assert result.exit_code == exit_code
    if exit_code == 0:
        assert result.output == expected
    else:
        assert expected in result.output
        if "No such command" in expected:
            assert "Ambiguous command" not in result.output
        else:
            assert "No such command" not in result.output


def test_req3_no_match_raises_no_such_command():
    """REQ-3; technique: negative / error cases
    With the flag on, a token matching nothing raises NoSuchCommand, exit code 2."""
    g = _group(["start", "status", "stop"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli")
    with pytest.raises(click.NoSuchCommand) as ei:
        g.resolve_command(ctx, ["xyz"])
    assert "No such command 'xyz'." in ei.value.format_message()

    result = CliRunner().invoke(g, ["xyz"])
    assert result.exit_code == 2
    assert "Error: No such command 'xyz'." in result.output


def test_req3_option_like_token_handled_as_option():
    """REQ-3; technique: negative / error cases
    An option-looking token is handled as an option, not prefix-matched."""
    g = _group(["bogus-cmd", "start"], prefix_matching=True)
    result = CliRunner().invoke(g, ["--bogus"])
    assert result.exit_code == 2
    assert "No such option" in result.output
    assert "Ambiguous command" not in result.output


# ---------------------------------------------------------------------------
# REQ-4: Candidate set
# ---------------------------------------------------------------------------


def test_req4_hidden_commands_excluded_from_candidates():
    """REQ-4; technique: equivalence partitioning
    Hidden commands are never chosen by prefix nor listed, but work by exact name."""
    g = _group(["start", "status", "stop"], hidden=("status",), prefix_matching=True)
    runner = CliRunner()

    result = runner.invoke(g, ["sta"])
    assert result.exit_code == 0
    assert result.output == "start\n"

    result = runner.invoke(g, ["s"])
    assert result.exit_code == 2
    assert "Error: Ambiguous command 's'. Could be: start, stop." in result.output

    result = runner.invoke(g, ["status"])
    assert result.exit_code == 0
    assert result.output == "status\n"

    only_hidden = _group(["secret"], hidden=("secret",), prefix_matching=True)
    result = runner.invoke(only_hidden, ["sec"])
    assert result.exit_code == 2
    assert "Error: No such command 'sec'." in result.output


def test_req4_case_sensitive_and_none_commands_excluded():
    """REQ-4; technique: equivalence partitioning
    startswith is case-sensitive; names whose get_command is None are excluded."""
    g = _group(["start"], prefix_matching=True)
    result = CliRunner().invoke(g, ["STA"])
    assert result.exit_code == 2
    assert "Error: No such command 'STA'." in result.output

    class StaleGroup(click.Group):
        def list_commands(self, ctx):
            return sorted(super().list_commands(ctx) + ["stale"])

    sg = StaleGroup("cli", prefix_matching=True)
    sg.add_command(_cmd("start"))
    ctx = click.Context(sg, info_name="cli")
    assert sg.resolve_command(ctx, ["st", "a"]) == (
        "start",
        sg.get_command(ctx, "start"),
        ["a"],
    )


def test_req4_command_collection_sources_are_candidates():
    """REQ-4; technique: equivalence partitioning
    CommandCollection candidates include commands from its sources."""
    s1 = _group(["start"], name="s1")
    s2 = _group(["stop"], name="s2")
    coll = click.CommandCollection(name="cli", sources=[s1, s2], prefix_matching=True)
    runner = CliRunner()
    result = runner.invoke(coll, ["sto"])
    assert result.exit_code == 0
    assert result.output == "stop\n"
    result = runner.invoke(coll, ["st"])
    assert result.exit_code == 2
    assert "Error: Ambiguous command 'st'. Could be: start, stop." in result.output


def test_req4_alnum_first_with_punctuation_later_is_matched():
    """REQ-4; technique: equivalence partitioning
    Tokens starting alphanumeric but containing punctuation are prefix-matched."""

    @click.group(prefix_matching=True)
    @click.pass_context
    def cli(ctx):
        click.echo(f"sub={ctx.invoked_subcommand}")

    @cli.command("db-migrate")
    def db_migrate():
        click.echo("migrating")

    @cli.command("deploy")
    def deploy():
        click.echo("deploying")

    runner = CliRunner()
    for token in ["db-", "db-m"]:
        result = runner.invoke(cli, [token])
        assert result.exit_code == 0, token
        assert result.output == "sub=db-migrate\nmigrating\n"

    g = _group(["d-x", "dz"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli")
    assert g.resolve_command(ctx, ["d-"]) == ("d-x", g.get_command(ctx, "d-x"), [])


def test_req4_ambiguous_with_non_alnum_second_char():
    """REQ-4; technique: equivalence partitioning
    'db-' with db-up and db-down is ambiguous, not unknown."""
    g = _group(["db-up", "db-down"], prefix_matching=True)
    result = CliRunner().invoke(g, ["db-"])
    assert result.exit_code == 2
    assert "Error: Ambiguous command 'db-'. Could be: db-down, db-up." in result.output
    assert "No such command" not in result.output


def test_req4_non_alnum_first_tokens_never_prefix_matched():
    """REQ-4; technique: equivalence partitioning
    Tokens starting with '-', '_' or empty go straight to the unknown-command path."""
    g = _group(["_foobar", "xray", "start"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli")

    with pytest.raises(click.NoSuchCommand) as ei:
        g.resolve_command(ctx, ["_foo"])
    assert "No such command '_foo'." in ei.value.format_message()

    with pytest.raises(click.NoSuchCommand) as ei:
        g.resolve_command(ctx, [""])
    assert "Ambiguous" not in ei.value.format_message()

    runner = CliRunner()
    result = runner.invoke(g, ["-x"])
    assert result.exit_code == 2
    assert "No such option" in result.output
    assert "Ambiguous" not in result.output

    result = runner.invoke(g, ["--help"])
    assert result.exit_code == 0
    assert "Usage: cli" in result.output


def test_req4_token_length_boundaries():
    """REQ-4; technique: boundary values
    One-char token, digit-first token, full-length token and one-past-full token."""
    g = _group(["status", "1st", "2nd"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli")
    assert g.resolve_command(ctx, ["s"]) == ("status", g.get_command(ctx, "status"), [])
    assert g.resolve_command(ctx, ["1"]) == ("1st", g.get_command(ctx, "1st"), [])
    assert g.resolve_command(ctx, ["status"]) == (
        "status",
        g.get_command(ctx, "status"),
        [],
    )
    with pytest.raises(click.NoSuchCommand) as ei:
        g.resolve_command(ctx, ["statusx"])
    assert "No such command 'statusx'." in ei.value.format_message()
    with pytest.raises(click.NoSuchCommand):
        g.resolve_command(ctx, [""])


# ---------------------------------------------------------------------------
# REQ-5: Unique prefix
# ---------------------------------------------------------------------------


def test_req5_invoked_subcommand_is_full_name():
    """REQ-5; technique: equivalence partitioning
    ctx.invoked_subcommand is the full name when a prefix was typed."""

    @click.group(prefix_matching=True)
    @click.pass_context
    def h(ctx):
        click.echo(f"sub={ctx.invoked_subcommand}")

    @h.command()
    def deploy():
        click.echo("deploying")

    result = CliRunner().invoke(h, ["dep"])
    assert result.exit_code == 0
    assert result.output == "sub=deploy\ndeploying\n"


def test_req5_info_name_and_usage_use_full_name():
    """REQ-5; technique: equivalence partitioning
    Sub-context info_name is the full name; usage shows the full name."""

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    @click.pass_context
    def status(ctx):
        click.echo(f"info={ctx.info_name}")

    @cli.command()
    def stop():
        click.echo("stop")

    runner = CliRunner()
    result = runner.invoke(cli, ["stat"])
    assert result.exit_code == 0
    assert result.output == "info=status\n"

    result = runner.invoke(cli, ["sta", "--help"])
    assert result.exit_code == 0
    assert "Usage: cli status" in result.output


def test_req5_remaining_args_passed_and_resolve_return():
    """REQ-5; technique: equivalence partitioning
    resolve_command returns (full_name, cmd, args[1:]); args reach the subcommand."""

    @click.group(prefix_matching=True)
    def cli():
        pass

    @cli.command()
    @click.argument("who")
    @click.option("--loud", is_flag=True)
    def greet(who, loud):
        click.echo(f"hi {who}{'!' if loud else ''}")

    @cli.command()
    def stop():
        pass

    ctx = click.Context(cli, info_name="cli")
    assert cli.resolve_command(ctx, ["gr", "bob", "--loud"]) == (
        "greet",
        cli.get_command(ctx, "greet"),
        ["bob", "--loud"],
    )
    result = CliRunner().invoke(cli, ["gre", "bob", "--loud"])
    assert result.exit_code == 0
    assert result.output == "hi bob!\n"


def test_req5_unique_prefix_property():
    """REQ-5; technique: property
    For random names, every unique prefix resolves to its full name."""
    rng = random.Random(1234)
    names = set()
    while len(names) < 15:
        length = rng.randint(3, 7)
        names.add("".join(rng.choice("abc") for _ in range(length)))
    names = sorted(names)
    g = _group(names, prefix_matching=True)
    ctx = click.Context(g, info_name="cli")

    checked_prefix = 0
    for _ in range(200):
        name = rng.choice(names)
        p = name[: rng.randint(1, len(name))]
        cands = [n for n in names if n.startswith(p)]
        if p in names:
            expected = p
        elif len(cands) == 1:
            expected = cands[0]
            checked_prefix += 1
        else:
            continue
        assert g.resolve_command(ctx, [p, "rest"]) == (
            expected,
            g.get_command(ctx, expected),
            ["rest"],
        )
    assert checked_prefix > 0


# ---------------------------------------------------------------------------
# REQ-6: Ambiguous prefix
# ---------------------------------------------------------------------------


def test_req6_plain_usage_error_with_context_and_message():
    """REQ-6; technique: negative / error cases
    Ambiguity raises a plain UsageError with the group's ctx and exact message."""
    g = _group(["start", "status", "stop"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli")
    with pytest.raises(click.UsageError) as ei:
        g.resolve_command(ctx, ["st"])
    assert type(ei.value) is click.UsageError
    assert not isinstance(ei.value, click.NoSuchCommand)
    assert ei.value.ctx is ctx
    assert ei.value.message == "Ambiguous command 'st'. Could be: start, status, stop."


def test_req6_standalone_output_and_exit_code():
    """REQ-6; technique: negative / error cases
    Standalone mode prints usage, hint and error, and exits with code 2."""

    @click.group(prefix_matching=True)
    def cli():
        pass

    for n in ["start", "status", "stop"]:
        cli.add_command(_cmd(n))

    result = CliRunner().invoke(cli, ["sta"])
    assert result.exit_code == 2
    lines = result.output.splitlines()
    assert "Usage: cli [OPTIONS] COMMAND [ARGS]..." in lines
    assert "Try 'cli --help' for help." in lines
    assert lines[-1] == "Error: Ambiguous command 'sta'. Could be: start, status."

    result = CliRunner().invoke(cli, ["s"])
    assert result.exit_code == 2
    assert (
        result.output.splitlines()[-1]
        == "Error: Ambiguous command 's'. Could be: start, status, stop."
    )


def test_req6_candidate_order_independent_of_registration():
    """REQ-6; technique: order / permutation
    Registration order never changes the sorted candidate list."""
    expected = "Error: Ambiguous command 'st'. Could be: start, status, stop."
    for perm in itertools.permutations(["stop", "start", "status"]):
        g = _group(list(perm), prefix_matching=True)
        result = CliRunner().invoke(g, ["st"])
        assert result.exit_code == 2
        assert result.output.splitlines()[-1] == expected


def test_req6_candidate_count_boundaries():
    """REQ-6; technique: boundary values
    One candidate resolves; two and many are ambiguous with sorted() order."""
    runner = CliRunner()

    one = _group(["alpha", "beta"], prefix_matching=True)
    result = runner.invoke(one, ["al"])
    assert result.exit_code == 0
    assert result.output == "alpha\n"

    two = _group(["alpha", "alpine", "beta"], prefix_matching=True)
    result = runner.invoke(two, ["al"])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == (
        "Error: Ambiguous command 'al'. Could be: alpha, alpine."
    )

    many = _group(["a2", "a10", "a1", "b1"], prefix_matching=True)
    result = runner.invoke(many, ["a"])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == (
        "Error: Ambiguous command 'a'. Could be: a1, a10, a2."
    )


# ---------------------------------------------------------------------------
# REQ-7: Resilient parsing
# ---------------------------------------------------------------------------


def test_req7_unique_prefix_resolves_in_resilient_mode():
    """REQ-7; technique: equivalence partitioning
    A unique prefix still resolves when resilient_parsing is True."""
    g = _group(["start", "status", "stop"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli", resilient_parsing=True)
    assert g.resolve_command(ctx, ["sto", "x"]) == (
        "stop",
        g.get_command(ctx, "stop"),
        ["x"],
    )


def test_req7_ambiguous_and_missing_return_none_without_error():
    """REQ-7; technique: negative / error cases
    Ambiguous or unknown tokens return (None, None, args[1:]) in resilient mode."""
    g = _group(["start", "status", "stop"], prefix_matching=True)
    ctx = click.Context(g, info_name="cli", resilient_parsing=True)
    assert g.resolve_command(ctx, ["st", "a", "b"]) == (None, None, ["a", "b"])
    assert g.resolve_command(ctx, ["xyz", "a"]) == (None, None, ["a"])


# ---------------------------------------------------------------------------
# REQ-8: Chain mode and nesting
# ---------------------------------------------------------------------------


def test_req8_chain_resolves_each_token_in_sequence():
    """REQ-8; technique: state / sequence
    Every token in a chain is prefix-resolved and invoked in order."""
    g = _group(["start", "stop"], chain=True, prefix_matching=True)
    runner = CliRunner()
    result = runner.invoke(g, ["sta", "sto"])
    assert result.exit_code == 0
    assert result.output == "start\nstop\n"

    result = runner.invoke(g, ["sto", "sta", "stop"])
    assert result.exit_code == 0
    assert result.output == "stop\nstart\nstop\n"


def test_req8_chain_ambiguous_later_token_errors():
    """REQ-8; technique: state / sequence
    An ambiguous token later in a chain produces the ambiguity usage error."""
    g = _group(["start", "stop"], chain=True, prefix_matching=True)
    result = CliRunner().invoke(g, ["sta", "s"])
    assert result.exit_code == 2
    assert "Error: Ambiguous command 's'. Could be: start, stop." in result.output


def test_req8_repeated_invocations_are_consistent():
    """REQ-8; technique: state / sequence
    Repeated invocations of the same group give consistent results."""
    g = _group(["start", "status", "stop"], prefix_matching=True)
    runner = CliRunner()
    for _ in range(3):
        assert runner.invoke(g, ["star"]).output == "start\n"
        r = runner.invoke(g, ["st"])
        assert r.exit_code == 2
        assert "Error: Ambiguous command 'st'. Could be: start, status, stop." in r.output
        assert runner.invoke(g, ["stat"]).output == "status\n"


def test_req8_nested_groups_use_own_setting():
    """REQ-8; technique: equivalence partitioning
    Each nested group applies its own prefix_matching setting."""
    runner = CliRunner()

    parent_on = click.Group("cli", prefix_matching=True)
    child_on = _group(["users", "roles"], name="admin", prefix_matching=True)
    parent_on.add_command(child_on)
    result = runner.invoke(parent_on, ["adm", "us"])
    assert result.exit_code == 0
    assert result.output == "users\n"

    parent_off = click.Group("cli", prefix_matching=False)
    child_on2 = _group(["users", "roles"], name="admin", prefix_matching=True)
    parent_off.add_command(child_on2)
    result = runner.invoke(parent_off, ["admin", "ro"])
    assert result.exit_code == 0
    assert result.output == "roles\n"
    result = runner.invoke(parent_off, ["adm", "ro"])
    assert result.exit_code == 2
    assert "Error: No such command 'adm'." in result.output
