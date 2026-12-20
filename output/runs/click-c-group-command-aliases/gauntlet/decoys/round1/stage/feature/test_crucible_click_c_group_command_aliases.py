import itertools
import random
import types

import click
import pytest
from click.testing import CliRunner


_UNSET = object()


def _build(aliases=_UNSET, **group_kwargs):
    """Build the document's example group, optionally with command_aliases."""
    kwargs = dict(group_kwargs)
    if aliases is not _UNSET:
        kwargs["command_aliases"] = aliases
    grp = click.Group("cli", help="Manage items.", **kwargs)

    @grp.command("list")
    def list_():
        """List all items."""
        click.echo("listing")

    @grp.command()
    @click.argument("name")
    def remove(name):
        """Remove an item."""
        click.echo(f"removing {name}")

    return grp


def _ctx(grp, normalize=None):
    return click.Context(grp, info_name="cli", token_normalize_func=normalize)


def _line_starting(output, prefix):
    for line in output.splitlines():
        if line.startswith(prefix):
            return line
    return None


# ---------------------------------------------------------------- REQ-1


def test_req1_attribute_is_new_dict_copy():
    """REQ-1; technique: equivalence partitioning"""
    original = {"ls": "list", "rm": "remove"}
    grp = click.Group("cli", command_aliases=original)
    assert grp.command_aliases == {"ls": "list", "rm": "remove"}
    assert type(grp.command_aliases) is dict
    assert grp.command_aliases is not original

    proxy = types.MappingProxyType({"a": "b"})
    grp2 = click.Group("cli", command_aliases=proxy)
    assert type(grp2.command_aliases) is dict
    assert grp2.command_aliases == {"a": "b"}


def test_req1_none_and_omitted_give_empty_dict():
    """REQ-1; technique: equivalence partitioning"""
    assert click.Group("cli").command_aliases == {}
    assert type(click.Group("cli").command_aliases) is dict
    assert click.Group("cli", command_aliases=None).command_aliases == {}
    assert type(click.Group("cli", command_aliases=None).command_aliases) is dict


def test_req1_later_mutation_of_original_does_not_affect_group():
    """REQ-1; technique: equivalence partitioning"""
    original = {"ls": "list"}
    grp = click.Group("cli", command_aliases=original)
    original["rm"] = "remove"
    original["ls"] = "other"
    assert grp.command_aliases == {"ls": "list"}


def test_req1_decorators_and_collection_forward_parameter():
    """REQ-1; technique: equivalence partitioning"""

    @click.group(command_aliases={"ls": "list"})
    def cli():
        pass

    assert cli.command_aliases == {"ls": "list"}

    @cli.group(command_aliases={"x": "y"})
    def sub():
        pass

    assert sub.command_aliases == {"x": "y"}

    coll = click.CommandCollection(
        name="cc", sources=[_build()], command_aliases={"l": "list"}
    )
    assert coll.command_aliases == {"l": "list"}

    # keys and values are not type-checked at construction
    click.Group("cli", command_aliases={1: 2})


@pytest.mark.parametrize(
    "mapping",
    [
        {},
        {"ls": "list"},
        {"z": "list", "a": "remove", "m": "list", "b": "x", "y": "q"},
    ],
)
def test_req1_empty_one_many_keep_insertion_order(mapping):
    """REQ-1; technique: boundary values"""
    grp = click.Group("cli", command_aliases=mapping)
    assert grp.command_aliases == mapping
    assert list(grp.command_aliases.items()) == list(mapping.items())


# ---------------------------------------------------------------- REQ-2


def test_req2_alias_runs_target_with_remaining_tokens():
    """REQ-2; technique: equivalence partitioning"""
    cli = _build({"ls": "list", "rm": "remove"})
    r = CliRunner()
    res = r.invoke(cli, ["ls"])
    assert res.exit_code == 0
    assert res.output == "listing\n"
    res = r.invoke(cli, ["rm", "foo"])
    assert res.exit_code == 0
    assert res.output == "removing foo\n"
    # real name still works
    res = r.invoke(cli, ["remove", "bar"])
    assert res.output == "removing bar\n"


def test_req2_alias_to_hidden_command_resolves():
    """REQ-2; technique: equivalence partitioning"""
    cli = _build({"s": "secret"})

    @cli.command(hidden=True)
    def secret():
        click.echo("hidden ran")

    res = CliRunner().invoke(cli, ["s"])
    assert res.exit_code == 0
    assert res.output == "hidden ran\n"


