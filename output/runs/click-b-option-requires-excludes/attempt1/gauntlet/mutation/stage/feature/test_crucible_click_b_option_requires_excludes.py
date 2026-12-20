import itertools
import random

import click
import pytest
from click.testing import CliRunner


# ---------------------------------------------------------------------------
# helpers (only build commands; called from inside test bodies)
# ---------------------------------------------------------------------------


def _demo_cli():
    @click.command()
    @click.option("--user", envvar="DEMO_USER", default="admin")
    @click.option("--password", requires=["user"])
    @click.option("--token", excludes="password")
    def cli(user, password, token):
        click.echo("ok")

    return cli


def _req_msg(a, b):
    return f"Error: Option '{a}' requires option '{b}'."


def _excl_msg(a, c):
    return f"Error: Option '{a}' cannot be used together with option '{c}'."


def _make_command(params):
    return click.Command("c", params=params)


# ---------------------------------------------------------------------------
# REQ-1
# ---------------------------------------------------------------------------


def test_req1_normalization_equivalence_classes():
    """REQ-1; technique: equivalence partitioning"""
    # None / omitted
    assert click.Option(["--a"]).requires == ()
    assert click.Option(["--a"]).excludes == ()
    assert click.Option(["--a"], requires=None).requires == ()
    assert click.Option(["--a"], excludes=None).excludes == ()
    # single string
    assert click.Option(["--a"], requires="x").requires == ("x",)
    assert click.Option(["--a"], excludes="x").excludes == ("x",)
    # list with duplicates
    assert click.Option(["--a"], requires=["b", "c", "b"]).requires == ("b", "c")
    assert click.Option(["--a"], excludes=["b", "c", "b"]).excludes == ("b", "c")
    # tuple input
    assert click.Option(["--a"], requires=("c", "b")).requires == ("c", "b")
    assert click.Option(["--a"], excludes=("c", "b")).excludes == ("c", "b")
    o = click.Option(["--a"], requires=["b"], excludes="c")
    assert type(o.requires) is tuple
    assert type(o.excludes) is tuple


def test_req1_decorator_pass_through():
    """REQ-1; technique: equivalence partitioning"""
    cli = _demo_cli()
    assert cli.params[0].requires == ()
    assert cli.params[0].excludes == ()
    assert cli.params[1].requires == ("user",)
    assert cli.params[1].excludes == ()
    assert cli.params[2].requires == ()
    assert cli.params[2].excludes == ("password",)


def test_req1_info_dict_unchanged():
    """REQ-1; technique: equivalence partitioning"""
    plain = click.Option(["--a"])
    constrained = click.Option(["--a"], requires=["b"], excludes="c")
    assert plain.to_info_dict() == constrained.to_info_dict()


def test_req1_boundary_sizes():
    """REQ-1; technique: boundary values"""
    # empty
    assert click.Option(["--a"], requires=[]).requires == ()
    assert click.Option(["--a"], excludes=[]).excludes == ()
    assert click.Option(["--a"], requires=()).requires == ()
    assert click.Option(["--a"], excludes=()).excludes == ()
    # one
    assert click.Option(["--a"], requires=["b"]).requires == ("b",)
    assert click.Option(["--a"], excludes=["b"]).excludes == ("b",)
    # many, order kept
    many = [f"n{i}" for i in range(20)]
    assert click.Option(["--a"], requires=many).requires == tuple(many)
    assert click.Option(["--a"], excludes=many).excludes == tuple(many)
    # all duplicates collapse to one
    assert click.Option(["--a"], requires=["b", "b", "b"]).requires == ("b",)
    assert click.Option(["--a"], excludes=["b", "b"]).excludes == ("b",)
    # first occurrence kept
    assert click.Option(["--a"], requires=["c", "b", "c", "a2", "b"]).requires == (
        "c",
        "b",
        "a2",
    )


# ---------------------------------------------------------------------------
# REQ-2
# ---------------------------------------------------------------------------


