import inspect
import itertools
import random

import click
import pytest
from click.testing import CliRunner


CONTAINER_MSG = "'examples' must be a list or tuple of examples."


def item_msg(item):
    return (
        f"Invalid example {item!r}: expected a string or a "
        "(command line, description) pair of strings."
    )


def help_of(cmd, args=("--help",)):
    result = CliRunner().invoke(cmd, list(args))
    assert result.exit_code == 0, result.output
    return result.output


def examples_block(output):
    marker = "\nExamples:\n"
    assert output.count(marker) == 1, output
    return output.split(marker, 1)[1]


def ref_description(desc, width):
    f = click.HelpFormatter(width=width)
    with f.indentation():
        with f.indentation():
            f.write_text(inspect.cleandoc(desc))
    return f.getvalue()


def noop():
    pass


def long_cmdline(n):
    s = ("ab " * 200)[:n]
    if s.endswith(" "):
        s = s[:-1] + "c"
    assert len(s) == n
    return s


# ---------------------------------------------------------------- REQ-1


def test_req1_command_class_accepts_examples():
    """REQ-1; technique: equivalence partitioning"""
    cmd = click.Command("x", callback=noop, examples=["a", ("b", "c")])
    assert cmd.examples == [("a", None), ("b", "c")]
    default = click.Command("x", callback=noop)
    assert default.examples == []


def test_req1_group_class_accepts_examples():
    """REQ-1; technique: equivalence partitioning"""
    grp = click.Group("g", examples=["sub --x", ("sub", "Run sub.")])
    assert isinstance(grp, click.Group)
    assert grp.examples == [("sub --x", None), ("sub", "Run sub.")]
    assert click.Group("g").examples == []


def test_req1_decorators_accept_examples():
    """REQ-1; technique: equivalence partitioning"""

    @click.command(examples=["--a"])
    def cmd():
        pass

    @click.group(examples=[("sub", "Run it.")])
    def grp():
        pass

    @grp.command(examples=["--b"])
    def sub():
        pass

    assert cmd.examples == [("--a", None)]
    assert grp.examples == [("sub", "Run it.")]
    assert sub.examples == [("--b", None)]
    out = help_of(grp, ["sub", "--help"])
    assert "  grp sub --b" in out


# ---------------------------------------------------------------- REQ-2


def test_req2_normalization_classes():
    """REQ-2; technique: equivalence partitioning"""
    cmd = click.Command(
        "x",
        examples=["a", ("b", "d"), ["c", "e"], ("f", ""), "  --x  ", ("g", " h ")],
    )
    assert cmd.examples == [
        ("a", None),
        ("b", "d"),
        ("c", "e"),
        ("f", ""),
        ("  --x  ", None),
        ("g", " h "),
    ]
    assert type(cmd.examples) is list
    for item in cmd.examples:
        assert type(item) is tuple
        assert len(item) == 2


def test_req2_empty_one_many():
    """REQ-2; technique: boundary values"""
    assert click.Command("x", examples=None).examples == []
    assert click.Command("x", examples=[]).examples == []
    assert click.Command("x", examples=()).examples == []
    assert click.Command("x", examples=("one",)).examples == [("one", None)]
    many = [f"--n {i}" if i % 2 else (f"--n {i}", f"d{i}") for i in range(50)]
    expected = [
        (f"--n {i}", None) if i % 2 else (f"--n {i}", f"d{i}") for i in range(50)
    ]
    assert click.Command("x", examples=many).examples == expected


def test_req2_always_new_list():
    """REQ-2; technique: boundary values"""
    empty = []
    cmd = click.Command("x", examples=empty)
    assert type(cmd.examples) is list
    assert cmd.examples is not empty
    one = ["a"]
    cmd2 = click.Command("x", examples=one)
    assert cmd2.examples is not one
    assert one == ["a"]
    cmd3 = click.Command("x", examples=("a", ("b", "c")))
    assert type(cmd3.examples) is list
    assert cmd3.examples == [("a", None), ("b", "c")]


def test_req2_order_preserved_for_every_permutation():
    """REQ-2; technique: order / permutation"""
    items = ["a", ("b", "B"), ["c", "C"], ("d", "")]
    norm = {0: ("a", None), 1: ("b", "B"), 2: ("c", "C"), 3: ("d", "")}
    for perm in itertools.permutations(range(4)):
        cmd = click.Command("x", examples=[items[i] for i in perm])
        assert cmd.examples == [norm[i] for i in perm]


# ---------------------------------------------------------------- REQ-3


