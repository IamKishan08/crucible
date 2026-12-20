import itertools
import random
import re

import click
import pytest
from click.testing import CliRunner


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _see_also_lines(output):
    """Return the row lines of the "See also:" section (without heading)."""
    lines = output.splitlines()
    idx = lines.index("See also:")
    rows = []
    for line in lines[idx + 1 :]:
        if line == "":
            break
        rows.append(line)
    return rows


def _rows_to_dict(rows):
    result = {}
    for line in rows:
        parts = line.strip().split(None, 1)
        result[parts[0]] = parts[1].strip() if len(parts) > 1 else ""
    return result


def _vcs(see_also):
    @click.group()
    def cli():
        """Version control tool."""

    @cli.command(see_also=see_also)
    def status():
        """Show the working tree status."""

    @cli.command()
    def log():
        """Show commit logs."""

    @cli.command(short_help="Upload local commits.")
    def push():
        """Push changes to the remote."""

    return cli, status


def _direct_render(cmd, parent_ctx=None, width=60):
    ctx = click.Context(cmd, parent=parent_ctx, info_name=cmd.name)
    formatter = click.HelpFormatter(width=width)
    cmd.format_see_also(ctx, formatter)
    return formatter.getvalue(), formatter


# ---------------------------------------------------------------------------
# REQ-1
# ---------------------------------------------------------------------------


def test_req1_accepts_iterable_kinds():
    """REQ-1; technique: equivalence partitioning"""
    assert click.Command("x").see_also == []
    assert click.Command("x", see_also=None).see_also == []
    assert click.Command("x", see_also=["a", "b"]).see_also == ["a", "b"]
    assert click.Command("x", see_also=("a", "b")).see_also == ["a", "b"]
    assert click.Command("x", see_also=(n for n in ["a", "b"])).see_also == ["a", "b"]
    assert click.Command("x", see_also={"only"}).see_also == ["only"]
    sa = click.Command("x", see_also=("a", "b")).see_also
    assert type(sa) is list


def test_req1_entries_stored_verbatim():
    """REQ-1; technique: equivalence partitioning"""
    cmd = click.Command("x", see_also=[" a ", "A", "a", "a-b", "Log\t"])
    assert cmd.see_also == [" a ", "A", "a", "a-b", "Log\t"]


def test_req1_decorators_and_subclasses_pass_through():
    """REQ-1; technique: equivalence partitioning"""

    @click.command(see_also=["a"])
    def c1():
        pass

    @click.group(see_also=["b"])
    def g1():
        pass

    @g1.command(see_also=["c"])
    def c2():
        pass

    @g1.group(see_also=["d"])
    def g2():
        pass

    assert c1.see_also == ["a"]
    assert g1.see_also == ["b"]
    assert c2.see_also == ["c"]
    assert g2.see_also == ["d"]
    assert click.Group("g", see_also=["e"]).see_also == ["e"]
    assert click.CommandCollection("cc", sources=[], see_also=["f"]).see_also == ["f"]


def test_req1_attribute_is_new_list():
    """REQ-1; technique: equivalence partitioning"""
    original = ["a", "b"]
    cmd = click.Command("x", see_also=original)
    assert cmd.see_also == ["a", "b"]
    assert cmd.see_also is not original
    original.append("c")
    assert cmd.see_also == ["a", "b"]


def test_req1_boundary_sizes_and_dedup():
    """REQ-1; technique: boundary values"""
    assert click.Command("x", see_also=[]).see_also == []
    assert click.Command("x", see_also=()).see_also == []
    assert click.Command("x", see_also=["a"]).see_also == ["a"]
    many = [f"cmd{i}" for i in range(50)]
    assert click.Command("x", see_also=many).see_also == many
    assert click.Command("x", see_also=["a", "a"]).see_also == ["a"]
    assert click.Command("x", see_also=("a", "b", "a")).see_also == ["a", "b"]
    assert click.Command("x", see_also=many + many).see_also == many


def test_req1_order_permutation():
    """REQ-1; technique: order / permutation"""
    for perm in itertools.permutations(["a", "b", "c"]):
        assert click.Command("x", see_also=perm).see_also == list(perm)
    for perm in itertools.permutations(["a", "b", "a", "c"]):
        expected = list(dict.fromkeys(perm))
        assert click.Command("x", see_also=perm).see_also == expected