def test_req2_short_first_display_name():
    """REQ-2; technique: equivalence partitioning"""

    @click.command()
    @click.option("-v", "--verbose", is_flag=True, requires=["user"])
    @click.option("-u", "--user")
    def cli(verbose, user):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--verbose"])
    assert res.exit_code == 2
    assert _req_msg("-v", "-u") in res.output


def test_req2_long_and_dashed_name():
    """REQ-2; technique: equivalence partitioning"""

    @click.command()
    @click.option("--dry-run", is_flag=True, excludes="user")
    @click.option("--user")
    def cli(dry_run, user):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--user", "u", "--dry-run"])
    assert res.exit_code == 2
    assert _excl_msg("--dry-run", "--user") in res.output


def test_req2_bool_flag_with_secondary_uses_first_opt():
    """REQ-2; technique: equivalence partitioning"""

    @click.command()
    @click.option("--loud", is_flag=True, requires="shout")
    @click.option("--shout/--no-shout", default=False)
    def cli(loud, shout):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--loud"])
    assert res.exit_code == 2
    assert _req_msg("--loud", "--shout") in res.output


def test_req2_shared_name_first_declared_provides_display():
    """REQ-2; technique: equivalence partitioning"""
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["x"], excludes=["x"]),
                click.Option(["--x1", "x"]),
                click.Option(["--x2", "x"]),
            ],
        )
    assert str(exc.value) == "Option '--a' cannot both require and exclude option '--x1'."


# ---------------------------------------------------------------------------
# REQ-3
# ---------------------------------------------------------------------------


def test_req3_unknown_name():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command("c", params=[click.Option(["--a"], requires=["zzz"])])
    assert str(exc.value) == "Option '--a' refers to unknown option 'zzz'."

    with pytest.raises(ValueError) as exc:
        click.Command("c", params=[click.Option(["--a"], excludes="zzz")])
    assert str(exc.value) == "Option '--a' refers to unknown option 'zzz'."


def test_req3_argument_name_counts_as_unknown():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[click.Argument(["user"]), click.Option(["--a"], requires=["user"])],
        )
    assert str(exc.value) == "Option '--a' refers to unknown option 'user'."


def test_req3_self_reference():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command("c", params=[click.Option(["--a"], excludes=["a"])])
    assert str(exc.value) == "Option '--a' cannot require or exclude itself."

    with pytest.raises(ValueError) as exc:

        @click.command()
        @click.option("--dry-run", is_flag=True, requires="dry_run")
        def cli(dry_run):
            pass

    assert str(exc.value) == "Option '--dry-run' cannot require or exclude itself."


def test_req3_both_require_and_exclude():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"], excludes=["b"]),
                click.Option(["--b"]),
            ],
        )
    assert str(exc.value) == "Option '--a' cannot both require and exclude option '--b'."

    # first such name in requires order is reported
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["c", "b"], excludes=["b", "c"]),
                click.Option(["--b"]),
                click.Option(["--c"]),
            ],
        )
    assert str(exc.value) == "Option '--a' cannot both require and exclude option '--c'."


def test_req3_check_order_within_option():
    """REQ-3; technique: negative / error cases"""
    # requires names are checked before excludes names
    with pytest.raises(ValueError) as exc:
        click.Command("c", params=[click.Option(["--a"], requires=["zzz"], excludes=["a"])])
    assert str(exc.value) == "Option '--a' refers to unknown option 'zzz'."

    with pytest.raises(ValueError) as exc:
        click.Command("c", params=[click.Option(["--a"], requires=["a"], excludes=["zzz"])])
    assert str(exc.value) == "Option '--a' cannot require or exclude itself."

    # step 1 (unknown) runs over all names before step 2 (overlap)
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"], excludes=["b", "zzz"]),
                click.Option(["--b"]),
            ],
        )
    assert str(exc.value) == "Option '--a' refers to unknown option 'zzz'."