def test_req2_chain_mode_each_token_may_be_alias():
    """REQ-2; technique: equivalence partitioning"""
    cli = _build({"ls": "list", "rm": "remove"}, chain=True)
    res = CliRunner().invoke(cli, ["ls", "rm", "foo", "list"])
    assert res.exit_code == 0
    assert res.output == "listing\nremoving foo\nlisting\n"


def test_req2_chain_mode_with_normalizer_runs_targets_in_order():
    """REQ-2; technique: equivalence partitioning"""
    seen = []
    grp = click.Group(
        "cli",
        chain=True,
        command_aliases={"ls": "list", "rm": "remove"},
        context_settings={"token_normalize_func": str.lower},
    )

    @grp.command("list")
    def list_():
        seen.append(click.get_current_context().info_name)
        click.echo("listing")

    @grp.command()
    @click.argument("name")
    def remove(name):
        seen.append(click.get_current_context().info_name)
        click.echo(f"removing {name}")

    res = CliRunner().invoke(grp, ["LS", "RM", "foo"])
    assert res.exit_code == 0
    assert res.output == "listing\nremoving foo\n"
    assert seen == ["list", "remove"]


@pytest.mark.parametrize(
    "normalize, token, expected",
    [
        # step 1: raw token is a command
        (False, "list", "list"),
        (True, "list", "list"),
        # step 2: raw token is an alias
        (False, "ls", "list"),
        (True, "ls", "list"),
        # step 3: normalized token is a command
        (True, "LIST", "list"),
        (True, "LiSt", "list"),
        # step 4: normalized token is an alias
        (True, "LS", "list"),
        (True, "Ls", "list"),
    ],
)
def test_req2_decision_table_resolution_steps(normalize, token, expected):
    """REQ-2; technique: decision table"""
    grp = _build({"ls": "list"})
    ctx = _ctx(grp, str.lower if normalize else None)
    name, cmd, rest = grp.resolve_command(ctx, [token, "x"])
    assert name == expected
    assert cmd is grp.get_command(ctx, expected)
    assert rest == ["x"]


@pytest.mark.parametrize(
    "normalize, token",
    [
        (False, "LIST"),  # no normalizer: step 3 not available
        (False, "LS"),  # no normalizer: step 4 not available
        (False, "nope"),
        (True, "NOPE"),
    ],
)
def test_req2_decision_table_unresolved_tokens_fail(normalize, token):
    """REQ-2; technique: decision table"""
    grp = _build({"ls": "list"})
    ctx = _ctx(grp, str.lower if normalize else None)
    with pytest.raises(click.UsageError):
        grp.resolve_command(ctx, [token])


def test_req2_decision_table_step_priorities():
    """REQ-2; technique: decision table"""
    grp = click.Group("cli", command_aliases={"X": "a"})
    grp.add_command(click.Command("a", callback=lambda: None))
    grp.add_command(click.Command("x", callback=lambda: None))
    ctx = _ctx(grp, str.lower)
    # raw token "X" is an alias: step 2 wins over step 3 (normalized "x")
    name, cmd, rest = grp.resolve_command(ctx, ["X"])
    assert name == "a"
    assert cmd is grp.get_command(ctx, "a")
    assert rest == []

    # raw token neither command nor alias, normalized is alias -> step 4
    grp2 = _build({"ls": "list"})
    ctx2 = _ctx(grp2, str.lower)
    name, cmd, rest = grp2.resolve_command(ctx2, ["LS", "a", "b"])
    assert name == "list"
    assert cmd is grp2.get_command(ctx2, "list")
    assert rest == ["a", "b"]


@pytest.mark.parametrize("count", [0, 1, 10])
def test_req2_many_aliases_same_target(count):
    """REQ-2; technique: boundary values"""
    aliases = {f"a{i}": "list" for i in range(count)}
    cli = _build(aliases)
    r = CliRunner()
    assert r.invoke(cli, ["list"]).output == "listing\n"
    for alias in aliases:
        res = r.invoke(cli, [alias])
        assert res.exit_code == 0
        assert res.output == "listing\n"


# ---------------------------------------------------------------- REQ-3


def test_req3_resolve_command_returns_real_name():
    """REQ-3; technique: equivalence partitioning"""
    grp = _build({"ls": "list"})
    ctx = _ctx(grp)
    name, cmd, rest = grp.resolve_command(ctx, ["ls", "x"])
    assert name == "list"
    assert cmd is grp.get_command(ctx, "list")
    assert rest == ["x"]

    ctx2 = _ctx(grp, str.lower)
    result = grp.resolve_command(ctx2, ["LS", "x"])
    assert result[0] == "list"
    assert result[0] not in ("LS", "ls")
    assert result[1] is grp.get_command(ctx2, "list")
    assert result[2] == ["x"]


