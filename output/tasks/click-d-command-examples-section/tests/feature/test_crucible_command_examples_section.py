import re

import click
import pytest
from click.testing import CliRunner


def test_req1_examples_normalized_and_stored():
    src = [
        "{command_path} plain",
        ("{command_path} a", "Desc A."),
        ["{command_path} b", "  keep  spaces  "],
        ("  {command_path} c  ", ""),
        ("{command_path} d", "   \t "),
        ("{command_path} e", None),
    ]
    cmd = click.Command("tool", examples=src)
    assert isinstance(cmd.examples, list)
    assert cmd.examples is not src
    assert cmd.examples == [
        ("{command_path} plain", None),
        ("{command_path} a", "Desc A."),
        ("{command_path} b", "  keep  spaces  "),
        ("  {command_path} c  ", None),
        ("{command_path} d", None),
        ("{command_path} e", None),
    ]
    for entry in cmd.examples:
        assert type(entry) is tuple
        assert len(entry) == 2

    # mutating the input afterwards has no effect
    src.append("later")
    src[0] = "changed"
    assert cmd.examples[0] == ("{command_path} plain", None)
    assert len(cmd.examples) == 6

    # tuple input also accepted
    t = click.Command("t", examples=("x", ("y", "Y.")))
    assert t.examples == [("x", None), ("y", "Y.")]

    # None / empty / default
    assert click.Command("n").examples == []
    assert click.Command("n", examples=None).examples == []
    assert click.Command("n", examples=[]).examples == []
    assert click.Command("n", examples=()).examples == []
    assert isinstance(click.Command("n").examples, list)
    a = click.Command("a")
    b = click.Command("b")
    assert a.examples is not b.examples

    # Group and decorator forwarding
    g = click.Group("g", examples=["{command_path} go"])
    assert g.examples == [("{command_path} go", None)]

    @click.group(examples=[("{command_path} x", "X.")])
    def cli():
        pass

    @cli.command(examples=["{command_path} sub"])
    def sub():
        pass

    @cli.group(examples=[["{command_path} inner", "I."]])
    def inner():
        pass

    @click.command(examples=["{command_path} c"])
    def single():
        pass

    assert cli.examples == [("{command_path} x", "X.")]
    assert sub.examples == [("{command_path} sub", None)]
    assert inner.examples == [("{command_path} inner", "I.")]
    assert single.examples == [("{command_path} c", None)]


def test_req2_invalid_examples_raise():
    def check(bad, exc, msg):
        with pytest.raises(exc) as ei:
            click.Command("x", examples=bad)
        assert str(ei.value) == msg

    check("cli run", TypeError, "'examples' must be a list or tuple, not str.")
    check(5, TypeError, "'examples' must be a list or tuple, not int.")
    check({"a": "b"}, TypeError, "'examples' must be a list or tuple, not dict.")
    check({"a"}, TypeError, "'examples' must be a list or tuple, not set.")

    def bad_entry(i):
        return (
            f"Invalid example at index {i}: expected a string or a"
            " (usage, description) tuple."
        )

    check([("a", "b", "c")], TypeError, bad_entry(0))
    check(["ok", 3], TypeError, bad_entry(1))
    check(["ok", "ok2", ("a",)], TypeError, bad_entry(2))
    check([(3, "desc")], TypeError, bad_entry(0))
    check(["ok", ("a", 3)], TypeError, bad_entry(1))
    check(["ok", None], TypeError, bad_entry(1))
    check([["a", "b", "c"]], TypeError, bad_entry(0))

    check(["   "], ValueError, "Example usage must not be empty.")
    check([""], ValueError, "Example usage must not be empty.")
    check(["ok", ("  ", "desc")], ValueError, "Example usage must not be empty.")
    check([["\t", None]], ValueError, "Example usage must not be empty.")

    # first problem in order is reported
    check(["ok", (" ", "d"), 3], ValueError, "Example usage must not be empty.")
    check(["ok", 3, " "], TypeError, bad_entry(1))

    # via decorator too
    with pytest.raises(TypeError) as ei:

        @click.command(examples="cli run")
        def f():
            pass

    assert str(ei.value) == "'examples' must be a list or tuple, not str."


def test_req3_deduplication():
    cmd = click.Command(
        "x",
        examples=[
            "x",
            ("x", None),
            ("x", "  "),
            ("x", "A"),
            ("y", None),
            ("x", "B"),
            ["x", "A"],
            "x ",
            ("x", ""),
            "y",
        ],
    )
    assert cmd.examples == [
        ("x", None),
        ("x", "A"),
        ("y", None),
        ("x", "B"),
        ("x ", None),
    ]


