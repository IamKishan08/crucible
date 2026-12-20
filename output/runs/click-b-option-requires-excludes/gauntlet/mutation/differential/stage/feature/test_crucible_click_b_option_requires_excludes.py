import random

import click
import pytest
from click.testing import CliRunner


def _cmd(*params, name="cli"):
    def callback(**kwargs):
        click.echo("ok")

    return click.Command(name, params=list(params), callback=callback)


def _param(cmd, name):
    for p in cmd.params:
        if p.name == name:
            return p
    raise AssertionError(f"no param {name}")


def _secondary_only_flag(decls, **kwargs):
    """A boolean flag whose ``opts`` list is empty but ``secondary_opts`` is not."""
    opt = click.Option(decls, default=False, **kwargs)
    opt.opts = []
    return opt


# --------------------------------------------------------------------------- REQ-1


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, ()),
        ("x", ("x",)),
        (["b", "c"], ("b", "c")),
        (("b", "c"), ("b", "c")),
    ],
)
def test_req1_normalization_classes(value, expected):
    """REQ-1; technique: equivalence partitioning"""
    opt = click.Option(["--a"], requires=value, excludes=value)
    assert opt.requires == expected
    assert opt.excludes == expected
    assert isinstance(opt.requires, tuple)
    assert isinstance(opt.excludes, tuple)


def test_req1_defaults_are_empty_tuples():
    """REQ-1; technique: equivalence partitioning"""
    opt = click.Option(["--a"])
    assert opt.requires == ()
    assert opt.excludes == ()


def test_req1_decorator_passes_through():
    """REQ-1; technique: equivalence partitioning"""

    @click.command()
    @click.option("--user")
    @click.option("--password", requires=["user"])
    @click.option("--token", excludes="password")
    def cli(user, password, token):
        click.echo("ok")

    assert _param(cli, "password").requires == ("user",)
    assert _param(cli, "password").excludes == ()
    assert _param(cli, "token").excludes == ("password",)
    assert _param(cli, "token").requires == ()
    assert cli.params[2].excludes == ("password",)


def test_req1_info_dict_help_and_usage_unchanged():
    """REQ-1; technique: equivalence partitioning"""
    plain = click.Option(["--a"])
    constrained = click.Option(["--a"], requires=["b"], excludes=["c"])
    assert constrained.to_info_dict() == plain.to_info_dict()

    without = _cmd(click.Option(["--a"]), click.Option(["--b"]), click.Option(["--c"]))
    with_c = _cmd(
        click.Option(["--a"], requires=["b"], excludes=["c"]),
        click.Option(["--b"]),
        click.Option(["--c"]),
    )
    r1 = CliRunner().invoke(without, ["--help"])
    r2 = CliRunner().invoke(with_c, ["--help"])
    assert r1.exit_code == r2.exit_code == 0
    assert r1.output == r2.output
    u1 = CliRunner().invoke(without, ["--nope"])
    u2 = CliRunner().invoke(with_c, ["--nope"])
    assert u1.exit_code == u2.exit_code == 2
    assert u1.output == u2.output


@pytest.mark.parametrize(
    "value, expected",
    [
        ([], ()),
        ((), ()),
        (["b"], ("b",)),
        (["b", "b", "b"], ("b",)),
        (["b", "c", "b"], ("b", "c")),
        (["d", "c", "b", "a", "c", "d", "e"], ("d", "c", "b", "a", "e")),
    ],
)
def test_req1_sequence_sizes_and_duplicates(value, expected):
    """REQ-1; technique: boundary values"""
    assert click.Option(["--a"], requires=value).requires == expected
    assert click.Option(["--a"], excludes=value).excludes == expected


def test_req1_doc_example():
    """REQ-1; technique: boundary values"""
    assert click.Option(["--a"], requires=["b", "c", "b"]).requires == ("b", "c")


# --------------------------------------------------------------------------- REQ-2


def test_req2_first_declared_opt_is_display_name():
    """REQ-2; technique: equivalence partitioning"""
    cli = _cmd(
        click.Option(["-v", "--verbose"], is_flag=True, requires=["user"]),
        click.Option(["-u", "--user"]),
    )
    r = CliRunner().invoke(cli, ["--verbose"])
    assert r.exit_code == 2
    assert "Error: Option '-v' requires option '-u'." in r.output