def test_req3_invoked_subcommand_is_real_name():
    """REQ-3; technique: equivalence partitioning"""

    @click.group(
        command_aliases={"ls": "list"},
        context_settings={"token_normalize_func": str.lower},
    )
    @click.pass_context
    def cli(ctx):
        click.echo(f"sub={ctx.invoked_subcommand}")

    @cli.command("list")
    def list_():
        click.echo("listing")

    r = CliRunner()
    for token in ["ls", "LS", "list", "LIST"]:
        res = r.invoke(cli, [token])
        assert res.exit_code == 0
        assert res.output == "sub=list\nlisting\n"


def test_req3_subcommand_info_name_and_usage():
    """REQ-3; technique: equivalence partitioning"""
    cli = _build({"ls": "list"})
    res = CliRunner().invoke(cli, ["ls", "--help"])
    assert res.exit_code == 0
    assert res.output == (
        "Usage: cli list [OPTIONS]\n\n"
        "  List all items.\n\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )

    cli2 = _build(
        {"ls": "list"}, context_settings={"token_normalize_func": str.lower}
    )
    res = CliRunner().invoke(cli2, ["LS", "--help"])
    assert res.exit_code == 0
    assert "Usage: cli list [OPTIONS]" in res.output
    assert "cli LS" not in res.output
    assert "cli ls" not in res.output


def test_req3_info_name_seen_inside_command():
    """REQ-3; technique: equivalence partitioning"""

    @click.group(
        command_aliases={"ls": "list"},
        context_settings={"token_normalize_func": str.lower},
    )
    def cli():
        pass

    @cli.command("list")
    def list_():
        click.echo(click.get_current_context().info_name)

    r = CliRunner()
    assert r.invoke(cli, ["ls"]).output == "list\n"
    assert r.invoke(cli, ["LS"]).output == "list\n"


# ---------------------------------------------------------------- REQ-4


def test_req4_list_and_get_command_ignore_aliases():
    """REQ-4; technique: equivalence partitioning"""
    grp = _build({"ls": "list", "rm": "remove", "l": "list"})
    ctx = _ctx(grp)
    assert grp.list_commands(ctx) == ["list", "remove"]
    assert grp.get_command(ctx, "ls") is None
    assert grp.get_command(ctx, "rm") is None
    assert grp.get_command(ctx, "list") is not None


def test_req4_to_info_dict_unchanged():
    """REQ-4; technique: equivalence partitioning"""
    plain = _build()
    aliased = _build({"ls": "list", "rm": "remove"})
    assert aliased.to_info_dict(_ctx(aliased)) == plain.to_info_dict(_ctx(plain))


def test_req4_completion_does_not_offer_aliases():
    """REQ-4; technique: equivalence partitioning"""
    grp = _build({"ls": "list", "l": "list", "rmx": "remove"})
    ctx = _ctx(grp)
    values = [item.value for item in grp.shell_complete(ctx, "l")]
    assert values == ["list"]
    values = [item.value for item in grp.shell_complete(ctx, "r")]
    assert values == ["remove"]


def test_req4_unknown_token_no_such_command():
    """REQ-4; technique: negative / error cases"""
    cli = _build({"frobnicatx": "list"})
    res = CliRunner().invoke(cli, ["frobnicate"])
    assert res.exit_code == 2
    assert "Error: No such command 'frobnicate'." in res.output
    # suggestions never come from aliases
    assert "frobnicatx" not in res.output


def test_req4_unknown_token_with_normalizer_suggests_real_names_only():
    """REQ-4; technique: negative / error cases"""
    cli = _build(
        {"frobnicatx": "list", "lisstx": "list"},
        context_settings={"token_normalize_func": str.lower},
    )
    r = CliRunner()
    res = r.invoke(cli, ["FROBNICATE"])
    assert res.exit_code == 2
    assert "No such command" in res.output
    assert "frobnicatx" not in res.output

    res = r.invoke(cli, ["lisst"])
    assert res.exit_code == 2
    assert "Error: No such command 'lisst'." in res.output
    assert "list" in res.output
    assert "lisstx" not in res.output


# ---------------------------------------------------------------- REQ-5


def test_req5_help_matches_documented_example():
    """REQ-5; technique: equivalence partitioning"""
    cli = _build({"ls": "list", "rm": "remove", "l": "list"})
    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert res.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n\n"
        "  Manage items.\n\n"
        "Options:\n"
        "  --help  Show this message and exit.\n\n"
        "Commands:\n"
        "  list (ls, l)  List all items.\n"
        "  remove (rm)   Remove an item.\n"
    )