def test_req3_group_construction_validates():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Group("g", params=[click.Option(["--a"], requires=["zzz"])])
    assert str(exc.value) == "Option '--a' refers to unknown option 'zzz'."

    with pytest.raises(ValueError) as exc:

        @click.group()
        @click.option("--a", excludes="a")
        def grp(a):
            pass

    assert str(exc.value) == "Option '--a' cannot require or exclude itself."


def test_req3_standalone_option_not_validated():
    """REQ-3; technique: negative / error cases"""
    o = click.Option(["--a"], requires=["a", "zzz"], excludes=["a", "zzz"])
    assert o.requires == ("a", "zzz")


def test_req3_first_invalid_option_in_declaration_order():
    """REQ-3; technique: order / permutation"""
    makers = {
        "p": lambda: click.Option(["--p"], requires=["zzz"]),
        "q": lambda: click.Option(["--q"], excludes=["q"]),
        "r": lambda: click.Option(["--r"]),
    }
    expected = {
        "p": "Option '--p' refers to unknown option 'zzz'.",
        "q": "Option '--q' cannot require or exclude itself.",
    }
    for perm in itertools.permutations("pqr"):
        first_bad = next(k for k in perm if k in expected)
        with pytest.raises(ValueError) as exc:
            _make_command([makers[k]() for k in perm])
        assert str(exc.value) == expected[first_bad], perm


def test_req3_valid_declarations_accepted_in_every_order():
    """REQ-3; technique: order / permutation"""
    makers = {
        "a": lambda: click.Option(["--a"], requires=["b"]),
        "b": lambda: click.Option(["--b"], requires="c"),
        "c": lambda: click.Option(["--c"], excludes=["a"]),
    }
    for perm in itertools.permutations("abc"):
        cmd = _make_command([makers[k]() for k in perm])
        res = CliRunner().invoke(cmd, ["--a", "1"])
        assert res.exit_code == 2, perm
        assert _req_msg("--a", "--b") in res.output, perm


# ---------------------------------------------------------------------------
# REQ-4
# ---------------------------------------------------------------------------


def test_req4_two_cycle():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"]),
                click.Option(["--b"], requires=["a"]),
            ],
        )
    assert str(exc.value) == "Cycle detected in 'requires': '--a' -> '--b' -> '--a'."


def test_req4_tail_into_cycle():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"]),
                click.Option(["--b"], requires=["c"]),
                click.Option(["--c"], requires=["b"]),
            ],
        )
    assert str(exc.value) == "Cycle detected in 'requires': '--b' -> '--c' -> '--b'."


def test_req4_cycle_check_after_name_validation():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"]),
                click.Option(["--b"], requires=["a"]),
                click.Option(["--c"], requires=["zzz"]),
            ],
        )
    assert str(exc.value) == "Option '--c' refers to unknown option 'zzz'."


def test_req4_cycle_via_decorator_uses_display_names():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as exc:

        @click.command()
        @click.option("-x", "--xx", requires="yy")
        @click.option("-y", "--yy", requires="xx")
        def cli(xx, yy):
            pass

    assert str(exc.value) == "Cycle detected in 'requires': '-x' -> '-y' -> '-x'."