def test_req4_example_decorator():
    from click import example
    from click.decorators import example as example2

    assert example is example2

    # eager validation
    with pytest.raises(TypeError) as ei:
        example(3)
    assert str(ei.value) == "Example usage must be a string."
    with pytest.raises(TypeError) as ei:
        example(None)
    assert str(ei.value) == "Example usage must be a string."
    with pytest.raises(TypeError) as ei:
        example("x", 3)
    assert str(ei.value) == "Example description must be a string or None."
    with pytest.raises(ValueError) as ei:
        example("   ")
    assert str(ei.value) == "Example usage must not be empty."
    with pytest.raises(ValueError) as ei:
        example("")
    assert str(ei.value) == "Example usage must not be empty."

    # spec example
    @click.command(examples=["{command_path} a"])
    @example("{command_path} b", "B.")
    @example("{command_path} c")
    @example("{command_path} a", "")
    def tool():
        pass

    assert tool.examples == [
        ("{command_path} a", None),
        ("{command_path} b", "B."),
        ("{command_path} c", None),
    ]

    # top-to-bottom source order without examples= keyword, on a group
    @click.group()
    @example("first", "1")
    @example("second")
    @example("third", "  ")
    @example("second", None)
    def grp():
        pass

    assert grp.examples == [("first", "1"), ("second", None), ("third", None)]

    # returns the same function
    def fn():
        pass

    assert example("z")(fn) is fn

    # applied to an existing Command
    @example("{command_path} z", "Z.")
    @click.command(examples=["a"])
    def built():
        pass

    assert isinstance(built, click.Command)
    assert built.examples == [("a", None), ("{command_path} z", "Z.")]
    before = list(built.examples)
    assert example("a")(built) is built
    assert built.examples == before
    assert example("a", "   ")(built) is built
    assert built.examples == before
    assert example("a", "New.")(built) is built
    assert built.examples == before + [("a", "New.")]

    # interleaving with params does not affect params
    @click.command()
    @click.option("--a")
    @example("e1")
    @click.argument("b")
    @example("e2", "Two.")
    @click.option("--c")
    @example("e3")
    def mixed(a, b, c):
        pass

    assert [p.name for p in mixed.params] == ["a", "b", "c"]
    assert mixed.examples == [("e1", None), ("e2", "Two."), ("e3", None)]

    @click.command()
    @click.option("--a")
    @click.argument("b")
    @click.option("--c")
    def plain(a, b, c):
        pass

    assert [p.name for p in plain.params] == ["a", "b", "c"]