def test_req5_hidden_command_and_its_aliases_omitted():
    """REQ-5; technique: equivalence partitioning"""
    cli = _build({"sx": "secret", "ls": "list"})

    @cli.command(hidden=True)
    def secret():
        """Top secret."""

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "secret" not in res.output
    assert "sx" not in res.output
    assert "Top secret." not in res.output
    assert _line_starting(res.output, "  list (ls)") is not None


@pytest.mark.parametrize(
    "aliases, expected_first_col",
    [
        ({}, None),
        ({"ls": "list"}, "list (ls)"),
        ({"a": "list", "b": "list", "c": "list"}, "list (a, b, c)"),
    ],
)
def test_req5_zero_one_many_aliases(aliases, expected_first_col):
    """REQ-5; technique: boundary values"""
    cli = _build(aliases)
    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    list_line = _line_starting(res.output, "  list")
    assert list_line is not None
    assert "List all items." in list_line
    if expected_first_col is None:
        assert "(" not in list_line
    else:
        assert list_line.startswith("  " + expected_first_col + "  ")
    remove_line = _line_starting(res.output, "  remove")
    assert remove_line is not None
    assert "(" not in remove_line
    assert "Remove an item." in remove_line


def test_req5_alias_order_follows_insertion_order():
    """REQ-5; technique: order / permutation"""
    items = [("ls", "list"), ("rm", "remove"), ("l", "list")]
    for perm in itertools.permutations(items):
        cli = _build(dict(perm))
        res = CliRunner().invoke(cli, ["--help"])
        list_aliases = [a for a, t in perm if t == "list"]
        expected = "  list (" + ", ".join(list_aliases) + ")"
        assert _line_starting(res.output, expected) is not None
        assert _line_starting(res.output, "  remove (rm)") is not None


def test_req5_same_help_regardless_of_registration_or_interleaving():
    """REQ-5; technique: order / permutation"""
    outputs = set()
    # interleave aliases of other targets while keeping relative order for "list"
    variants = [
        {"ls": "list", "l": "list", "rm": "remove"},
        {"ls": "list", "rm": "remove", "l": "list"},
        {"rm": "remove", "ls": "list", "l": "list"},
    ]
    for aliases in variants:
        outputs.add(CliRunner().invoke(_build(aliases), ["--help"]).output)

    # registration order of commands does not matter either
    def list_cb():
        pass

    def remove_cb():
        pass

    for order in itertools.permutations(["list", "remove"]):
        grp = click.Group(
            "cli",
            help="Manage items.",
            command_aliases={"ls": "list", "l": "list", "rm": "remove"},
        )
        for n in order:
            if n == "list":
                grp.add_command(
                    click.Command("list", callback=list_cb, help="List all items.")
                )
            else:
                grp.add_command(
                    click.Command(
                        "remove",
                        callback=remove_cb,
                        params=[click.Argument(["name"])],
                        help="Remove an item.",
                    )
                )
        outputs.add(CliRunner().invoke(grp, ["--help"]).output)
    assert len(outputs) == 1


# ---------------------------------------------------------------- REQ-6


def test_req6_conflict_raises_exact_value_error():
    """REQ-6; technique: negative / error cases"""
    cli = _build({"ls": "list"})
    cli.add_command(click.Command("ls", callback=lambda: None))
    with pytest.raises(ValueError) as exc:
        cli.main(["list"], prog_name="cli", standalone_mode=False)
    assert str(exc.value) == (
        "Alias 'ls' conflicts with a registered command of the same name."
    )


def test_req6_conflict_via_runner_exit_code_and_no_error_prefix():
    """REQ-6; technique: negative / error cases"""
    cli = _build({"list": "remove"})
    res = CliRunner().invoke(cli, ["list"])
    assert res.exit_code == 1
    assert isinstance(res.exception, ValueError)
    assert str(res.exception) == (
        "Alias 'list' conflicts with a registered command of the same name."
    )
    assert "Error:" not in res.output