def test_req2_long_only_and_dashed_names():
    """REQ-2; technique: equivalence partitioning"""
    cli = _cmd(
        click.Option(["--long-name", "short"], requires=["dry_run"]),
        click.Option(["--dry-run"], is_flag=True),
    )
    r = CliRunner().invoke(cli, ["--long-name", "x"])
    assert r.exit_code == 2
    assert "Error: Option '--long-name' requires option '--dry-run'." in r.output


def test_req2_secondary_opts_used_when_opts_empty_as_target():
    """REQ-2; technique: equivalence partitioning"""
    debug = _secondary_only_flag(["--debug/--no-debug"])
    cli = _cmd(click.Option(["--a"], requires=["debug"]), debug)
    r = CliRunner().invoke(cli, ["--a", "x"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires option '--no-debug'." in r.output
    assert "'debug'" not in r.output
    assert "None" not in r.output


def test_req2_first_of_two_secondary_opts_is_used():
    """REQ-2; technique: equivalence partitioning"""
    debug = _secondary_only_flag(["--debug/--no-debug", "--dbg/--no-dbg"])
    cli = _cmd(click.Option(["--a"], requires=["debug"]), debug)
    r = CliRunner().invoke(cli, ["--a", "x"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires option '--no-debug'." in r.output
    assert "--no-dbg" not in r.output


def test_req2_secondary_opts_used_for_declaring_option():
    """REQ-2; technique: equivalence partitioning"""
    debug = _secondary_only_flag(["--debug/--no-debug"], requires=["b"])
    cli = _cmd(debug, click.Option(["--b"]))
    r = CliRunner().invoke(cli, ["--no-debug"])
    assert r.exit_code == 2
    assert "Error: Option '--no-debug' requires option '--b'." in r.output


def test_req2_shared_name_uses_first_declared_option():
    """REQ-2; technique: equivalence partitioning"""
    cli = _cmd(
        click.Option(["--a"], requires=["tgt"]),
        click.Option(["--first", "tgt"]),
        click.Option(["--second", "tgt"]),
    )
    r = CliRunner().invoke(cli, ["--a", "x"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires option '--first'." in r.output


# --------------------------------------------------------------------------- REQ-3


def test_req3_self_reference():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], excludes=["a"])])
    assert str(e.value) == "Option '--a' cannot require or exclude itself."
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], requires="a")])
    assert str(e.value) == "Option '--a' cannot require or exclude itself."


def test_req3_unknown_name_and_argument_name():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], requires=["zzz"])])
    assert str(e.value) == "Option '--a' refers to unknown option 'zzz'."
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[click.Option(["--a"], excludes=["f"]), click.Argument(["f"])],
        )
    assert str(e.value) == "Option '--a' refers to unknown option 'f'."


def test_req3_require_and_exclude_same():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"], excludes=["b"]),
                click.Option(["--b"]),
            ],
        )
    assert str(e.value) == "Option '--a' cannot both require and exclude option '--b'."


def test_req3_decorators_and_group_validate():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:

        @click.command()
        @click.option("--a", requires=["zzz"])
        def cli(a):
            pass

    assert str(e.value) == "Option '--a' refers to unknown option 'zzz'."

    with pytest.raises(ValueError) as e:

        @click.group()
        @click.option("--g", excludes=["g"])
        def grp(g):
            pass

    assert str(e.value) == "Option '--g' cannot require or exclude itself."

    @click.group()
    @click.option("--h")
    def grp2(h):
        pass

    with pytest.raises(ValueError) as e:

        @grp2.command()
        @click.option("--s", requires=["h"])
        def sub(s):
            pass

    assert str(e.value) == "Option '--s' refers to unknown option 'h'."


def test_req3_standalone_option_not_validated():
    """REQ-3; technique: negative / error cases"""
    opt = click.Option(["--a"], requires=["a", "zzz"], excludes=["zzz"])
    assert opt.requires == ("a", "zzz")


def test_req3_requires_checked_before_excludes():
    """REQ-3; technique: order / permutation"""
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], requires=["zzz"], excludes=["a"])])
    assert str(e.value) == "Option '--a' refers to unknown option 'zzz'."
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], excludes=["zzz"], requires=["a"])])
    assert str(e.value) == "Option '--a' cannot require or exclude itself."