# ---------------------------------------------------------------------------
# REQ-2
# ---------------------------------------------------------------------------


def test_req2_exact_error_messages():
    """REQ-2; technique: negative / error cases"""
    with pytest.raises(TypeError) as exc:
        click.Command("x", see_also="log")
    assert str(exc.value) == "'see_also' must be a list of command names, not a string."

    with pytest.raises(TypeError) as exc:
        click.Command("x", see_also=["log", 3])
    assert str(exc.value) == "'see_also' entries must be strings, got int."

    with pytest.raises(ValueError) as exc:
        click.Command("x", see_also=["log", ""])
    assert str(exc.value) == "'see_also' entries must not be empty."


def test_req2_typename_in_message():
    """REQ-2; technique: negative / error cases"""
    for value, typename in [(None, "NoneType"), (1.5, "float"), (b"x", "bytes"), (["a"], "list")]:
        with pytest.raises(TypeError) as exc:
            click.Command("x", see_also=["ok", value])
        assert str(exc.value) == f"'see_also' entries must be strings, got {typename}."


def test_req2_decorator_raises():
    """REQ-2; technique: negative / error cases"""
    with pytest.raises(TypeError, match=re.escape("'see_also' must be a list of command names, not a string.")):

        @click.command(see_also="log")
        def a():
            pass

    @click.group()
    def g():
        pass

    with pytest.raises(ValueError, match=re.escape("'see_also' entries must not be empty.")):

        @g.command(see_also=[""])
        def b():
            pass


def test_req2_decision_table():
    """REQ-2; technique: decision table"""
    str_msg = "'see_also' must be a list of command names, not a string."
    int_msg = "'see_also' entries must be strings, got int."
    empty_msg = "'see_also' entries must not be empty."
    table = [
        ("log", TypeError, str_msg),
        ("", TypeError, str_msg),
        (["a"], None, None),
        ([3], TypeError, int_msg),
        ([""], ValueError, empty_msg),
        (["", 3], ValueError, empty_msg),
        ([3, ""], TypeError, int_msg),
        (["a", "b"], None, None),
    ]
    for value, exc_type, msg in table:
        if exc_type is None:
            click.Command("x", see_also=value)
        else:
            with pytest.raises(exc_type) as exc:
                click.Command("x", see_also=value)
            assert type(exc.value) is exc_type
            assert str(exc.value) == msg


def test_req2_first_offending_entry_wins_in_any_order():
    """REQ-2; technique: order / permutation"""
    entries = ["ok", 3, None, ""]

    def expected(entry):
        if entry == "":
            return ValueError, "'see_also' entries must not be empty."
        return TypeError, f"'see_also' entries must be strings, got {type(entry).__name__}."

    for perm in itertools.permutations(entries):
        first_bad = next(e for e in perm if e != "ok")
        exc_type, msg = expected(first_bad)
        with pytest.raises(exc_type) as exc:
            click.Command("x", see_also=list(perm))
        assert type(exc.value) is exc_type
        assert str(exc.value) == msg


# ---------------------------------------------------------------------------
# REQ-3
# ---------------------------------------------------------------------------


def test_req3_format_help_call_order():
    """REQ-3; technique: state / sequence"""
    calls = []

    class Rec(click.Command):
        def format_usage(self, ctx, formatter):
            calls.append("format_usage")
            super().format_usage(ctx, formatter)

        def format_help_text(self, ctx, formatter):
            calls.append("format_help_text")
            super().format_help_text(ctx, formatter)

        def format_arguments(self, ctx, formatter):
            calls.append("format_arguments")
            super().format_arguments(ctx, formatter)

        def format_options(self, ctx, formatter):
            calls.append("format_options")
            super().format_options(ctx, formatter)

        def format_see_also(self, ctx, formatter):
            calls.append("format_see_also")
            super().format_see_also(ctx, formatter)

        def format_epilog(self, ctx, formatter):
            calls.append("format_epilog")
            super().format_epilog(ctx, formatter)

    cmd = Rec("x", help="Help.", epilog="Epi.", see_also=["a"])
    result = CliRunner().invoke(cmd, ["--help"])
    assert result.exit_code == 0
    assert calls == [
        "format_usage",
        "format_help_text",
        "format_arguments",
        "format_options",
        "format_see_also",
        "format_epilog",
    ]