def test_req6_conflict_with_hidden_command_and_repr_formatting():
    """REQ-6; technique: negative / error cases"""
    cli = _build({"it's": "list"})
    cli.add_command(click.Command("it's", callback=lambda: None, hidden=True))
    res = CliRunner().invoke(cli, ["list"])
    assert res.exit_code == 1
    assert isinstance(res.exception, ValueError)
    assert str(res.exception) == (
        f"Alias {'it' + chr(39) + 's'!r} conflicts with a registered command"
        " of the same name."
    )


# ---------------------------------------------------------------- REQ-7


def test_req7_dangling_documented_example():
    """REQ-7; technique: negative / error cases"""

    @click.group(command_aliases={"ls": "lst"})
    def bad():
        pass

    @bad.command("list")
    def list2():
        pass

    res = CliRunner().invoke(bad, ["ls"])
    assert res.exit_code == 1
    assert type(res.exception) is ValueError
    assert str(res.exception) == (
        "Alias 'ls' points to 'lst', which is not a registered command."
    )
    assert "Error:" not in res.output


@pytest.mark.parametrize(
    "aliases, message",
    [
        (
            {"ls": "lst"},
            "Alias 'ls' points to 'lst', which is not a registered command.",
        ),
        (
            {"a": "list", "b": "a"},
            "Alias 'b' points to 'a', which is not a registered command.",
        ),
        (
            {"x": "x"},
            "Alias 'x' points to 'x', which is not a registered command.",
        ),
    ],
)
def test_req7_dangling_classes(aliases, message):
    """REQ-7; technique: equivalence partitioning"""
    cli = _build(aliases)
    with pytest.raises(ValueError) as exc:
        cli.main(["list"], prog_name="cli", standalone_mode=False)
    assert str(exc.value) == message


def test_req7_command_collection_dangling_and_valid():
    """REQ-7; technique: equivalence partitioning"""
    ok = click.CommandCollection(
        name="cc", sources=[_build()], command_aliases={"ls": "list"}
    )
    res = CliRunner().invoke(ok, ["ls"])
    assert res.exit_code == 0
    assert res.output == "listing\n"

    bad = click.CommandCollection(
        name="cc", sources=[_build()], command_aliases={"ls": "missing"}
    )
    res = CliRunner().invoke(bad, ["list"])
    assert res.exit_code == 1
    assert isinstance(res.exception, ValueError)
    assert str(res.exception) == (
        "Alias 'ls' points to 'missing', which is not a registered command."
    )


# ---------------------------------------------------------------- REQ-8


def test_req8_first_violation_in_insertion_order():
    """REQ-8; technique: order / permutation"""
    conflict = "Alias 'list' conflicts with a registered command of the same name."
    dangling = "Alias 'x' points to 'nope', which is not a registered command."
    cli1 = _build({"list": "remove", "x": "nope"})
    assert str(CliRunner().invoke(cli1, ["--help"]).exception) == conflict
    cli2 = _build({"x": "nope", "list": "remove"})
    assert str(CliRunner().invoke(cli2, ["--help"]).exception) == dangling


def test_req8_conflict_reported_before_dangling_same_alias():
    """REQ-8; technique: order / permutation"""
    cli = _build({"list": "nope"})
    res = CliRunner().invoke(cli, ["remove", "a"])
    assert res.exit_code == 1
    assert str(res.exception) == (
        "Alias 'list' conflicts with a registered command of the same name."
    )


def test_req8_validation_runs_on_every_call():
    """REQ-8; technique: state / sequence"""
    grp = click.Group("cli", command_aliases={"ls": "list"})  # no raise
    r = CliRunner()
    res = r.invoke(grp, ["ls"])
    assert res.exit_code == 1
    assert str(res.exception) == (
        "Alias 'ls' points to 'list', which is not a registered command."
    )

    grp.add_command(click.Command("list", callback=lambda: click.echo("listing")))
    res = r.invoke(grp, ["ls"])
    assert res.exit_code == 0
    assert res.output == "listing\n"

    grp.add_command(click.Command("ls", callback=lambda: None))
    res = r.invoke(grp, ["list"])
    assert res.exit_code == 1
    assert str(res.exception) == (
        "Alias 'ls' conflicts with a registered command of the same name."
    )