def test_req3_listed_order_within_requires():
    """REQ-3; technique: order / permutation"""
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], requires=["zzz", "a"])])
    assert str(e.value) == "Option '--a' refers to unknown option 'zzz'."
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[click.Option(["--a"], requires=["a", "zzz"])])
    assert str(e.value) == "Option '--a' cannot require or exclude itself."


def test_req3_declaration_order_decides():
    """REQ-3; technique: order / permutation"""

    def x():
        return click.Option(["--x"], requires=["nope1"])

    def y():
        return click.Option(["--y"], requires=["nope2"])

    with pytest.raises(ValueError) as e:
        click.Command("c", params=[x(), y()])
    assert str(e.value) == "Option '--x' refers to unknown option 'nope1'."
    with pytest.raises(ValueError) as e:
        click.Command("c", params=[y(), x()])
    assert str(e.value) == "Option '--y' refers to unknown option 'nope2'."

    # an earlier option's overlap error wins over a later option's unknown name
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"], excludes=["b"]),
                click.Option(["--b"], requires=["zzz"]),
            ],
        )
    assert str(e.value) == "Option '--a' cannot both require and exclude option '--b'."


def test_req3_name_checks_before_overlap_and_overlap_order():
    """REQ-3; technique: order / permutation"""
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"], excludes=["b", "zzz"]),
                click.Option(["--b"]),
            ],
        )
    assert str(e.value) == "Option '--a' refers to unknown option 'zzz'."

    def build(req, exc):
        return click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=req, excludes=exc),
                click.Option(["--b"]),
                click.Option(["--c"]),
            ],
        )

    with pytest.raises(ValueError) as e:
        build(["c", "b"], ["b", "c"])
    assert str(e.value) == "Option '--a' cannot both require and exclude option '--c'."
    with pytest.raises(ValueError) as e:
        build(["b", "c"], ["c", "b"])
    assert str(e.value) == "Option '--a' cannot both require and exclude option '--b'."


# --------------------------------------------------------------------------- REQ-4


def test_req4_two_cycle_doc_example():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"]),
                click.Option(["--b"], requires=["a"]),
            ],
        )
    assert str(e.value) == "Cycle detected in 'requires': '--a' -> '--b' -> '--a'."


def test_req4_stack_slice_only():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"]),
                click.Option(["--b"], requires=["c"]),
                click.Option(["--c"], requires=["b"]),
            ],
        )
    assert str(e.value) == "Cycle detected in 'requires': '--b' -> '--c' -> '--b'."


def test_req4_finished_branch_not_in_path():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b", "c"]),
                click.Option(["--b"]),
                click.Option(["--c"], requires=["a"]),
            ],
        )
    assert str(e.value) == "Cycle detected in 'requires': '--a' -> '--c' -> '--a'."


def test_req4_cycle_found_from_later_root():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--x"], requires=["y"]),
                click.Option(["--y"]),
                click.Option(["--p"], requires=["q"]),
                click.Option(["--q"], requires=["p"]),
            ],
        )
    assert str(e.value) == "Cycle detected in 'requires': '--p' -> '--q' -> '--p'."


def test_req4_decorator_order_and_name_checks_first():
    """REQ-4; technique: negative / error cases"""
    with pytest.raises(ValueError) as e:

        @click.command()
        @click.option("--a", requires=["b"])
        @click.option("--b", requires=["a"])
        def cli1(a, b):
            pass

    assert str(e.value) == "Cycle detected in 'requires': '--a' -> '--b' -> '--a'."

    with pytest.raises(ValueError) as e:

        @click.command()
        @click.option("--b", requires=["a"])
        @click.option("--a", requires=["b"])
        def cli2(a, b):
            pass

    assert str(e.value) == "Cycle detected in 'requires': '--b' -> '--a' -> '--b'."

    with pytest.raises(ValueError) as e:
        click.Command(
            "c",
            params=[
                click.Option(["--a"], requires=["b"]),
                click.Option(["--b"], requires=["a"]),
                click.Option(["--c"], requires=["zzz"]),
            ],
        )
    assert str(e.value) == "Option '--c' refers to unknown option 'zzz'."