def test_req4_boundaries_chains_diamonds_and_long_cycles():
    """REQ-4; technique: boundary values"""
    # no edges
    click.Command("c", params=[click.Option(["--a"])])
    # single edge
    click.Command(
        "c", params=[click.Option(["--a"], requires="b"), click.Option(["--b"])]
    )
    # chain a -> b -> c
    click.Command(
        "c",
        params=[
            click.Option(["--a"], requires="b"),
            click.Option(["--b"], requires="c"),
            click.Option(["--c"]),
        ],
    )
    # diamond
    click.Command(
        "c",
        params=[
            click.Option(["--a"], requires=["b", "c"]),
            click.Option(["--b"], requires="d"),
            click.Option(["--c"], requires="d"),
            click.Option(["--d"]),
        ],
    )
    # mutual excludes is not a cycle
    click.Command(
        "c",
        params=[
            click.Option(["--a"], excludes="b"),
            click.Option(["--b"], excludes="a"),
        ],
    )
    # long chain of 10 is fine
    n = 10
    chain = [
        click.Option([f"--o{i}"], requires=[f"o{i + 1}"] if i < n - 1 else None)
        for i in range(n)
    ]
    click.Command("c", params=chain)
    # closing the long chain gives a cycle through all of them
    ring = [click.Option([f"--o{i}"], requires=[f"o{(i + 1) % n}"]) for i in range(n)]
    with pytest.raises(ValueError) as exc:
        click.Command("c", params=ring)
    path = " -> ".join(f"'--o{i}'" for i in range(n)) + " -> '--o0'"
    assert str(exc.value) == f"Cycle detected in 'requires': {path}."


# ---------------------------------------------------------------------------
# REQ-5
# ---------------------------------------------------------------------------


def test_req5_sources_equivalence_classes():
    """REQ-5; technique: equivalence partitioning"""
    r = CliRunner()
    cli = _demo_cli()
    # default only -> not supplied
    res = r.invoke(cli, ["--password", "x"])
    assert res.exit_code == 2
    assert res.output.splitlines()[-1] == _req_msg("--password", "--user")
    # command line
    res = r.invoke(cli, ["--password", "x", "--user", "bob"])
    assert res.exit_code == 0
    assert "ok" in res.output
    # command line with value equal to default
    res = r.invoke(cli, ["--password", "x", "--user", "admin"])
    assert res.exit_code == 0
    assert "ok" in res.output
    # explicit envvar
    res = r.invoke(cli, ["--password", "x"], env={"DEMO_USER": "bob"})
    assert res.exit_code == 0
    assert "ok" in res.output
    # default_map -> not supplied
    res = r.invoke(cli, ["--password", "x"], default_map={"user": "bob"})
    assert res.exit_code == 2
    assert _req_msg("--password", "--user") in res.output


def test_req5_auto_envvar_prefix_counts():
    """REQ-5; technique: equivalence partitioning"""

    @click.command()
    @click.option("--user", default="admin")
    @click.option("--password", requires=["user"])
    def cli(user, password):
        click.echo("ok")

    r = CliRunner()
    res = r.invoke(cli, ["--password", "x"], auto_envvar_prefix="APP", env={"APP_USER": "bob"})
    assert res.exit_code == 0
    assert "ok" in res.output
    res = r.invoke(cli, ["--password", "x"], auto_envvar_prefix="APP")
    assert res.exit_code == 2
    assert _req_msg("--password", "--user") in res.output


def test_req5_prompt_counts():
    """REQ-5; technique: equivalence partitioning"""

    @click.command()
    @click.option("--user", prompt=True)
    @click.option("--password", requires=["user"])
    def cli(user, password):
        click.echo(f"ok {user}")

    res = CliRunner().invoke(cli, ["--password", "x"], input="bob\n")
    assert res.exit_code == 0
    assert "ok bob" in res.output


def test_req5_negative_flag_counts():
    """REQ-5; technique: equivalence partitioning"""

    @click.command()
    @click.option("--loud", is_flag=True, requires="shout")
    @click.option("--shout/--no-shout", default=False)
    def cli(loud, shout):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--loud", "--no-shout"])
    assert res.exit_code == 0
    assert "ok" in res.output