def test_req8_nested_group_validated_only_when_it_parses():
    """REQ-8; technique: state / sequence"""

    @click.group()
    def outer():
        pass

    @outer.command()
    def other():
        click.echo("other ran")

    @outer.group(command_aliases={"x": "missing"})
    def inner():
        pass

    @inner.command()
    def real():
        click.echo("real ran")

    r = CliRunner()
    res = r.invoke(outer, ["other"])
    assert res.exit_code == 0
    assert res.output == "other ran\n"

    res = r.invoke(outer, ["inner", "real"])
    assert res.exit_code == 1
    assert isinstance(res.exception, ValueError)
    assert str(res.exception) == (
        "Alias 'x' points to 'missing', which is not a registered command."
    )


def test_req8_validation_precedes_help_no_args_and_resolution():
    """REQ-8; technique: negative / error cases"""
    msg = "Alias 'ls' points to 'lst', which is not a registered command."
    cli = _build({"ls": "lst"})
    r = CliRunner()
    for args in ([], ["--help"], ["unknowncmd"], ["list"]):
        res = r.invoke(cli, args)
        assert res.exit_code == 1, args
        assert isinstance(res.exception, ValueError)
        assert str(res.exception) == msg
        assert "Commands:" not in res.output
        assert "Error:" not in res.output
        assert "No such command" not in res.output


def test_req8_resilient_parsing_and_standalone_false_propagate():
    """REQ-8; technique: negative / error cases"""
    msg = "Alias 'ls' points to 'lst', which is not a registered command."
    cli = _build({"ls": "lst"})
    with pytest.raises(ValueError) as exc:
        cli.make_context("cli", ["list"], resilient_parsing=True)
    assert str(exc.value) == msg
    with pytest.raises(ValueError) as exc:
        cli.main(["list"], prog_name="cli", standalone_mode=False)
    assert str(exc.value) == msg


def test_req8_empty_one_many_and_last_bad():
    """REQ-8; technique: boundary values"""
    r = CliRunner()
    # empty never raises
    res = r.invoke(_build({}), ["--help"])
    assert res.exit_code == 0
    assert res.exception is None
    # one valid
    assert r.invoke(_build({"ls": "list"}), ["ls"]).exit_code == 0
    # many valid
    many = {f"a{i}": "list" for i in range(20)}
    assert r.invoke(_build(many), ["a19"]).exit_code == 0
    # many with only the last one bad
    many_bad = dict(many)
    many_bad["zz"] = "missing"
    res = r.invoke(_build(many_bad), ["a0"])
    assert res.exit_code == 1
    assert str(res.exception) == (
        "Alias 'zz' points to 'missing', which is not a registered command."
    )


# ---------------------------------------------------------------- REQ-9


def test_req9_omitted_none_empty_identical():
    """REQ-9; technique: equivalence partitioning"""
    variants = [_build(), _build(None), _build({})]
    r = CliRunner()
    for args in (["--help"], ["list"], ["remove", "x"], ["nope"], ["lst"], []):
        results = {(r.invoke(g, args).exit_code, r.invoke(g, args).output) for g in variants}
        assert len(results) == 1, args
    infos = [g.to_info_dict(_ctx(g)) for g in variants]
    assert infos[0] == infos[1] == infos[2]
    lists = [g.list_commands(_ctx(g)) for g in variants]
    assert lists[0] == lists[1] == lists[2] == ["list", "remove"]


def test_req9_property_random_groups_behave_identically():
    """REQ-9; technique: property"""
    rng = random.Random(1234)
    letters = "abcdeXYZ"
    r = CliRunner()
    for _ in range(60):
        names = sorted(
            {
                "".join(rng.choice(letters) for _ in range(rng.randint(1, 4)))
                for _ in range(rng.randint(1, 4))
            }
        )
        normalize = rng.choice([None, str.lower])
        chain = rng.choice([False, True])
        tokens = [
            rng.choice(names + ["".join(rng.choice(letters) for _ in range(3))])
            for _ in range(rng.randint(0, 3))
        ]
        if rng.random() < 0.2:
            tokens.append("--help")

        def make(mode):
            kwargs = {"chain": chain}
            if normalize is not None:
                kwargs["context_settings"] = {"token_normalize_func": normalize}
            if mode == "none":
                kwargs["command_aliases"] = None
            elif mode == "empty":
                kwargs["command_aliases"] = {}
            grp = click.Group("cli", **kwargs)
            for n in names:
                grp.add_command(
                    click.Command(n, callback=lambda n=n: click.echo(n), help=f"Do {n}.")
                )
            return grp

        outcomes = set()
        for mode in ("omitted", "none", "empty"):
            res = r.invoke(make(mode), tokens)
            outcomes.add((res.exit_code, res.output))
        assert len(outcomes) == 1, (names, tokens)
