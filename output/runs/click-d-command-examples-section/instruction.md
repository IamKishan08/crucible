# Usage examples in command help pages

Command authors often want to show a few ready-to-copy invocations of their command. This feature adds an `examples` parameter to `click.Command` (and therefore to `Group`, `@click.command(...)` and `@click.group(...)`). Each example is either a command line or a pair of a command line and a description. `--help` then shows an "Examples:" section that uses the program name and click's normal help indentation and wrapping.

## Requirements

**REQ-1 — New constructor parameter and attribute.**
`click.Command.__init__` (in `click.core`, exported as `click.Command`) gets a new keyword parameter `examples`, added after `deprecated`. Its type is `Sequence[str | tuple[str, str]] | None` and its default is `None`.
- Because `Group.__init__` forwards extra keyword arguments to `Command`, `click.Group(..., examples=[...])` accepts it too.
- Because the `@click.command(...)`, `@click.group(...)` and `@group.command(...)` decorators forward keyword arguments to the class, they accept it too.
- No new names are exported from the top-level `click` package.

**REQ-2 — Normalized storage.**
The command stores the examples in the public attribute `Command.examples`. The value is always a new `list` of 2-tuples `(command_line, description)`:
- A plain string `s` becomes `(s, None)`.
- A pair given as a `tuple` or `list` of exactly two strings `(c, d)` becomes the tuple `(c, d)`. The description is kept exactly as given, including an empty string.
- The input order is preserved.
- `examples=None` gives `[]`, and so does an empty list or tuple.

**REQ-3 — Validation errors.**
Validation happens in the constructor, so for decorators it happens at decoration time. The constructor raises `TypeError` in these cases:
- If `examples` is a `str`, or is neither `None`, a `list`, nor a `tuple`, the message is exactly:
  `'examples' must be a list or tuple of examples.`
- Otherwise each item is checked in order, and the **first** invalid item raises with the message exactly:
  `Invalid example {item!r}: expected a string or a (command line, description) pair of strings.`
  Here `{item!r}` is the `repr()` of the offending item.
- An item is valid only if it is one of the following:
  - a `str`;
  - a `tuple` or `list` of length exactly 2 whose two elements are both `str`.
- Anything else is invalid. This includes `None`, numbers, 1- or 3-element tuples, and a pair containing a non-string such as `("x", None)`.

**REQ-4 — Section placement.**
`Command` gets a new public method `format_examples(self, ctx: Context, formatter: HelpFormatter) -> None`. `Command.format_help` calls it after `format_options` and before `format_epilog`. The help page order is therefore:
1. usage
2. help text
3. positional arguments
4. options
5. for groups, the "Commands:" section (which is part of `Group.format_options`)
6. **Examples**
7. epilog

**REQ-5 — No section without examples; unchanged behaviour otherwise.**
When `Command.examples` is empty, `format_examples` writes nothing. In that case the help output is byte-for-byte identical to the output before this feature. All other existing behaviour does not change when `examples` is not used, including:
- usage strings;
- `to_info_dict()`, which gets no new key;
- parsing;
- invocation.

**REQ-6 — Section heading and command-line lines.**
When there is at least one example, the section is written with `formatter.section("Examples")`. This produces a blank line, then the heading line `Examples:`, and its contents are indented by one indent step (2 spaces by default).

For each example, in order, one command line is written:
- The line is the current indentation (2 spaces) followed by `ctx.command_path`, a single space, and the example's command line with leading and trailing whitespace removed.
- If the stripped command line is empty, the line is just the indentation plus `ctx.command_path`, with no trailing space.
- `ctx.command_path` is the program name for a top-level command, for example `hello`. For a subcommand it is the full path, for example `tool sync`.
- Command lines are **never wrapped**. A command line longer than the formatter width stays on one line.

**REQ-7 — Descriptions.**
If an example has a description, the description is processed and written right after that example's command line:
- It is passed through `inspect.cleandoc`.
- If the result is non-empty, it is written with `formatter.write_text` inside one additional `formatter.indentation()`. That means it is indented 4 spaces in total by default and wrapped to `formatter.width`, where the width includes the indentation.
- Multiple paragraphs, separated by blank lines, are kept the way `write_text` keeps them.
- A description that is `None`, empty, or whitespace-only produces no line.

No blank lines are written between examples.

**REQ-8 — Width and context settings.**
The section uses the same formatter as the rest of the help page. Settings such as `terminal_width` and `max_content_width` therefore affect the wrapping of descriptions exactly as they affect other help text.

## Examples

```python
import click
from click.testing import CliRunner

@click.command(examples=[
    "--name Alice",
    ("--name Bob --count 3", "Greet Bob three times."),
])
@click.option("--name", default="World", help="Who to greet.")
@click.option("--count", default=1, help="Number of greetings.")
def hello(name, count):
    """Simple greeting program."""
    for _ in range(count):
        click.echo(f"Hello, {name}!")

print(hello.examples)
# [('--name Alice', None), ('--name Bob --count 3', 'Greet Bob three times.')]

print(CliRunner().invoke(hello, ["--help"]).output, end="")
```
Output of the second print:
```
Usage: hello [OPTIONS]

  Simple greeting program.

Options:
  --name TEXT      Who to greet.
  --count INTEGER  Number of greetings.
  --help           Show this message and exit.

Examples:
  hello --name Alice
  hello --name Bob --count 3
    Greet Bob three times.
```

The next example shows a group, a subcommand, wrapping of a long description, a command line that is not wrapped, and an epilog placed after the section:
```python
@click.group()
def tool():
    pass

@tool.command(
    context_settings={"terminal_width": 60},
    epilog="See the manual.",
    examples=[
        ("--src a --dst b",
         "Copy every file from the source directory into the destination "
         "directory, overwriting existing files."),
        "--src /very/long/path/to/the/source/directory --dst /backup/target",
        "",
    ],
)
def sync():
    pass

print(CliRunner().invoke(tool, ["sync", "--help"]).output, end="")
```
Output:
```
Usage: tool sync [OPTIONS]

Options:
  --help  Show this message and exit.

Examples:
  tool sync --src a --dst b
    Copy every file from the source directory into the
    destination directory, overwriting existing files.
  tool sync --src /very/long/path/to/the/source/directory --dst /backup/target
  tool sync

  See the manual.
```

No examples means no section:
```python
@click.command(examples=[])
def plain():
    pass

print(CliRunner().invoke(plain, ["--help"]).output, end="")
```
Output:
```
Usage: plain [OPTIONS]

Options:
  --help  Show this message and exit.
```

Invalid input:
```python
click.Command("x", examples="--foo")
# TypeError: 'examples' must be a list or tuple of examples.

click.Command("x", examples=["ok", ("a", None), 3])
# TypeError: Invalid example ('a', None): expected a string or a (command line, description) pair of strings.
```