@pytest.mark.parametrize(
    "value",
    ["--foo", "", b"--foo", {"a": "b"}, {"a"}, 5, 1.5, (x for x in ["a"])],
)
def test_req3_invalid_container_message(value):
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(TypeError) as exc:
        click.Command("x", examples=value)
    assert str(exc.value) == CONTAINER_MSG


@pytest.mark.parametrize(
    "item",
    [
        None,
        3,
        1.5,
        b"x",
        ("a",),
        ("a", "b", "c"),
        ("x", None),
        (None, "x"),
        ["a", 1],
        [],
        (),
        {"a": "b"},
    ],
)
def test_req3_invalid_item_message(item):
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(TypeError) as exc:
        click.Command("x", examples=["ok", item])
    assert str(exc.value) == item_msg(item)


def test_req3_decorator_validates_at_decoration_time():
    """REQ-3; technique: negative / error cases"""
    with pytest.raises(TypeError) as exc:

        @click.command(examples="--foo")
        def a():
            pass

    assert str(exc.value) == CONTAINER_MSG

    with pytest.raises(TypeError) as exc2:

        @click.group(examples=[("x", None)])
        def b():
            pass

    assert str(exc2.value) == item_msg(("x", None))


def test_req3_valid_and_invalid_classes():
    """REQ-3; technique: equivalence partitioning"""
    # valid classes do not raise
    click.Command("x", examples=None)
    click.Command("x", examples=["s"])
    click.Command("x", examples=(("a", "b"),))
    click.Command("x", examples=[["a", "b"]])
    # one representative of each invalid class
    with pytest.raises(TypeError) as e1:
        click.Command("x", examples="s")
    assert str(e1.value) == CONTAINER_MSG
    with pytest.raises(TypeError) as e2:
        click.Command("x", examples=[None])
    assert str(e2.value) == item_msg(None)
    with pytest.raises(TypeError) as e3:
        click.Command("x", examples=[("a", "b", "c")])
    assert str(e3.value) == item_msg(("a", "b", "c"))
    with pytest.raises(TypeError) as e4:
        click.Command("x", examples=[("x", None)])
    assert str(e4.value) == item_msg(("x", None))


def test_req3_first_invalid_item_wins_in_every_order():
    """REQ-3; technique: order / permutation"""
    with pytest.raises(TypeError) as exc:
        click.Command("x", examples=["ok", ("a", None), 3])
    assert str(exc.value) == (
        "Invalid example ('a', None): expected a string or a "
        "(command line, description) pair of strings."
    )
    items = ["ok", 3, None, ("a",)]
    for perm in itertools.permutations(items):
        first_invalid = next(i for i in perm if i != "ok")
        with pytest.raises(TypeError) as exc:
            click.Command("x", examples=list(perm))
        assert str(exc.value) == item_msg(first_invalid)


# ---------------------------------------------------------------- REQ-4


def test_req4_command_section_order():
    """REQ-4; technique: state / sequence"""

    @click.command(epilog="The epilog.", examples=["--name A"])
    @click.option("--name", help="A name.")
    def prog(name):
        """Program help."""

    out = help_of(prog)
    positions = [
        out.index("Usage: prog"),
        out.index("Program help."),
        out.index("Options:"),
        out.index("\nExamples:\n"),
        out.index("  prog --name A"),
        out.index("The epilog."),
    ]
    assert positions == sorted(positions)


def test_req4_group_section_order():
    """REQ-4; technique: state / sequence"""

    @click.group(epilog="Group epilog.", examples=["sub --x"])
    @click.option("--verbose", is_flag=True, help="Be loud.")
    def grp(verbose):
        """Group help."""

    @grp.command()
    def sub():
        """Sub help."""

    out = help_of(grp)
    positions = [
        out.index("Usage: grp"),
        out.index("Group help."),
        out.index("Options:"),
        out.index("Commands:"),
        out.index("\nExamples:\n"),
        out.index("  grp sub --x"),
        out.index("Group epilog."),
    ]
    assert positions == sorted(positions)


def test_req4_format_examples_called_between_options_and_epilog():
    """REQ-4; technique: state / sequence"""
    calls = []

    class Rec(click.Command):
        def format_options(self, ctx, formatter):
            calls.append("options")
            super().format_options(ctx, formatter)

        def format_examples(self, ctx, formatter):
            calls.append("examples")
            super().format_examples(ctx, formatter)

        def format_epilog(self, ctx, formatter):
            calls.append("epilog")
            super().format_epilog(ctx, formatter)

    cmd = Rec("rec", callback=noop, epilog="E.", examples=["a"])
    out1 = help_of(cmd)
    assert calls == ["options", "examples", "epilog"]
    out2 = help_of(cmd)
    assert calls == ["options", "examples", "epilog"] * 2
    assert out1 == out2
    assert cmd.examples == [("a", None)]


