import inspect
import re

import pytest

import click
from click.testing import CliRunner


def test_req1_signature_and_forwarding():
    from click.core import CommandCollection

    sig = inspect.signature(click.Command.__init__)
    names = list(sig.parameters)
    assert "examples" in names
    assert sig.parameters["examples"].default is None
    assert names.index("examples") > names.index("deprecated")

    # Omitted is equivalent to None
    assert click.Command("x").examples == []
    assert click.Command("x", examples=None).examples == []

    g = click.Group("g", examples=["g run"])
    assert g.examples == [("g run", None)]

    cc = CommandCollection("cc", sources=[g], examples=[("cc go", "Go.")])
    assert cc.examples == [("cc go", "Go.")]

    @click.command(examples=["tool a", ("tool b", "B")])
    def tool():
        pass

    assert tool.examples == [("tool a", None), ("tool b", "B")]

    @click.group(examples=[("grp x", None)])
    def grp():
        pass

    assert isinstance(grp, click.Group)
    assert grp.examples == [("grp x", None)]


def test_req2_normalisation():
    cmd = click.Command("x", examples=["a", ("b", "B"), ("c", "")])
    assert cmd.examples == [("a", None), ("b", "B"), ("c", None)]
    assert isinstance(cmd.examples, list)
    for item in cmd.examples:
        assert type(item) is tuple and len(item) == 2

    # Empty sequences yield an empty list
    assert click.Command("x", examples=[]).examples == []
    assert click.Command("x", examples=()).examples == []

    # A tuple as the outer sequence still yields a list; order preserved
    cmd2 = click.Command(
        "x", examples=(("z", None), "y", ("x", "X"), ("w", ""))
    )
    assert isinstance(cmd2.examples, list)
    assert cmd2.examples == [("z", None), ("y", None), ("x", "X"), ("w", None)]


@pytest.mark.parametrize(
    "item",
    [
        42,
        ["a", "b"],
        ("a",),
        ("a", "b", "c"),
        (1, "b"),
        ("a", 2),
        None,
        (),
    ],
)
def test_req3_invalid_items_raise_type_error(item):
    expected = (
        f"Invalid example {item!r}: expected a string or a (usage, description) tuple."
    )
    with pytest.raises(TypeError, match="^" + re.escape(expected) + "$"):
        click.Command("x", examples=["ok", item])


def test_req3_valid_items_accepted_and_exact_message():
    # (str, None) is valid
    assert click.Command("x", examples=[("a", None)]).examples == [("a", None)]
    with pytest.raises(TypeError) as excinfo:
        click.Command("x", examples=[42])
    assert str(excinfo.value) == (
        "Invalid example 42: expected a string or a (usage, description) tuple."
    )


def test_req4_format_examples_direct():
    from click.formatting import HelpFormatter

    # Empty examples write nothing
    cmd_empty = click.Command("e")
    ctx = click.Context(cmd_empty, info_name="e")
    f = HelpFormatter(width=60)
    cmd_empty.format_examples(ctx, f)
    assert f.getvalue() == ""

    long_usage = "prog " + " ".join(["--option-number-%d value" % i for i in range(8)])
    assert len(long_usage) > 60
    cmd = click.Command(
        "prog",
        examples=[
            "prog a",
            ("prog b", "   Do B."),
            (long_usage, None),
            ("prog c", ""),
        ],
    )
    ctx = click.Context(cmd, info_name="prog")
    f = HelpFormatter(width=60)
    f.write("X\n")
    cmd.format_examples(ctx, f)
    assert f.getvalue() == (
        "X\n"
        "\n"
        "Examples:\n"
        "  prog a\n"
        "  prog b\n"
        "    Do B.\n"
        "  " + long_usage + "\n"
        "  prog c\n"
    )

    # Respects the current indent of the formatter
    f2 = HelpFormatter(width=60)
    f2.write("X\n")
    f2.indent()
    cmd2 = click.Command("p", examples=[("p run", "Run it.")])
    cmd2.format_examples(click.Context(cmd2, info_name="p"), f2)
    assert f2.getvalue() == "X\n\n  Examples:\n    p run\n      Run it.\n"