def test_req4_long_cycle():
    """REQ-4; technique: boundary values"""
    names = ["a", "b", "c", "d", "e"]
    params = [
        click.Option([f"--{n}"], requires=[names[(i + 1) % len(names)]])
        for i, n in enumerate(names)
    ]
    with pytest.raises(ValueError) as e:
        click.Command("c", params=params)
    assert str(e.value) == (
        "Cycle detected in 'requires': '--a' -> '--b' -> '--c' -> '--d' -> '--e' -> '--a'."
    )


def test_req4_acyclic_graphs_allowed():
    """REQ-4; technique: boundary values"""
    # no edges
    click.Command("c", params=[click.Option(["--a"]), click.Option(["--b"])])
    # single edge
    click.Command("c", params=[click.Option(["--a"], requires=["b"]), click.Option(["--b"])])
    # chain
    click.Command(
        "c",
        params=[
            click.Option(["--a"], requires=["b"]),
            click.Option(["--b"], requires=["c"]),
            click.Option(["--c"]),
        ],
    )
    # diamond
    click.Command(
        "c",
        params=[
            click.Option(["--a"], requires=["b", "c"]),
            click.Option(["--b"], requires=["d"]),
            click.Option(["--c"], requires=["d"]),
            click.Option(["--d"]),
        ],
    )
    # long chain
    names = [f"o{i}" for i in range(10)]
    params = [
        click.Option([f"--{n}"], requires=[names[i + 1]] if i + 1 < len(names) else None)
        for i, n in enumerate(names)
    ]
    click.Command("c", params=params)


def test_req4_excludes_never_form_cycles():
    """REQ-4; technique: boundary values"""
    click.Command(
        "c",
        params=[
            click.Option(["--a"], excludes=["b"]),
            click.Option(["--b"], excludes=["a"]),
        ],
    )
    click.Command(
        "c",
        params=[
            click.Option(["--a"], requires=["b"]),
            click.Option(["--b"], excludes=["a"]),
        ],
    )


# --------------------------------------------------------------------------- REQ-5


def _req5_invoke(source, a_supplied=True):
    bkw = {}
    if source == "env":
        bkw["envvar"] = "REQ5_B"
    if source == "prompt":
        bkw["prompt"] = True
    if source == "default":
        bkw["default"] = "dflt"
    cli = _cmd(click.Option(["--a"], requires=["b"]), click.Option(["--b"], **bkw))
    args = ["--a", "x"] if a_supplied else []
    extra = {"env": {"REQ5_B": None, "APP_B": None, "APP_A": None}}
    if source == "commandline":
        args += ["--b", "y"]
    elif source == "env":
        extra["env"]["REQ5_B"] = "y"
    elif source == "autoenv":
        extra["env"]["APP_B"] = "y"
        extra["auto_envvar_prefix"] = "APP"
    elif source == "prompt":
        extra["input"] = "y\n"
    elif source == "default_map":
        extra["default_map"] = {"b": "y"}
    return CliRunner().invoke(cli, args, **extra)


@pytest.mark.parametrize("source", ["commandline", "env", "autoenv", "prompt"])
def test_req5_supplied_sources(source):
    """REQ-5; technique: equivalence partitioning"""
    r = _req5_invoke(source)
    assert r.exit_code == 0, r.output
    assert "requires option" not in r.output


@pytest.mark.parametrize("source", ["default", "default_map", "absent"])
def test_req5_not_supplied_sources(source):
    """REQ-5; technique: equivalence partitioning"""
    r = _req5_invoke(source)
    assert r.exit_code == 2
    assert "Error: Option '--a' requires option '--b'." in r.output


def test_req5_value_irrelevant():
    """REQ-5; technique: equivalence partitioning"""
    cli = _cmd(
        click.Option(["--a"], requires=["b"]),
        click.Option(["--b/--no-b"], default=False),
    )
    r = CliRunner().invoke(cli, ["--a", "x", "--no-b"])
    assert r.exit_code == 0, r.output

    cli2 = _cmd(click.Option(["--a"], requires=["b"]), click.Option(["--b"], default="d"))
    r = CliRunner().invoke(cli2, ["--a", "x", "--b", "d"])
    assert r.exit_code == 0, r.output

    cli3 = _cmd(click.Option(["--a"], excludes=["c"]), click.Option(["--c"], default="d"))
    r = CliRunner().invoke(cli3, ["--a", "x"])
    assert r.exit_code == 0, r.output