@pytest.mark.parametrize("kind", ["plain", "epilog", "group"])
def test_req4_examples_after_options_classes(kind):
    """REQ-4; technique: equivalence partitioning"""
    if kind == "group":
        cmd = click.Group("p", examples=["x"])
        cmd.add_command(click.Command("x", callback=noop))
    elif kind == "epilog":
        cmd = click.Command("p", callback=noop, epilog="EPI", examples=["x"])
    else:
        cmd = click.Command("p", callback=noop, examples=["x"])
    out = help_of(cmd)
    assert out.index("Options:") < out.index("\nExamples:\n")
    if kind == "group":
        assert out.index("Commands:") < out.index("\nExamples:\n")
    if kind == "epilog":
        assert out.index("  p x") < out.index("EPI")


# ---------------------------------------------------------------- REQ-5


def test_req5_empty_examples_identical_help():
    """REQ-5; technique: boundary values"""

    @click.command(examples=[])
    def plain():
        pass

    assert help_of(plain) == (
        "Usage: plain [OPTIONS]\n\nOptions:\n  --help  Show this message and exit.\n"
    )
    base = click.Command("p", callback=noop, help="H.", epilog="E.")
    base_out = help_of(base)
    assert "Examples" not in base_out
    for empty in (None, [], ()):
        cmd = click.Command("p", callback=noop, help="H.", epilog="E.", examples=empty)
        assert help_of(cmd) == base_out


def test_req5_format_examples_writes_nothing_when_empty():
    """REQ-5; technique: boundary values"""
    cmd = click.Command("p", callback=noop, examples=[])
    with click.Context(cmd, info_name="p") as ctx:
        formatter = click.HelpFormatter(width=80)
        formatter.write("x\n")
        cmd.format_examples(ctx, formatter)
        assert formatter.getvalue() == "x\n"


def test_req5_property_unchanged_without_examples():
    """REQ-5; technique: property"""
    rng = random.Random(1234)
    words = ["alpha", "beta", "gamma", "delta", "word", "longerword", "x", "zz"]
    all_names = ["name", "count", "mode", "path", "level", "color", "size"]
    runner = CliRunner()
    for _ in range(100):
        names = rng.sample(all_names, rng.randint(0, 4))
        helps = {
            n: " ".join(rng.choice(words) for _ in range(rng.randint(0, 15)))
            for n in names
        }
        doc = " ".join(rng.choice(words) for _ in range(rng.randint(0, 30))) or None
        epilog = (
            " ".join(rng.choice(words) for _ in range(rng.randint(0, 20))) or None
        )
        is_group = rng.random() < 0.3
        empty = rng.choice([None, [], ()])
        width = rng.randint(50, 120)

        def build(**extra):
            params = [
                click.Option([f"--{n}"], default="d", help=helps[n] or None)
                for n in names
            ]

            def cb(**kw):
                click.echo(repr(sorted(kw.items())))

            if is_group:
                g = click.Group(
                    "prog",
                    params=params,
                    help=doc,
                    epilog=epilog,
                    callback=cb,
                    invoke_without_command=True,
                    **extra,
                )
                g.add_command(
                    click.Command("sub", callback=lambda: click.echo("sub ran"))
                )
                return g
            return click.Command(
                "prog", params=params, help=doc, epilog=epilog, callback=cb, **extra
            )

        base = build()
        new = build(examples=empty)
        assert new.examples == []

        with click.Context(base, info_name="prog", terminal_width=width) as c1:
            b_help, b_usage, b_info = (
                base.get_help(c1),
                base.get_usage(c1),
                base.to_info_dict(c1),
            )
        with click.Context(new, info_name="prog", terminal_width=width) as c2:
            n_help, n_usage, n_info = (
                new.get_help(c2),
                new.get_usage(c2),
                new.to_info_dict(c2),
            )
        assert n_help == b_help
        assert n_usage == b_usage
        assert n_info == b_info

        args = []
        for n in names:
            if rng.random() < 0.5:
                args += [f"--{n}", rng.choice(words)]
        if is_group and rng.random() < 0.5:
            args.append("sub")
        if rng.random() < 0.2:
            args.append("--help")
        r1 = runner.invoke(base, args)
        r2 = runner.invoke(new, args)
        assert r1.output == r2.output
        assert r1.exit_code == r2.exit_code