@pytest.mark.parametrize(
    "user_source, password_given, expect_error",
    [
        ("none", False, False),
        ("none", True, True),
        ("default_map", False, False),
        ("default_map", True, True),
        ("commandline", False, False),
        ("commandline", True, False),
        ("env", False, False),
        ("env", True, False),
    ],
)
def test_req5_source_decision_table(user_source, password_given, expect_error):
    """REQ-5; technique: decision table"""

    @click.command()
    @click.option("--user", envvar="DEMO_USER", default="admin")
    @click.option("--password", requires=["user"])
    def cli(user, password):
        click.echo("ok")

    args = ["--password", "x"] if password_given else []
    kwargs = {}
    if user_source == "commandline":
        args += ["--user", "bob"]
    elif user_source == "env":
        kwargs["env"] = {"DEMO_USER": "bob"}
    elif user_source == "default_map":
        kwargs["default_map"] = {"user": "bob"}
    res = CliRunner().invoke(cli, args, **kwargs)
    if expect_error:
        assert res.exit_code == 2
        assert _req_msg("--password", "--user") in res.output
    else:
        assert res.exit_code == 0
        assert "ok" in res.output


# ---------------------------------------------------------------------------
# REQ-6
# ---------------------------------------------------------------------------


def test_req6_standalone_output_and_exit_code():
    """REQ-6; technique: negative / error cases"""
    res = CliRunner().invoke(_demo_cli(), ["--password", "x"])
    assert res.exit_code == 2
    assert "Usage: cli [OPTIONS]" in res.output
    assert "Try 'cli --help' for help." in res.output
    assert "\n\nError: Option '--password' requires option '--user'.\n" in res.output
    assert res.output.splitlines()[-1] == _req_msg("--password", "--user")


def test_req6_raises_usage_error():
    """REQ-6; technique: negative / error cases"""
    cli = _demo_cli()
    with pytest.raises(click.UsageError) as exc:
        cli.main(["--password", "x"], prog_name="cli", standalone_mode=False)
    assert str(exc.value) == "Option '--password' requires option '--user'."


@pytest.mark.parametrize(
    "a_given, b_given, c_given, expected",
    [
        (False, False, False, None),
        (False, True, False, None),
        (False, False, True, None),
        (False, True, True, None),
        (True, False, False, "--b"),
        (True, False, True, "--b"),
        (True, True, False, "--c"),
        (True, True, True, None),
    ],
)
def test_req6_requires_decision_table(a_given, b_given, c_given, expected):
    """REQ-6; technique: decision table"""

    @click.command()
    @click.option("--a", requires=["b", "c"])
    @click.option("--b")
    @click.option("--c")
    def cli(a, b, c):
        click.echo("ok")

    args = []
    if a_given:
        args += ["--a", "1"]
    if b_given:
        args += ["--b", "1"]
    if c_given:
        args += ["--c", "1"]
    res = CliRunner().invoke(cli, args)
    if expected is None:
        assert res.exit_code == 0
        assert "ok" in res.output
    else:
        assert res.exit_code == 2
        assert _req_msg("--a", expected) in res.output


# ---------------------------------------------------------------------------
# REQ-7
# ---------------------------------------------------------------------------


def test_req7_excludes_violation_output():
    """REQ-7; technique: negative / error cases"""
    res = CliRunner().invoke(_demo_cli(), ["--user", "u", "--token", "t", "--password", "p"])
    assert res.exit_code == 2
    assert "Usage: cli [OPTIONS]" in res.output
    assert "Try 'cli --help' for help." in res.output
    assert res.output.splitlines()[-1] == _excl_msg("--token", "--password")


def test_req7_raises_usage_error_declaring_option_first():
    """REQ-7; technique: negative / error cases"""

    @click.command()
    @click.option("--a")
    @click.option("--b", excludes=["a"])
    def cli(a, b):
        click.echo("ok")

    with pytest.raises(click.UsageError) as exc:
        cli.main(["--a", "1", "--b", "2"], prog_name="cli", standalone_mode=False)
    assert str(exc.value) == "Option '--b' cannot be used together with option '--a'."