def test_req3_repeated_help_render_stable():
    """REQ-3; technique: state / sequence"""
    cli, status = _vcs(["log", "push", "docs"])
    runner = CliRunner()
    first = runner.invoke(cli, ["status", "--help"])
    second = runner.invoke(cli, ["status", "--help"])
    third = runner.invoke(cli, ["status", "--help"])
    assert first.exit_code == second.exit_code == third.exit_code == 0
    assert first.output == second.output == third.output
    assert status.see_also == ["log", "push", "docs"]


def test_req3_group_section_after_commands_before_epilog():
    """REQ-3; technique: equivalence partitioning"""

    @click.group(see_also=["other"], epilog="Group epilog.")
    def cli():
        """Group."""

    @cli.command()
    def sub():
        """Sub."""

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    out = result.output
    assert out.index("Options:") < out.index("Commands:") < out.index("See also:") < out.index("Group epilog.")
    assert _see_also_lines(out) == ["  other"]


def test_req3_example3_before_epilog():
    """REQ-3; technique: equivalence partitioning"""
    cli, _ = _vcs([])

    @cli.command(see_also=["log"], epilog="Run with care.")
    def reset():
        """Reset state."""

    result = CliRunner().invoke(cli, ["reset", "--help"])
    assert result.exit_code == 0
    assert result.output.endswith(
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "See also:\n"
        "  log  Show commit logs.\n"
        "\n"
        "  Run with care.\n"
    )


def test_req3_format_see_also_direct_call():
    """REQ-3; technique: equivalence partitioning"""
    cmd = click.Command("x", see_also=["a", "b"])
    text, _ = _direct_render(cmd)
    assert text.splitlines() == ["See also:", "  a", "  b"]


# ---------------------------------------------------------------------------
# REQ-4
# ---------------------------------------------------------------------------