def test_req5_doc_example_default_vs_env():
    """REQ-5; technique: equivalence partitioning"""

    @click.command()
    @click.option("--user", envvar="DEMO_USER", default="admin")
    @click.option("--password", requires=["user"])
    @click.option("--token", excludes="password")
    def cli(user, password, token):
        click.echo("ok")

    r = CliRunner().invoke(cli, ["--password", "x"], env={"DEMO_USER": None})
    assert r.exit_code == 2
    assert "Error: Option '--password' requires option '--user'." in r.output
    r = CliRunner().invoke(cli, ["--password", "x"], env={"DEMO_USER": "bob"})
    assert r.exit_code == 0
    assert "ok" in r.output


@pytest.mark.parametrize(
    "source, a_supplied, ok",
    [
        ("commandline", True, True),
        ("env", True, True),
        ("autoenv", True, True),
        ("prompt", True, True),
        ("default", True, False),
        ("default_map", True, False),
        ("absent", True, False),
        ("commandline", False, True),
        ("env", False, True),
        ("default", False, True),
        ("default_map", False, True),
        ("absent", False, True),
    ],
)
def test_req5_source_decision_table(source, a_supplied, ok):
    """REQ-5; technique: decision table"""
    r = _req5_invoke(source, a_supplied)
    if ok:
        assert r.exit_code == 0, r.output
        assert "requires option" not in r.output
    else:
        assert r.exit_code == 2
        assert "Error: Option '--a' requires option '--b'." in r.output


@pytest.mark.parametrize(
    "c_source, ok",
    [
        ("commandline", False),
        ("env", False),
        ("default", True),
        ("default_map", True),
        ("absent", True),
    ],
)
def test_req5_excludes_source_decision_table(c_source, ok):
    """REQ-5; technique: decision table"""
    ckw = {}
    if c_source == "env":
        ckw["envvar"] = "REQ5_C"
    if c_source == "default":
        ckw["default"] = "d"
    cli = _cmd(click.Option(["--a"], excludes=["c"]), click.Option(["--c"], **ckw))
    args = ["--a", "x"]
    extra = {"env": {"REQ5_C": None}}
    if c_source == "commandline":
        args += ["--c", "y"]
    elif c_source == "env":
        extra["env"]["REQ5_C"] = "y"
    elif c_source == "default_map":
        extra["default_map"] = {"c": "y"}
    r = CliRunner().invoke(cli, args, **extra)
    if ok:
        assert r.exit_code == 0, r.output
    else:
        assert r.exit_code == 2
        assert "Error: Option '--a' cannot be used together with option '--c'." in r.output


# --------------------------------------------------------------------------- REQ-6


def test_req6_standalone_output_and_exit_code():
    """REQ-6; technique: negative / error cases"""

    @click.command()
    @click.option("--user", envvar="DEMO_USER", default="admin")
    @click.option("--password", requires=["user"])
    @click.option("--token", excludes="password")
    def cli(user, password, token):
        click.echo("ok")

    r = CliRunner().invoke(cli, ["--password", "x"], env={"DEMO_USER": None})
    assert r.exit_code == 2
    assert "Usage: cli [OPTIONS]" in r.output
    assert (
        "Try 'cli --help' for help.\n\nError: Option '--password' requires option '--user'."
        in r.output
    )
    assert "ok" not in r.output.replace("--", "")


def test_req6_raises_usage_error():
    """REQ-6; technique: negative / error cases"""
    cli = _cmd(click.Option(["--a"], requires=["b"]), click.Option(["--b"]))
    r = CliRunner().invoke(cli, ["--a", "x"], standalone_mode=False)
    assert isinstance(r.exception, click.UsageError)
    assert str(r.exception) == "Option '--a' requires option '--b'."
    with pytest.raises(click.UsageError) as e:
        cli.make_context("cli", ["--a", "x"])
    assert str(e.value) == "Option '--a' requires option '--b'."