# ---------------------------------------------------------------- REQ-6


def test_req6_top_level_command_example_output():
    """REQ-6; technique: equivalence partitioning"""

    @click.command(
        examples=[
            "--name Alice",
            ("--name Bob --count 3", "Greet Bob three times."),
        ]
    )
    @click.option("--name", default="World", help="Who to greet.")
    @click.option("--count", default=1, help="Number of greetings.")
    def hello(name, count):
        """Simple greeting program."""
        for _ in range(count):
            click.echo(f"Hello, {name}!")

    assert hello.examples == [
        ("--name Alice", None),
        ("--name Bob --count 3", "Greet Bob three times."),
    ]
    assert help_of(hello) == (
        "Usage: hello [OPTIONS]\n"
        "\n"
        "  Simple greeting program.\n"
        "\n"
        "Options:\n"
        "  --name TEXT      Who to greet.\n"
        "  --count INTEGER  Number of greetings.\n"
        "  --help           Show this message and exit.\n"
        "\n"
        "Examples:\n"
        "  hello --name Alice\n"
        "  hello --name Bob --count 3\n"
        "    Greet Bob three times.\n"
    )


def test_req6_subcommand_uses_full_command_path():
    """REQ-6; technique: equivalence partitioning"""

    @click.group()
    def tool():
        pass

    @tool.command(
        context_settings={"terminal_width": 60},
        epilog="See the manual.",
        examples=[
            (
                "--src a --dst b",
                "Copy every file from the source directory into the destination "
                "directory, overwriting existing files.",
            ),
            "--src /very/long/path/to/the/source/directory --dst /backup/target",
            "",
        ],
    )
    def sync():
        pass

    assert help_of(tool, ["sync", "--help"]) == (
        "Usage: tool sync [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Examples:\n"
        "  tool sync --src a --dst b\n"
        "    Copy every file from the source directory into the\n"
        "    destination directory, overwriting existing files.\n"
        "  tool sync --src /very/long/path/to/the/source/directory --dst /backup/target\n"
        "  tool sync\n"
        "\n"
        "  See the manual.\n"
    )


def test_req6_empty_and_whitespace_command_lines_are_stripped():
    """REQ-6; technique: boundary values"""
    cmd = click.Command(
        "p", callback=noop, examples=["", "   ", "\t\n", "  --a  ", "\t--b c\n", "x"]
    )
    block = examples_block(help_of(cmd))
    assert block == "  p\n  p\n  p\n  p --a\n  p --b c\n  p x\n"


@pytest.mark.parametrize("total", [59, 60, 61, 200])
def test_req6_long_command_lines_never_wrapped(total):
    """REQ-6; technique: boundary values"""
    cmdline = long_cmdline(total - len("  p "))
    cmd = click.Command(
        "p",
        callback=noop,
        context_settings={"terminal_width": 60},
        examples=[cmdline],
    )
    block = examples_block(help_of(cmd))
    assert block == f"  p {cmdline}\n"
    assert len(block.splitlines()[0]) == total


def test_req6_lines_follow_input_order_for_every_permutation():
    """REQ-6; technique: order / permutation"""
    items = ["--one", ("--two", "Second."), "--three"]
    for perm in itertools.permutations(items):
        cmd = click.Command("p", callback=noop, examples=list(perm))
        lines = [
            line
            for line in examples_block(help_of(cmd)).splitlines()
            if line.startswith("  p")
        ]
        expected = [
            "  p " + (i if isinstance(i, str) else i[0]) for i in perm
        ]
        assert lines == expected


# ---------------------------------------------------------------- REQ-7


def test_req7_description_indented_under_command_line():
    """REQ-7; technique: equivalence partitioning"""
    cmd = click.Command(
        "p",
        callback=noop,
        examples=[("--a", "First."), "--b", ("--c", "Third.")],
    )
    block = examples_block(help_of(cmd))
    assert block == "  p --a\n    First.\n  p --b\n  p --c\n    Third.\n"


def test_req7_description_cleaned_with_cleandoc():
    """REQ-7; technique: equivalence partitioning"""
    desc = "\n        Indented first line\n        and second line.\n    "
    cmd = click.Command(
        "p",
        callback=noop,
        context_settings={"terminal_width": 60},
        examples=[("--a", desc)],
    )
    block = examples_block(help_of(cmd))
    assert block == "  p --a\n" + ref_description(desc, 60)
    assert "        Indented" not in block