def test_req4_example1_exact_output():
    """REQ-4; technique: equivalence partitioning"""
    cli, status = _vcs(["log", "push", "docs", "log"])
    assert status.see_also == ["log", "push", "docs"]
    result = CliRunner().invoke(cli, ["status", "--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli status [OPTIONS]\n"
        "\n"
        "  Show the working tree status.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "See also:\n"
        "  log   Show commit logs.\n"
        "  push  Upload local commits.\n"
        "  docs\n"
    )


def test_req4_example2_name_only_rows():
    """REQ-4; technique: equivalence partitioning"""

    @click.command(see_also=["git-log", "git-diff"])
    def status():
        """Show status."""

    result = CliRunner().invoke(status, ["--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: status [OPTIONS]\n"
        "\n"
        "  Show status.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "See also:\n"
        "  git-log\n"
        "  git-diff\n"
    )
    for line in _see_also_lines(result.output):
        assert line == line.rstrip()


def test_req4_boundary_empty_one_many():
    """REQ-4; technique: boundary values"""
    runner = CliRunner()

    cli_none, _ = _vcs([])
    out_empty = runner.invoke(cli_none, ["status", "--help"]).output
    assert "See also" not in out_empty
    assert out_empty.endswith("  --help  Show this message and exit.\n")

    cli_one, _ = _vcs(["log"])
    out_one = runner.invoke(cli_one, ["status", "--help"]).output
    assert _see_also_lines(out_one) == ["  log  Show commit logs."]

    @click.group()
    def cli():
        pass

    @cli.command(see_also=["a", "bbbb", "cc", "zz"])
    def x():
        pass

    @cli.command(help="Alpha.")
    def a():
        pass

    @cli.command(help="Bee.")
    def bbbb():
        pass

    @cli.command()
    def cc():
        pass

    out_many = runner.invoke(cli, ["x", "--help"]).output
    assert _see_also_lines(out_many) == [
        "  a     Alpha.",
        "  bbbb  Bee.",
        "  cc",
        "  zz",
    ]


def test_req4_empty_writes_nothing():
    """REQ-4; technique: boundary values"""
    cmd = click.Command("x", see_also=[])
    text, _ = _direct_render(cmd)
    assert text == ""
    cmd2 = click.Command("x")
    text2, _ = _direct_render(cmd2)
    assert text2 == ""


def test_req4_rows_follow_attribute_order():
    """REQ-4; technique: order / permutation"""
    expected_line = {
        "log": "  log   Show commit logs.",
        "push": "  push  Upload local commits.",
        "docs": "  docs",
    }
    for perm in itertools.permutations(["log", "push", "docs"]):
        cli, status = _vcs(list(perm))
        result = CliRunner().invoke(cli, ["status", "--help"])
        assert result.exit_code == 0
        assert _see_also_lines(result.output) == [expected_line[n] for n in status.see_also]
        assert status.see_also == list(perm)


# ---------------------------------------------------------------------------
# REQ-5
# ---------------------------------------------------------------------------


def test_req5_decision_table():
    """REQ-5; technique: decision table"""
    grp = click.Group("grp")
    sib = click.Command("sib", help="Sibling help.")
    grp.add_command(sib)

    # no parent context
    cmd = click.Command("x", see_also=["sib"])
    text, _ = _direct_render(cmd)
    assert _see_also_lines(text) == ["  sib"]

    # parent command is not a Group
    pctx = click.Context(click.Command("p", help="P."), info_name="p")
    text, _ = _direct_render(cmd, parent_ctx=pctx)
    assert _see_also_lines(text) == ["  sib"]

    # parent is a Group, lookup returns None
    gctx = click.Context(grp, info_name="grp")
    cmd_missing = click.Command("x", see_also=["nope"])
    text, _ = _direct_render(cmd_missing, parent_ctx=gctx)
    assert _see_also_lines(text) == ["  nope"]

    # parent is a Group, lookup finds a command
    text, fmt = _direct_render(cmd, parent_ctx=gctx)
    limit = fmt.width - 6 - len("sib")
    assert _see_also_lines(text) == ["  sib  " + sib.get_short_help_str(limit)]
    assert _see_also_lines(text) == ["  sib  Sibling help."]


def test_req5_description_kinds():
    """REQ-5; technique: equivalence partitioning"""

    @click.group()
    def cli():
        pass

    @cli.command(see_also=["shorth", "derived", "dep", "nohelp", "hid", "me"])
    def me():
        """Me command."""

    @cli.command(short_help="Short one.")
    def shorth():
        """Long help that is not shown."""

    @cli.command()
    def derived():
        """Derived text."""

    @cli.command(deprecated=True)
    def dep():
        """Old thing."""

    @cli.command()
    def nohelp():
        pass

    @cli.command(hidden=True)
    def hid():
        """Secret."""

    result = CliRunner().invoke(cli, ["me", "--help"])
    assert result.exit_code == 0
    rows = _see_also_lines(result.output)
    desc = _rows_to_dict(rows)
    assert list(desc) == ["shorth", "derived", "dep", "nohelp", "hid", "me"]
    assert desc["shorth"] == "Short one."
    assert desc["derived"] == derived.get_short_help_str()
    assert desc["derived"] == "Derived text."
    assert "(DEPRECATED)" in desc["dep"]
    assert desc["dep"] == dep.get_short_help_str()
    assert desc["nohelp"] == ""
    assert "  nohelp" in rows
    assert desc["hid"] == "Secret."
    assert desc["me"] == "Me command."


def test_req5_only_immediate_parent_and_exact_lookup():
    """REQ-5; technique: equivalence partitioning"""

    @click.group(context_settings={"token_normalize_func": str.lower})
    def top():
        pass

    @top.command()
    def toplevel():
        """Top level command."""

    @top.group()
    def sub():
        pass

    @sub.command()
    def sib():
        """Sibling."""

    @sub.command(see_also=["toplevel", "sib", "SIB"])
    def x():
        pass

    result = CliRunner().invoke(top, ["sub", "x", "--help"])
    assert result.exit_code == 0
    assert _see_also_lines(result.output) == [
        "  toplevel",
        "  sib       Sibling.",
        "  SIB",
    ]


def test_req5_command_collection_parent_resolves():
    """REQ-5; technique: equivalence partitioning"""

    @click.group()
    def src():
        pass

    @src.command()
    def sib():
        """Sibling help."""

    @src.command(see_also=["sib"])
    def x():
        pass

    cc = click.CommandCollection(sources=[src])
    result = CliRunner().invoke(cc, ["x", "--help"])
    assert result.exit_code == 0
    assert _see_also_lines(result.output) == ["  sib  Sibling help."]


def test_req5_limit_boundary():
    """REQ-5; technique: boundary values"""
    width = 60
    unit = "abcd "
    pattern = unit * 30
    limit = width - 6 - len("sib")  # 51

    for n, full_expected in [(limit, True), (limit + 1, False)]:
        text_help = pattern[:n]
        assert len(text_help) == n and not text_help.endswith(" ")
        grp = click.Group("grp")
        sib = click.Command("sib", help=text_help)
        grp.add_command(sib)
        cmd = click.Command("x", see_also=["sib"])
        gctx = click.Context(grp, info_name="grp")
        out, fmt = _direct_render(cmd, parent_ctx=gctx, width=width)
        assert fmt.width == width
        rows = _see_also_lines(out)
        assert rows == ["  sib  " + sib.get_short_help_str(limit)]
        desc = _rows_to_dict(rows)["sib"]
        if full_expected:
            assert desc == text_help
        else:
            assert desc != text_help

    # limit uses the longest name in see_also
    grp = click.Group("grp")
    sib = click.Command("sib", help=pattern[:60])
    grp.add_command(sib)
    cmd = click.Command("x", see_also=["sib", "longername"])
    gctx = click.Context(grp, info_name="grp")
    out, fmt = _direct_render(cmd, parent_ctx=gctx, width=width)
    desc = _rows_to_dict(_see_also_lines(out))
    assert desc["sib"] == sib.get_short_help_str(width - 6 - len("longername"))
    assert desc["longername"] == ""


# ---------------------------------------------------------------------------
# REQ-6
# ---------------------------------------------------------------------------


def _req6_build(see):
    @click.group()
    def cli():
        """Tool."""

    kw = {} if see is None else {"see_also": see}

    @cli.command(**kw)
    @click.option("--n", type=int, default=1, help="Number.")
    @click.argument("thing")
    def run(n, thing):
        """Run a thing."""
        click.echo(f"{n}:{thing}")
        return f"{n}:{thing}"

    @cli.command()
    def other():
        """Other command."""

    return cli, run


def _random_names(rng):
    letters = "abcdefghijklmnopqrstuvwxyz-"
    count = rng.randint(1, 5)
    names = []
    for _ in range(count):
        length = rng.randint(1, 8)
        names.append("".join(rng.choice(letters) for _ in range(length)))
    return names


def test_req6_property_behaviour_unchanged():
    """REQ-6; technique: property"""
    rng = random.Random(1234)
    runner = CliRunner()
    base_cli, base_run = _req6_build(None)
    base_results = {}
    arg_sets = [
        ["run", "--n", "3", "thing"],
        ["run", "--bogus"],
        ["run"],
        ["--help"],
        ["nosuch"],
        ["run", "--n", "x", "y"],
    ]
    for args in arg_sets:
        r = runner.invoke(base_cli, args)
        base_results[tuple(args)] = (r.output, r.exit_code)
    base_usage = runner.invoke(base_cli, ["run", "--help"]).output.splitlines()[0]
    base_info = base_cli.to_info_dict(click.Context(base_cli, info_name="cli"))
    base_run_info = base_run.to_info_dict(click.Context(base_run, info_name="run"))
    bctx = click.Context(base_cli, info_name="cli")
    base_complete = [(c.value, c.help) for c in base_cli.shell_complete(bctx, "")]
    base_run_complete = [
        c.value
        for c in base_run.shell_complete(click.Context(base_run, parent=bctx, info_name="run"), "--")
    ]

    for _ in range(40):
        names = _random_names(rng)
        cli, run = _req6_build(names)
        for args in arg_sets:
            r = runner.invoke(cli, args)
            assert (r.output, r.exit_code) == base_results[tuple(args)]
        assert runner.invoke(cli, ["run", "--help"]).output.splitlines()[0] == base_usage
        info = cli.to_info_dict(click.Context(cli, info_name="cli"))
        assert info == base_info
        run_info = run.to_info_dict(click.Context(run, info_name="run"))
        assert run_info == base_run_info
        assert "see_also" not in run_info
        ctx = click.Context(cli, info_name="cli")
        assert [(c.value, c.help) for c in cli.shell_complete(ctx, "")] == base_complete
        assert [
            c.value for c in run.shell_complete(click.Context(run, parent=ctx, info_name="run"), "--")
        ] == base_run_complete
        assert run.main(["--n", "2", "t"], standalone_mode=False) == "2:t"


def test_req6_unknown_names_raise_no_error():
    """REQ-6; technique: negative / error cases"""
    cmd = click.Command("x", see_also=["does-not-exist", "nor-this"])
    assert cmd.see_also == ["does-not-exist", "nor-this"]
    result = CliRunner().invoke(cmd, ["--help"])
    assert result.exit_code == 0
    assert result.exception is None
    assert _see_also_lines(result.output) == ["  does-not-exist", "  nor-this"]

    cli, _ = _req6_build(["missing"])
    result = CliRunner().invoke(cli, ["run", "--help"])
    assert result.exit_code == 0
    assert _see_also_lines(result.output) == ["  missing"]


def test_req6_error_messages_and_exit_codes_unchanged():
    """REQ-6; technique: negative / error cases"""
    runner = CliRunner()
    base_cli, _ = _req6_build(None)
    cli, _ = _req6_build(["other", "missing"])
    for args in (["missing"], ["run", "--bogus"], ["run"], ["run", "--n", "abc", "t"]):
        base = runner.invoke(base_cli, args)
        new = runner.invoke(cli, args)
        assert new.exit_code == base.exit_code == 2
        assert new.output == base.output
        assert "See also" not in new.output


# ---------------------------------------------------------------------------
# REQ-7
# ---------------------------------------------------------------------------


def _req7_spec(rng):
    words = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]

    def sentence():
        return " ".join(rng.choice(words) for _ in range(rng.randint(1, 12))) + "."

    return {
        "ghelp": sentence() if rng.random() < 0.8 else None,
        "gepilog": sentence() if rng.random() < 0.5 else None,
        "chelp": sentence() if rng.random() < 0.8 else None,
        "cepilog": sentence() if rng.random() < 0.5 else None,
        "opts": [sentence() if rng.random() < 0.7 else None for _ in range(rng.randint(0, 4))],
    }


def _req7_build(spec, see_kw):
    grp = click.Group("cli", help=spec["ghelp"], epilog=spec["gepilog"], **see_kw)
    params = [click.Option([f"--opt{i}"], help=h) for i, h in enumerate(spec["opts"])]

    def cb(**kwargs):
        click.echo(repr(sorted(kwargs.items())))

    cmd = click.Command(
        "run", callback=cb, params=params, help=spec["chelp"], epilog=spec["cepilog"], **see_kw
    )
    grp.add_command(cmd)
    return grp


def test_req7_property_help_identical_when_unused():
    """REQ-7; technique: property"""
    rng = random.Random(1234)
    runner = CliRunner()
    variants = [
        lambda: {"see_also": None},
        lambda: {"see_also": []},
        lambda: {"see_also": ()},
        lambda: {"see_also": iter([])},
    ]
    for _ in range(40):
        spec = _req7_spec(rng)
        base = _req7_build(spec, {})
        arg_sets = [["--help"], ["run", "--help"], ["run"], ["run", "--opt0", "v"], ["run", "--bad"]]
        expected = {}
        for args in arg_sets:
            r = runner.invoke(base, args)
            expected[tuple(args)] = (r.output, r.exit_code)
        for make in variants:
            grp = _req7_build(spec, make())
            for args in arg_sets:
                r = runner.invoke(grp, args)
                assert (r.output, r.exit_code) == expected[tuple(args)]


def test_req7_boundary_empty_values():
    """REQ-7; technique: boundary values"""
    runner = CliRunner()

    def build(**kw):
        @click.group(**kw)
        def cli():
            """Tool."""

        @cli.command(**kw)
        @click.option("--x", help="X.")
        def run(x):
            """Run."""

        return cli

    base = build()
    base_group_help = runner.invoke(base, ["--help"]).output
    base_cmd_help = runner.invoke(base, ["run", "--help"]).output
    for empty in (None, [], (), iter([]), {}):
        cli = build(see_also=empty)
        assert cli.see_also == []
        g = runner.invoke(cli, ["--help"])
        c = runner.invoke(cli, ["run", "--help"])
        assert g.output == base_group_help
        assert c.output == base_cmd_help
        assert "See also" not in g.output
        assert "See also" not in c.output

    # standalone command with a single-entry list still differs, empty does not
    plain = click.Command("x", help="H.")
    empty = click.Command("x", help="H.", see_also=[])
    assert runner.invoke(empty, ["--help"]).output == runner.invoke(plain, ["--help"]).output