@pytest.mark.parametrize(
    "a, b, ok",
    [(True, True, True), (True, False, False), (False, True, True), (False, False, True)],
)
def test_req6_decision_table(a, b, ok):
    """REQ-6; technique: decision table"""
    cli = _cmd(click.Option(["--a"], requires=["b"]), click.Option(["--b"]))
    args = (["--a", "x"] if a else []) + (["--b", "y"] if b else [])
    r = CliRunner().invoke(cli, args)
    if ok:
        assert r.exit_code == 0, r.output
        assert "ok" in r.output
    else:
        assert r.exit_code == 2
        assert "Error: Option '--a' requires option '--b'." in r.output


@pytest.mark.parametrize(
    "b_given, c_given, ok",
    [(True, True, True), (True, False, False), (False, True, False), (False, False, False)],
)
def test_req6_multiple_requires_decision_table(b_given, c_given, ok):
    """REQ-6; technique: decision table"""
    cli = _cmd(
        click.Option(["--a"], requires=["b", "c"]),
        click.Option(["--b"]),
        click.Option(["--c"]),
    )
    args = ["--a", "x"] + (["--b", "y"] if b_given else []) + (["--c", "z"] if c_given else [])
    r = CliRunner().invoke(cli, args)
    if ok:
        assert r.exit_code == 0
    else:
        assert r.exit_code == 2
        missing = "--b" if not b_given else "--c"
        assert f"Error: Option '--a' requires option '{missing}'." in r.output


# --------------------------------------------------------------------------- REQ-7


def test_req7_standalone_output_and_exit_code():
    """REQ-7; technique: negative / error cases"""

    @click.command()
    @click.option("--user", envvar="DEMO_USER", default="admin")
    @click.option("--password", requires=["user"])
    @click.option("--token", excludes="password")
    def cli(user, password, token):
        click.echo("ok")

    r = CliRunner().invoke(cli, ["--user", "u", "--token", "t", "--password", "p"])
    assert r.exit_code == 2
    assert "Usage: cli [OPTIONS]" in r.output
    assert "Try 'cli --help' for help.\n\nError: " in r.output
    assert r.output.splitlines()[-1] == (
        "Error: Option '--token' cannot be used together with option '--password'."
    )


def test_req7_raises_usage_error_and_names_declaring_option_first():
    """REQ-7; technique: negative / error cases"""
    cli = _cmd(click.Option(["--password"]), click.Option(["--token"], excludes=["password"]))
    for args in (["--password", "p", "--token", "t"], ["--token", "t", "--password", "p"]):
        r = CliRunner().invoke(cli, args, standalone_mode=False)
        assert isinstance(r.exception, click.UsageError)
        assert str(r.exception) == (
            "Option '--token' cannot be used together with option '--password'."
        )


@pytest.mark.parametrize(
    "a, c, ok",
    [(True, True, False), (True, False, True), (False, True, True), (False, False, True)],
)
def test_req7_decision_table(a, c, ok):
    """REQ-7; technique: decision table"""
    cli = _cmd(click.Option(["--a"], excludes=["c"]), click.Option(["--c"]))
    args = (["--a", "x"] if a else []) + (["--c", "y"] if c else [])
    r = CliRunner().invoke(cli, args)
    if ok:
        assert r.exit_code == 0, r.output
    else:
        assert r.exit_code == 2
        assert "Error: Option '--a' cannot be used together with option '--c'." in r.output


# --------------------------------------------------------------------------- REQ-8