def test_req7_paragraphs_kept_like_write_text():
    """REQ-7; technique: equivalence partitioning"""
    desc = "First paragraph here.\n\nSecond paragraph follows."
    cmd = click.Command(
        "p",
        callback=noop,
        context_settings={"terminal_width": 60},
        examples=[("--a", desc), "--b"],
    )
    block = examples_block(help_of(cmd))
    assert block == "  p --a\n" + ref_description(desc, 60) + "  p --b\n"
    assert "First paragraph here." in block
    assert "Second paragraph follows." in block


@pytest.mark.parametrize("desc", [None, "", "   ", "\n\t\n  "])
def test_req7_empty_descriptions_produce_no_line(desc):
    """REQ-7; technique: boundary values"""
    cmd = click.Command("p", callback=noop, examples=[("--a", desc) if desc is not None else "--a", "--b"])
    if desc is not None:
        assert cmd.examples[0] == ("--a", desc)
    block = examples_block(help_of(cmd))
    assert block == "  p --a\n  p --b\n"


def test_req7_wrap_at_exact_width_limit():
    """REQ-7; technique: boundary values"""
    on_limit = "x" * 27 + " " + "y" * 28  # 4 + 56 == 60
    past_limit = "x" * 27 + " " + "y" * 29  # 4 + 57 == 61
    one_char = "z"
    cmd = click.Command(
        "p",
        callback=noop,
        context_settings={"terminal_width": 60},
        examples=[("a", on_limit), ("b", past_limit), ("c", one_char)],
    )
    block = examples_block(help_of(cmd))
    assert block == (
        "  p a\n"
        "    " + on_limit + "\n"
        "  p b\n"
        "    " + "x" * 27 + "\n"
        "    " + "y" * 29 + "\n"
        "  p c\n"
        "    z\n"
    )


# ---------------------------------------------------------------- REQ-8


def test_req8_terminal_width_affects_description_wrapping():
    """REQ-8; technique: equivalence partitioning"""
    desc = (
        "Copy every file from the source directory into the destination "
        "directory, overwriting existing files and keeping permissions."
    )
    blocks = {}
    for width in (50, 100):
        cmd = click.Command(
            "p",
            callback=noop,
            context_settings={"terminal_width": width},
            examples=[("--a", desc)],
        )
        block = examples_block(help_of(cmd))
        assert block == "  p --a\n" + ref_description(desc, width)
        for line in block.splitlines()[1:]:
            assert len(line) <= width
        blocks[width] = block
    assert blocks[50] != blocks[100]


def test_req8_max_content_width_respected():
    """REQ-8; technique: equivalence partitioning"""
    desc = " ".join(["wordy"] * 40)
    cmd = click.Command(
        "p",
        callback=noop,
        context_settings={"max_content_width": 60},
        examples=[("--a", desc)],
    )
    with cmd.make_context("p", ["--help"], resilient_parsing=True) as ctx:
        formatter = ctx.make_formatter()
        with formatter.indentation():
            with formatter.indentation():
                formatter.write_text(desc)
        expected = formatter.getvalue()
        text = cmd.get_help(ctx) + "\n"
    assert ("  p --a\n" + expected) in text
    block = examples_block(text)
    for line in block.splitlines()[1:]:
        assert len(line) <= 60


def test_req8_property_same_formatter_wrapping():
    """REQ-8; technique: property"""
    rng = random.Random(1234)
    letters = "abcdefghijklmnopqrstuvwxyz"
    for _ in range(100):
        width = rng.randint(50, 120)
        n_words = rng.randint(1, 60)
        desc = " ".join(
            "".join(rng.choice(letters) for _ in range(rng.randint(1, 12)))
            for _ in range(n_words)
        )
        use_max = rng.random() < 0.3
        cmd = click.Command("p", callback=noop, examples=[("--a", desc)])
        kwargs = (
            {"max_content_width": width} if use_max else {"terminal_width": width}
        )
        with click.Context(cmd, info_name="p", **kwargs) as ctx:
            formatter = ctx.make_formatter()
            with formatter.indentation():
                with formatter.indentation():
                    formatter.write_text(desc)
            expected = formatter.getvalue()
            fwidth = formatter.width
            text = cmd.get_help(ctx) + "\n"
        assert ("  p --a\n" + expected) in text
        for line in examples_block(text).splitlines()[1:]:
            assert len(line) <= fwidth