def test_req5_req6_examples_section_rendering():
    @click.command(
        epilog="See docs.",
        examples=[
            ("{command_path} --name Ann", "Greet Ann politely."),
            "{command_path} --help",
        ],
    )
    @click.option("--name", help="Who to greet.")
    def hello(name):
        """Say hello."""

    result = CliRunner().invoke(hello, ["--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: hello [OPTIONS]\n"
        "\n"
        "  Say hello.\n"
        "\n"
        "Options:\n"
        "  --name TEXT  Who to greet.\n"
        "  --help       Show this message and exit.\n"
        "\n"
        "Examples:\n"
        "  hello --name Ann\n"
        "    Greet Ann politely.\n"
        "  hello --help\n"
        "\n"
        "  See docs.\n"
    )

    # other help paths
    with click.Context(hello, info_name="hello") as ctx:
        h1 = ctx.get_help()
        h2 = hello.get_help(ctx)
    assert h1 == h2
    assert "Examples:\n  hello --name Ann\n    Greet Ann politely.\n" in h1

    r = CliRunner().invoke(hello, ["--help"], standalone_mode=False)
    assert "Examples:\n  hello --name Ann\n" in r.output

    @click.command(no_args_is_help=True, examples=["{command_path} FILE"])
    @click.argument("f")
    def needs(f):
        pass

    r = CliRunner().invoke(needs, [])
    assert "Examples:\n  needs FILE\n" in r.output

    # group: after Commands, before epilog
    @click.group(epilog="Epi text.", examples=["{command_path} sub"])
    def cli():
        pass

    @cli.command()
    def sub():
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    i_opt = out.index("Options:")
    i_cmd = out.index("Commands:")
    i_ex = out.index("\nExamples:\n  cli sub\n")
    i_epi = out.index("Epi text.")
    assert i_opt < i_cmd < i_ex < i_epi
    assert out.endswith("Examples:\n  cli sub\n\n  Epi text.\n")

    # no output at all when empty
    @click.command()
    def empty():
        pass

    with click.Context(empty) as ctx:
        formatter = ctx.make_formatter()
        empty.format_examples(ctx, formatter)
        assert formatter.getvalue() == ""

    with click.Context(hello) as ctx:
        formatter = ctx.make_formatter()
        formatter.write("x\n")
        hello.format_examples(ctx, formatter)
        assert formatter.getvalue().startswith("x\n\nExamples:\n")


def test_req6_width_and_no_usage_wrap():
    long_usage = "{command_path} " + " ".join(f"--opt{i} value{i}" for i in range(12))

    @click.group(context_settings={"terminal_width": 40})
    def cli():
        pass

    @cli.command(
        examples=[
            (
                "{command_path} /data",
                "Process every file in the current directory and print a summary.",
            )
        ]
    )
    def sync():
        pass

    @cli.command(examples=[long_usage, ("{command_path} x", "Short.")])
    def wide():
        pass

    result = CliRunner().invoke(cli, ["sync", "--help"])
    assert result.output == (
        "Usage: cli sync [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Examples:\n"
        "  cli sync /data\n"
        "    Process every file in the\n"
        "    current directory and print a\n"
        "    summary.\n"
    )

    out = CliRunner().invoke(cli, ["wide", "--help"]).output
    expected_line = "  " + long_usage.replace("{command_path}", "cli wide") + "\n"
    assert expected_line in out
    # no blank line between consecutive examples
    assert expected_line + "  cli wide x\n    Short.\n" in out

    # terminal_width set directly via the command's own context_settings
    @click.command(
        context_settings={"terminal_width": 40},
        examples=[
            (
                "{command_path} /data",
                "Process every file in the current directory and print a summary.",
            )
        ],
    )
    def solo():
        pass

    out = CliRunner().invoke(solo, ["--help"]).output
    assert out.endswith(
        "Examples:\n"
        "  solo /data\n"
        "    Process every file in the\n"
        "    current directory and print a\n"
        "    summary.\n"
    )


def test_req7_command_path_substitution():
    usage = "{command_path} {name} {} {{x}} {0} {command_path}"

    @click.command(examples=[(usage, "Run {command_path} with {name}.")])
    def tool():
        pass

    result = CliRunner().invoke(tool, ["--help"], prog_name="mytool")
    assert result.exit_code == 0
    assert "  mytool {name} {} {{x}} {0} mytool\n" in result.output
    assert "    Run {command_path} with {name}.\n" in result.output

    # raw usage kept
    assert tool.examples == [(usage, "Run {command_path} with {name}.")]
    with click.Context(tool) as ctx:
        info = tool.to_info_dict(ctx)
    assert info["examples"][0]["usage"] == usage

    @click.group()
    def cli():
        pass

    @cli.group()
    def db():
        pass

    @db.command(examples=["{command_path} --all"])
    def migrate():
        pass

    out = CliRunner().invoke(cli, ["db", "migrate", "--help"]).output
    assert "Examples:\n  cli db migrate --all\n" in out
    out = CliRunner().invoke(cli, ["db", "migrate", "--help"], prog_name="app").output
    assert "Examples:\n  app db migrate --all\n" in out
    assert migrate.examples == [("{command_path} --all", None)]


def test_req8_show_examples_context_setting():
    @click.command(examples=["{command_path} go"])
    def cmd():
        pass

    assert click.Context(cmd).show_examples is True
    assert click.Context(cmd, show_examples=False).show_examples is False
    parent = click.Context(cmd, show_examples=False)
    assert click.Context(cmd, parent=parent).show_examples is False
    assert click.Context(cmd, parent=parent, show_examples=True).show_examples is True
    parent_t = click.Context(cmd)
    assert click.Context(cmd, parent=parent_t).show_examples is True

    @click.group(context_settings={"show_examples": False}, examples=["{command_path} run"])
    def cli():
        pass

    @cli.command(examples=["{command_path} --fast"])
    def run():
        pass

    @cli.command(
        context_settings={"show_examples": True}, examples=["{command_path} --on"]
    )
    def shown():
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    assert "Examples:" not in out
    assert not out.endswith("\n\n")
    assert "Examples:" not in CliRunner().invoke(cli, ["run", "--help"]).output
    assert "Examples:\n  cli shown --on\n" in CliRunner().invoke(
        cli, ["shown", "--help"]
    ).output

    @click.command(
        context_settings={"show_examples": False},
        examples=["{command_path} a"],
    )
    def hidden():
        pass

    out = CliRunner().invoke(hidden, ["--help"]).output
    assert out == (
        "Usage: hidden [OPTIONS]\n\nOptions:\n  --help  Show this message and exit.\n"
    )
    # data unaffected
    assert hidden.examples == [("{command_path} a", None)]
    with click.Context(hidden, show_examples=False) as ctx:
        assert hidden.to_info_dict(ctx)["examples"] == [
            {"usage": "{command_path} a", "description": None}
        ]
        formatter = ctx.make_formatter()
        hidden.format_examples(ctx, formatter)
        assert formatter.getvalue() == ""


def test_req9_to_info_dict_examples():
    @click.group(examples=[("{command_path} sub", "Run sub.")])
    def cli():
        pass

    @cli.command(examples=["{command_path} a", ("{command_path} b", "  ")])
    def sub():
        pass

    @cli.command()
    def bare():
        pass

    with click.Context(cli) as ctx:
        info = ctx.to_info_dict()
    cmd_info = info["command"]
    assert cmd_info["examples"] == [{"usage": "{command_path} sub", "description": "Run sub."}]
    assert cmd_info["commands"]["sub"]["examples"] == [
        {"usage": "{command_path} a", "description": None},
        {"usage": "{command_path} b", "description": None},
    ]
    assert cmd_info["commands"]["bare"]["examples"] == []
    for d in cmd_info["commands"]["sub"]["examples"]:
        assert set(d) == {"usage", "description"}
    # existing keys unchanged
    for key in ("name", "params", "help", "epilog", "short_help", "hidden", "deprecated"):
        assert key in cmd_info["commands"]["sub"]
    assert cmd_info["commands"]["sub"]["name"] == "sub"

    @click.command(examples=["{command_path} a"])
    @click.example("{command_path} b", "B.")
    @click.example("{command_path} c")
    @click.example("{command_path} a", "")
    def tool():
        pass

    with click.Context(tool) as ctx:
        assert tool.to_info_dict(ctx)["examples"] == [
            {"usage": "{command_path} a", "description": None},
            {"usage": "{command_path} b", "description": "B."},
            {"usage": "{command_path} c", "description": None},
        ]


def test_req10_existing_behaviour_unchanged():
    def build(**kw):
        @click.group(epilog="Bye.", **kw)
        @click.option("--verbose", is_flag=True, help="Be loud.")
        def cli(verbose):
            """Top level tool."""

        @cli.command(**kw)
        @click.argument("src")
        def sync(src):
            """Sync files. More details here."""

        return cli, sync

    base_cli, base_sync = build()
    none_cli, none_sync = build(examples=None)
    empty_cli, empty_sync = build(examples=[])
    ex_cli, ex_sync = build(examples=[("{command_path} x", "EXAMPLE_DESC")])

    runner = CliRunner()
    for args in (["--help"], ["sync", "--help"], [], ["sync"]):
        base = runner.invoke(base_cli, args).output
        assert runner.invoke(none_cli, args).output == base
        assert runner.invoke(empty_cli, args).output == base

    base_help = runner.invoke(base_cli, ["--help"]).output
    assert "Examples" not in base_help
    assert base_help == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "  Top level tool.\n"
        "\n"
        "Options:\n"
        "  --verbose  Be loud.\n"
        "  --help     Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  sync  Sync files.\n"
        "\n"
        "  Bye.\n"
    )

    # examples don't leak into short help, usage, or commands listing
    ex_help = runner.invoke(ex_cli, ["--help"]).output
    assert ex_help.startswith("Usage: cli [OPTIONS] COMMAND [ARGS]...\n")
    assert "Commands:\n  sync  Sync files.\n" in ex_help
    assert ex_sync.get_short_help_str() == base_sync.get_short_help_str()
    assert "EXAMPLE_DESC" not in ex_sync.get_short_help_str()
    with click.Context(ex_sync, info_name="sync") as ctx:
        assert ex_sync.get_usage(ctx) == "Usage: sync [OPTIONS] SRC"

    # usage errors don't show examples
    err = runner.invoke(ex_cli, ["sync"])
    assert err.exit_code == 2
    assert "EXAMPLE_DESC" not in err.output
    assert "Examples" not in err.output

    # parsing unaffected; resilient parsing works
    res = runner.invoke(ex_cli, ["--verbose", "sync", "a"])
    assert res.exit_code == 0
    ctx = ex_sync.make_context("sync", [], resilient_parsing=True)
    assert ctx.params == {"src": None}

    # shell completion results unchanged
    from click.shell_completion import ShellComplete

    def completions(cli, args, incomplete):
        comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
        return [(c.type, c.value) for c in comp.get_completions(args, incomplete)]

    for args, inc in (([], ""), ([], "-"), ([], "s"), (["sync"], "-")):
        assert completions(ex_cli, args, inc) == completions(base_cli, args, inc)