def test_req7_only_enforced_from_declaring_side():
    """REQ-7; technique: negative / error cases"""

    @click.command()
    @click.option("--a", excludes=["b"])
    @click.option("--b", requires=["c"])
    @click.option("--c")
    def cli(a, b, c):
        click.echo("ok")

    r = CliRunner()
    # b given without a: excludes declared on a imposes nothing
    res = r.invoke(cli, ["--b", "1", "--c", "1"])
    assert res.exit_code == 0
    # both given: message names declaring option (--a) first, even if --b typed first
    res = r.invoke(cli, ["--b", "1", "--c", "1", "--a", "1"])
    assert res.exit_code == 2
    assert _excl_msg("--a", "--b") in res.output
    assert _excl_msg("--b", "--a") not in res.output


@pytest.mark.parametrize(
    "a_given, c_given, expect_error",
    [(False, False, False), (False, True, False), (True, False, False), (True, True, True)],
)
def test_req7_excludes_decision_table(a_given, c_given, expect_error):
    """REQ-7; technique: decision table"""

    @click.command()
    @click.option("--a", excludes="c")
    @click.option("--c", default="dflt")
    def cli(a, c):
        click.echo("ok")

    args = []
    if a_given:
        args += ["--a", "1"]
    if c_given:
        args += ["--c", "1"]
    res = CliRunner().invoke(cli, args)
    if expect_error:
        assert res.exit_code == 2
        assert _excl_msg("--a", "--c") in res.output
    else:
        assert res.exit_code == 0
        assert "ok" in res.output


# ---------------------------------------------------------------------------
# REQ-8
# ---------------------------------------------------------------------------


def test_req8_sequence_of_invocations_independent():
    """REQ-8; technique: state / sequence"""
    cli = _demo_cli()
    r = CliRunner()
    seq = [
        (["--password", "x"], 2, _req_msg("--password", "--user")),
        (["--password", "x", "--user", "u"], 0, "ok"),
        (["--password", "x"], 2, _req_msg("--password", "--user")),
        (["--token", "t"], 0, "ok"),
        (["--token", "t", "--password", "p", "--user", "u"], 2, _excl_msg("--token", "--password")),
        ([], 0, "ok"),
    ]
    for args, code, text in seq:
        res = r.invoke(cli, args)
        assert res.exit_code == code, args
        assert text in res.output, args


def test_req8_resilient_parsing_skips_checks():
    """REQ-8; technique: state / sequence"""
    cli = _demo_cli()
    ctx = cli.make_context("cli", ["--password", "x"], resilient_parsing=True)
    assert ctx.params["password"] == "x"
    ctx = cli.make_context(
        "cli", ["--user", "u", "--token", "t", "--password", "p"], resilient_parsing=True
    )
    assert ctx.params["token"] == "t"
    # afterwards a normal parse still checks
    with pytest.raises(click.UsageError) as exc:
        cli.make_context("cli", ["--password", "x"])
    assert str(exc.value) == "Option '--password' requires option '--user'."


def test_req8_processing_errors_and_eager_options_take_precedence():
    """REQ-8; technique: state / sequence"""

    @click.command()
    @click.option("--req", required=True)
    @click.option("--n", type=int, default=0)
    @click.option("--user")
    @click.option("--password", requires=["user"])
    def cli(req, n, user, password):
        click.echo("ok")

    r = CliRunner()
    res = r.invoke(cli, ["--password", "x"])
    assert res.exit_code == 2
    assert "Missing option '--req'" in res.output
    assert "requires option" not in res.output

    res = r.invoke(cli, ["--req", "r", "--n", "abc", "--password", "x"])
    assert res.exit_code == 2
    assert "Invalid value" in res.output
    assert "requires option" not in res.output

    res = r.invoke(cli, ["--password", "x", "--help"])
    assert res.exit_code == 0
    assert "Usage:" in res.output
    assert "Error:" not in res.output


def test_req8_constraint_reported_before_extra_args():
    """REQ-8; technique: state / sequence"""
    cli = _demo_cli()
    r = CliRunner()
    res = r.invoke(cli, ["--password", "x", "extra"])
    assert res.exit_code == 2
    assert _req_msg("--password", "--user") in res.output
    assert "Got unexpected extra argument" not in res.output

    res = r.invoke(cli, ["--password", "x", "--user", "u", "extra"])
    assert res.exit_code == 2
    assert "Got unexpected extra argument (extra)" in res.output