def test_req8_requires_before_excludes_within_option():
    """REQ-8; technique: decision table"""
    cli = _cmd(
        click.Option(["--a"], requires=["b"], excludes=["c"]),
        click.Option(["--b"]),
        click.Option(["--c"]),
    )
    r = CliRunner().invoke(cli, ["--a", "x", "--c", "z"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires option '--b'." in r.output
    assert "cannot be used together" not in r.output


def test_req8_declaration_order_across_options():
    """REQ-8; technique: decision table"""

    def build(x_first):
        x = click.Option(["--x"], excludes=["y"])
        z = click.Option(["--z"], requires=["w"])
        rest = [click.Option(["--y"]), click.Option(["--w"])]
        return _cmd(*([x, z] if x_first else [z, x]), *rest)

    args = ["--z", "3", "--y", "2", "--x", "1"]
    r = CliRunner().invoke(build(True), args)
    assert r.exit_code == 2
    assert "Error: Option '--x' cannot be used together with option '--y'." in r.output
    r = CliRunner().invoke(build(False), args)
    assert r.exit_code == 2
    assert "Error: Option '--z' requires option '--w'." in r.output


def test_req8_repeated_invocations_independent():
    """REQ-8; technique: state / sequence"""
    cli = _cmd(click.Option(["--a"], requires=["b"]), click.Option(["--b"]))
    runner = CliRunner()
    seq = [
        (["--a", "x"], 2),
        (["--a", "x", "--b", "y"], 0),
        (["--a", "x"], 2),
        ([], 0),
        (["--a", "x"], 2),
    ]
    for args, code in seq:
        r = runner.invoke(cli, args)
        assert r.exit_code == code, (args, r.output)
        if code == 2:
            assert "Error: Option '--a' requires option '--b'." in r.output


def test_req8_processing_errors_win():
    """REQ-8; technique: state / sequence"""
    cli = _cmd(
        click.Option(["--a"], requires=["b"]),
        click.Option(["--b"]),
        click.Option(["--r"], required=True),
        click.Option(["--n"], type=int),
    )
    r = CliRunner().invoke(cli, ["--a", "x"])
    assert r.exit_code == 2
    assert "Missing option '--r'" in r.output
    assert "requires option" not in r.output

    r = CliRunner().invoke(cli, ["--a", "x", "--r", "1", "--n", "abc"])
    assert r.exit_code == 2
    assert "Invalid value" in r.output
    assert "requires option" not in r.output


def test_req8_eager_options_exit_early():
    """REQ-8; technique: state / sequence"""

    @click.command()
    @click.version_option(version="1.0", prog_name="cli")
    @click.option("--a", requires=["b"])
    @click.option("--b")
    def cli(a, b):
        click.echo("ok")

    r = CliRunner().invoke(cli, ["--a", "x", "--help"])
    assert r.exit_code == 0
    assert "Usage:" in r.output
    assert "requires option" not in r.output
    r = CliRunner().invoke(cli, ["--a", "x", "--version"])
    assert r.exit_code == 0
    assert "1.0" in r.output
    assert "requires option" not in r.output


def test_req8_extra_args_reported_only_without_violation():
    """REQ-8; technique: state / sequence"""
    cli = _cmd(click.Option(["--a"], requires=["b"]), click.Option(["--b"]))
    r = CliRunner().invoke(cli, ["--a", "x", "extra"])
    assert r.exit_code == 2
    assert "Error: Option '--a' requires option '--b'." in r.output
    assert "unexpected extra argument" not in r.output
    r = CliRunner().invoke(cli, ["--a", "x", "--b", "y", "extra"])
    assert r.exit_code == 2
    assert "unexpected extra argument" in r.output
    assert "requires option" not in r.output


def test_req8_resilient_parsing_skips_checks():
    """REQ-8; technique: state / sequence"""
    cli = _cmd(
        click.Option(["--a"], requires=["b"], excludes=["c"]),
        click.Option(["--b"]),
        click.Option(["--c"]),
    )
    cli.make_context("cli", ["--a", "x", "--c", "z"], resilient_parsing=True)
    with pytest.raises(click.UsageError) as e:
        cli.make_context("cli", ["--a", "x", "--c", "z"])
    assert str(e.value) == "Option '--a' requires option '--b'."


def test_req8_group_and_subcommand_checked_independently():
    """REQ-8; technique: state / sequence"""

    @click.group()
    @click.option("--g", requires=["h"])
    @click.option("--h")
    def grp(g, h):
        pass

    @grp.command()
    @click.option("--s", requires=["t"])
    @click.option("--t")
    def sub(s, t):
        click.echo("sub ok")

    runner = CliRunner()
    r = runner.invoke(grp, ["--g", "1", "--h", "2", "sub", "--s", "x"])
    assert r.exit_code == 2
    assert "Error: Option '--s' requires option '--t'." in r.output
    r = runner.invoke(grp, ["--g", "1", "sub", "--s", "x", "--t", "y"])
    assert r.exit_code == 2
    assert "Error: Option '--g' requires option '--h'." in r.output
    assert "sub ok" not in r.output
    r = runner.invoke(grp, ["--g", "1", "--h", "2", "sub", "--s", "x", "--t", "y"])
    assert r.exit_code == 0
    assert "sub ok" in r.output


# --------------------------------------------------------------------------- REQ-9


_POOL = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]
_EMPTY_VARIANTS = [None, [], ()]


def _build_random(specs, constraint_value):
    captured = []
    params = []
    for n, kind in specs:
        kw = {}
        if constraint_value is not _OMIT:
            kw = {"requires": constraint_value, "excludes": constraint_value}
        if kind == "str":
            params.append(click.Option([f"--{n}"], **kw))
        elif kind == "flag":
            params.append(click.Option([f"--{n}"], is_flag=True, **kw))
        else:
            params.append(click.Option([f"--{n}"], type=int, **kw))

    def callback(**kwargs):
        captured.append(dict(kwargs))
        click.echo(repr(sorted(kwargs.items())))

    return click.Command("cli", params=params, callback=callback), captured


_OMIT = object()


def test_req9_random_unconstrained_commands_match_baseline():
    """REQ-9; technique: property"""
    rng = random.Random(1234)
    runner = CliRunner()
    for case in range(150):
        names = rng.sample(_POOL, rng.randint(0, 5))
        specs = [(n, rng.choice(["str", "flag", "int"])) for n in names]
        empty = rng.choice(_EMPTY_VARIANTS)
        base, base_cap = _build_random(specs, _OMIT)
        other, other_cap = _build_random(specs, empty)

        for p in other.params:
            assert p.requires == ()
            assert p.excludes == ()

        chosen = rng.sample(specs, rng.randint(0, len(specs)))
        args = []
        for n, kind in chosen:
            if kind == "flag":
                args.append(f"--{n}")
            elif kind == "int":
                args += [f"--{n}", str(rng.randint(0, 999))]
            else:
                value = "".join(rng.choice("abcxyz") for _ in range(rng.randint(1, 6)))
                args += [f"--{n}", value]

        invalid = rng.random() < 0.2
        if invalid:
            int_opts = [n for n, k in specs if k == "int"]
            if int_opts and rng.random() < 0.5:
                args += [f"--{rng.choice(int_opts)}", "notanint"]
            else:
                args.append("--no-such-option-here")

        r1 = runner.invoke(base, args)
        r2 = runner.invoke(other, args)
        assert r1.exit_code == r2.exit_code, (case, args)
        assert r1.output == r2.output, (case, args)
        assert base_cap == other_cap, (case, args)
        if invalid:
            assert r1.exit_code == 2
            assert base_cap == []
        else:
            assert r1.exit_code == 0, (case, args, r1.output)
            assert len(base_cap) == 1

        if case % 5 == 0:
            h1 = runner.invoke(base, ["--help"])
            h2 = runner.invoke(other, ["--help"])
            assert h1.exit_code == h2.exit_code == 0
            assert h1.output == h2.output
            assert base.to_info_dict(click.Context(base)) == other.to_info_dict(
                click.Context(other)
            )


def test_req9_no_new_names_and_empty_defaults():
    """REQ-9; technique: property"""
    names = dir(click)
    assert "requires" not in names
    assert "excludes" not in names

    rng = random.Random(1234)
    for _ in range(100):
        n = rng.choice(_POOL)
        kind = rng.choice(["str", "flag", "int", "multiple"])
        if kind == "str":
            opt = click.Option([f"--{n}"])
        elif kind == "flag":
            opt = click.Option([f"--{n}"], is_flag=True)
        elif kind == "int":
            opt = click.Option([f"--{n}"], type=int)
        else:
            opt = click.Option([f"--{n}"], multiple=True)
        assert opt.requires == ()
        assert opt.excludes == ()
        info = opt.to_info_dict()
        assert "requires" not in info
        assert "excludes" not in info
        empty = rng.choice(_EMPTY_VARIANTS)
        same = {
            "str": lambda: click.Option([f"--{n}"], requires=empty, excludes=empty),
            "flag": lambda: click.Option(
                [f"--{n}"], is_flag=True, requires=empty, excludes=empty
            ),
            "int": lambda: click.Option([f"--{n}"], type=int, requires=empty, excludes=empty),
            "multiple": lambda: click.Option(
                [f"--{n}"], multiple=True, requires=empty, excludes=empty
            ),
        }[kind]()
        assert same.to_info_dict() == info
