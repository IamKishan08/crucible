# Add an `examples` section to command help output

This feature extends Click's help rendering in `click.core.Command`. CLI authors often want to show a few concrete invocations in `--help`, with an optional explanation for each. Today they have to hand-format these inside `help` or `epilog` and fight `\b` markers and wrapping. A first-class `examples` parameter gives a consistently formatted section that wraps to the formatter width. It uses the existing `HelpFormatter` section and indentation machinery, so it looks like the built-in "Options:" and "Commands:" sections. The feature is strictly opt-in: when `examples` is not given, help output is byte-for-byte identical to the current behaviour.

## Requirements

- **REQ-1**: Signature: `click.Command.__init__` accepts a new keyword parameter `examples: cabc.Sequence[str | tuple[str, str | None]] | None = None`, placed after `deprecated`. Because `Group.__init__` and `CommandCollection.__init__` forward `**kwargs` to `Command.__init__`, they accept it too. `@click.command(examples=...)` and `@click.group(examples=...)` accept it too, since decorator attrs are forwarded to the class. Omitting it is equivalent to `examples=None`.
- **REQ-2**: Normalisation: the constructor stores the value as the public attribute `Command.examples`, which is always a `list` of 2-tuples `(usage, description)`, where `usage` is a `str` and `description` is a `str` or `None`. The conversion rules are:
- A plain string item `s` becomes `(s, None)`.
- A tuple item `(u, d)` is stored as `(u, d)`.
- An empty-string description `''` is stored as `None`.
- `examples=None` or an empty sequence yields `[]`.
- Item order is preserved.

Example: `Command('x', examples=['a', ('b', 'B'), ('c', '')]).examples == [('a', None), ('b', 'B'), ('c', None)]`.
- **REQ-3**: Validation: each item must be either a `str`, or a `tuple` of exactly length 2 whose first element is a `str` and whose second element is a `str` or `None`. Any other item makes `Command.__init__` raise `TypeError` with exactly this message: `f"Invalid example {item!r}: expected a string or a (usage, description) tuple."`. This covers ints, lists, 1- or 3-tuples, and tuples with non-str elements. For example, `Command('x', examples=[42])` raises `TypeError('Invalid example 42: expected a string or a (usage, description) tuple.')`.
- **REQ-4**: New method: add `Command.format_examples(self, ctx: Context, formatter: HelpFormatter) -> None`.

When `self.examples` is empty it writes nothing at all.

Otherwise it opens `formatter.section("Examples")`, which emits a blank separating line plus the heading `Examples:` at the current indent, and then indents by `formatter.indent_increment`. For each example, in order:
- (a) It writes the usage string verbatim on its own line, prefixed by `formatter.current_indent` spaces. The usage is NOT wrapped, even if it is longer than the formatter width.
- (b) If the description is not `None`, it applies `inspect.cleandoc` to the description and writes the result inside one additional `formatter.indentation()` level using `formatter.write_text`. The description is therefore wrapped to `formatter.width` with `preserve_paragraphs=True` semantics, and each line is indented by `indent_increment` more than the usage line.

No blank lines are written between consecutive examples.
- **REQ-5**: Placement: `Command.format_help` calls `self.format_examples(ctx, formatter)` after `self.format_options(ctx, formatter)` and before `self.format_epilog(ctx, formatter)`.
- For a `Group`, `format_options` also renders the "Commands:" section, so the "Examples:" section appears after "Commands:".
- If an epilog is present, it is still rendered after the examples, separated by one blank line, exactly as today.
- **REQ-6**: No change without opt-in: when `examples` is `None` or empty, the following are all unchanged from the current release:
- `--help` output and `Context.get_help()` / `Command.get_help()` text
- usage lines
- short help
- `Command.to_info_dict()`

Examples never affect argument parsing, the usage line, or `get_short_help_str`.
- **REQ-7**: Per-command scope: each command renders only its own `examples`.
- A group's examples do not appear in a subcommand's help.
- A subcommand's examples do not appear in the parent group's help.

Subclasses may override `format_examples` to customise rendering, and `format_help` must call it through `self`.

## Public API

- `click.Command.__init__(..., deprecated: bool | str = False, examples: cabc.Sequence[str | tuple[str, str | None]] | None = None) -> None`
- `click.Command.examples: list[tuple[str, str | None]]  (instance attribute, normalised)`
- `click.Command.format_examples(self, ctx: Context, formatter: HelpFormatter) -> None`
- `click.Group / click.CommandCollection accept `examples=` via **kwargs forwarded to Command.__init__`
- `@click.command(..., examples=...) and @click.group(..., examples=...) forward `examples` to the command class`

## Examples

### Command with examples and an epilog

```python
import click
from click.testing import CliRunner

@click.command(
    examples=["hello --count 3", ("hello --name Ann", "Greet Ann once.")],
    epilog="See docs.",
)
@click.option("--count", default=1, help="Number of greetings.")
@click.option("--name", help="Who to greet.")
def hello(count, name):
    """Say hello."""

print(CliRunner().invoke(hello, ["--help"], terminal_width=80).output, end="")
```

Expected:

```text
Usage: hello [OPTIONS]

  Say hello.

Options:
  --count INTEGER  Number of greetings.
  --name TEXT      Who to greet.
  --help           Show this message and exit.

Examples:
  hello --count 3
  hello --name Ann
    Greet Ann once.

  See docs.
```

### Group: Examples section comes after Commands

```python
import click
from click.testing import CliRunner

@click.group(examples=[("cli sync --dry-run", None)])
def cli():
    """Tool."""

@cli.command()
def sync():
    """Sync files."""

print(CliRunner().invoke(cli, ["--help"]).output, end="")
```

Expected:

```text
Usage: cli [OPTIONS] COMMAND [ARGS]...

  Tool.

Options:
  --help  Show this message and exit.

Commands:
  sync  Sync files.

Examples:
  cli sync --dry-run
```

### Description wrapped to the formatter width

```python
import click

cmd = click.Command(
    "copy",
    examples=[("copy src dst", "Copy every file from the source directory to the destination, replacing existing files.")],
    context_settings={"terminal_width": 50},
)
ctx = click.Context(cmd, info_name="copy", terminal_width=50)
print(cmd.get_help(ctx))
```

Expected:

```text
Usage: copy [OPTIONS]

Options:
  --help  Show this message and exit.

Examples:
  copy src dst
    Copy every file from the source directory to
    the destination, replacing existing files.
```

### Invalid example item

```python
import click

try:
    click.Command("x", examples=[42])
except TypeError as e:
    print(e)
```

Expected:

```text
Invalid example 42: expected a string or a (usage, description) tuple.
```

## Out of scope

- Adding examples to `Command.to_info_dict()` output.
- Showing examples in the usage line, short help, or error messages.
- Inheriting or merging examples between parent groups and subcommands.
- Colour or styling of the Examples section.
- Translating the 'Examples' heading beyond what existing gettext usage would naturally provide.
- Wrapping or reformatting the usage string of an example.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