def test_req8_reported_violation_independent_of_token_order():
    """REQ-8; technique: order / permutation"""

    @click.command()
    @click.option("--a", requires="x", excludes="y")
    @click.option("--b", excludes="a")
    @click.option("--x")
    @click.option("--y")
    def cli(a, b, x, y):
        click.echo("ok")

    tokens = [["--a", "1"], ["--b", "2"], ["--y", "3"]]
    for perm in itertools.permutations(tokens):
        args = [t for pair in perm for t in pair]
        res = CliRunner().invoke(cli, args)
        assert res.exit_code == 2, args
        assert res.output.splitlines()[-1] == _req_msg("--a", "--x"), args


def test_req8_group_and_subcommand_checked_independently():
    """REQ-8; technique: state / sequence"""

    @click.group()
    @click.option("--t")
    def grp(t):
        pass

    @grp.command()
    @click.option("--s", requires="t")
    @click.option("--t")
    def sub(s, t):
        click.echo("sub ok")

    r = CliRunner()
    res = r.invoke(grp, ["--t", "1", "sub", "--s", "2"])
    assert res.exit_code == 2
    assert _req_msg("--s", "--t") in res.output
    res = r.invoke(grp, ["sub", "--s", "2", "--t", "1"])
    assert res.exit_code == 0
    assert "sub ok" in res.output


# ---------------------------------------------------------------------------
# REQ-9
# ---------------------------------------------------------------------------


def _random_command(spec, empty_constraints):
    params = []
    for name, kind, required, default in spec:
        kw = {}
        if empty_constraints:
            kw = {"requires": (), "excludes": None}
        if kind == "flag":
            params.append(click.Option([f"--{name}"], is_flag=True, **kw))
        elif kind == "int":
            params.append(
                click.Option([f"--{name}"], type=int, required=required, default=default, **kw)
            )
        else:
            params.append(
                click.Option([f"--{name}"], required=required, default=default, **kw)
            )

    def callback(**kwargs):
        click.echo(repr(sorted(kwargs.items())))

    return click.Command("cli", params=params, callback=callback, help="Demo.")


def test_req9_unused_constraints_change_nothing():
    """REQ-9; technique: property"""
    rng = random.Random(1234)
    r = CliRunner()
    for _ in range(150):
        n = rng.randint(1, 4)
        spec = []
        for i in range(n):
            kind = rng.choice(["str", "int", "flag"])
            required = kind != "flag" and rng.random() < 0.25
            if kind == "int":
                default = rng.choice([None, rng.randint(0, 9)])
            elif kind == "str":
                default = rng.choice([None, "d"])
            else:
                default = None
            spec.append((f"o{i}", kind, required, default))
        args = []
        for _ in range(rng.randint(0, 5)):
            choice = rng.random()
            name, kind, _, _ = rng.choice(spec)
            if choice < 0.7:
                args.append(f"--{name}")
                if kind == "int":
                    args.append(rng.choice(["1", "42", "abc"]))
                elif kind == "str":
                    args.append(rng.choice(["v", "w"]))
            elif choice < 0.85:
                args.append("--unknown")
            else:
                args.append("extra")

        base = _random_command(spec, empty_constraints=False)
        other = _random_command(spec, empty_constraints=True)
        for p in base.params + other.params:
            assert p.requires == ()
            assert p.excludes == ()

        rb = r.invoke(base, args)
        ro = r.invoke(other, args)
        assert rb.exit_code == ro.exit_code, args
        assert rb.output == ro.output, args

        hb = r.invoke(base, ["--help"])
        ho = r.invoke(other, ["--help"])
        assert hb.exit_code == ho.exit_code == 0
        assert hb.output == ho.output

        assert base.to_info_dict(click.Context(base)) == other.to_info_dict(
            click.Context(other)
        )