def test_req4_description_wrapped_to_width():
    cmd = click.Command(
        "copy",
        examples=[
            (
                "copy src dst",
                "Copy every file from the source directory to the destination,"
                " replacing existing files.",
            )
        ],
        context_settings={"terminal_width": 50},
    )
    ctx = click.Context(cmd, info_name="copy", terminal_width=50)
    assert cmd.get_help(ctx) == (
        "Usage: copy [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Examples:\n"
        "  copy src dst\n"
        "    Copy every file from the source directory to\n"
        "    the destination, replacing existing files."
    )


def test_req5_command_placement_with_epilog_and_group():
    @click.command(
        examples=["hello --count 3", ("hello --name Ann", "Greet Ann once.")],
        epilog="See docs.",
    )
    @click.option("--count", default=1, help="Number of greetings.")
    @click.option("--name", help="Who to greet.")
    def hello(count, name):
        """Say hello."""

    result = CliRunner().invoke(hello, ["--help"], terminal_width=80)
    assert result.exit_code == 0
    assert result.output == (
        "Usage: hello [OPTIONS]\n"
        "\n"
        "  Say hello.\n"
        "\n"
        "Options:\n"
        "  --count INTEGER  Number of greetings.\n"
        "  --name TEXT      Who to greet.\n"
        "  --help           Show this message and exit.\n"
        "\n"
        "Examples:\n"
        "  hello --count 3\n"
        "  hello --name Ann\n"
        "    Greet Ann once.\n"
        "\n"
        "  See docs.\n"
    )

    @click.group(examples=[("cli sync --dry-run", None)])
    def cli():
        """Tool."""

    @cli.command()
    def sync():
        """Sync files."""

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "  Tool.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  sync  Sync files.\n"
        "\n"
        "Examples:\n"
        "  cli sync --dry-run\n"
    )


def test_req6_no_change_without_opt_in():
    expected = (
        "Usage: hello [OPTIONS]\n"
        "\n"
        "  Say hello.\n"
        "\n"
        "Options:\n"
        "  --count INTEGER  Number of greetings.\n"
        "  --help           Show this message and exit.\n"
        "\n"
        "  See docs.\n"
    )

    def make(**kw):
        @click.command("hello", epilog="See docs.", **kw)
        @click.option("--count", default=1, help="Number of greetings.")
        def hello(count):
            """Say hello."""
            click.echo(f"count={count}")

        return hello

    for kw in ({}, {"examples": None}, {"examples": []}, {"examples": ()}):
        cmd = make(**kw)
        result = CliRunner().invoke(cmd, ["--help"], terminal_width=80)
        assert result.output == expected
        ctx = click.Context(cmd, info_name="hello", terminal_width=80)
        assert cmd.get_help(ctx) == expected.rstrip("\n")
        info = cmd.to_info_dict(ctx)
        assert "examples" not in info
        assert info == make().to_info_dict(
            click.Context(make(), info_name="hello", terminal_width=80)
        )

    # Examples never affect usage, short help, or parsing
    plain = make()
    withex = make(examples=["hello --count 2", ("hello", "Default.")])
    pctx = click.Context(plain, info_name="hello")
    wctx = click.Context(withex, info_name="hello")
    assert withex.get_usage(wctx) == plain.get_usage(pctx)
    assert withex.get_short_help_str() == plain.get_short_help_str()
    r = CliRunner().invoke(withex, ["--count", "5"])
    assert r.exit_code == 0
    assert r.output == "count=5\n"


def test_req7_per_command_scope_and_override():
    @click.group(examples=["grp-only-example"])
    def cli():
        pass

    @cli.command(examples=[("sub-only-example", "Sub description text.")])
    def sub():
        pass

    runner = CliRunner()
    group_out = runner.invoke(cli, ["--help"]).output
    assert "grp-only-example" in group_out
    assert "sub-only-example" not in group_out
    assert "Sub description text." not in group_out

    sub_out = runner.invoke(cli, ["sub", "--help"]).output
    assert "sub-only-example" in sub_out
    assert "Sub description text." in sub_out
    assert "grp-only-example" not in sub_out

    calls = []

    class MyCommand(click.Command):
        def format_examples(self, ctx, formatter):
            calls.append(list(self.examples))
            formatter.write("CUSTOM-EXAMPLES\n")

    @click.command(cls=MyCommand, examples=["my run"], epilog="EPI")
    def my():
        pass

    out = runner.invoke(my, ["--help"]).output
    assert "CUSTOM-EXAMPLES" in out
    assert "Examples:" not in out
    assert out.index("--help") < out.index("CUSTOM-EXAMPLES") < out.index("EPI")
    assert calls == [[("my run", None)]]
