# Add an Examples section to command help output

Click's generated help shows usage, help text, options, subcommands and an epilog, but it has no structured place for example invocations. Authors currently cram examples into the epilog by hand, which breaks wrapping, ignores the real command path when a command is nested in a group or run under a different `prog_name`, and does not show up in `to_info_dict()`. This feature adds first-class examples to `click.Command` (and therefore `click.Group`). They are stored in normalized form, can be declared through the constructor, through `@click.command` / `@click.group`, or through a new `@click.example` decorator. They render in a dedicated help section that respects the help formatter's width and indentation, can expand the live command path, can be switched off through an inheritable context setting, and are exposed in `to_info_dict()`. All of this lives in `src/click/core.py` (`Command`, `Context`) and `src/click/decorators.py`.

## Requirements

- **REQ-1**: `click.Command.__init__` gains a new keyword parameter `examples: cabc.Sequence[str | tuple[str, str | None]] | None = None`, placed after `deprecated`. Because `click.Group` forwards `**kwargs` to `Command`, it is accepted by `Group(...)` too, and therefore by `@click.command(...)`, `@click.group(...)`, `Group.command(...)` and `Group.group(...)`. The value is normalized and stored on the public attribute `Command.examples`, which is always a new `list` of `(usage, description)` tuples. `usage` is a `str` and `description` is a `str` or `None`. Normalization rules: (a) `None` or an empty sequence gives `[]`. (b) A plain `str` entry `s` becomes `(s, None)`. (c) A `tuple` or `list` entry of exactly 2 elements becomes `(usage, description)`. (d) A `description` that is `""` or contains only whitespace is stored as `None`. Other descriptions and all usages are stored unchanged, with no stripping, dedenting or placeholder substitution. Mutating the sequence that was passed in afterwards must not affect `Command.examples`.
- **REQ-2**: Invalid `examples` values raise at construction time. (a) If `examples` is not `None` and is not a `list` or `tuple`, raise `TypeError` with exactly `"'examples' must be a list or tuple, not {type_name}."`, where `{type_name}` is `type(examples).__name__`. This includes a bare `str`, for example `"'examples' must be a list or tuple, not str."`. (b) An entry is invalid if it is not a `str` and is not a `tuple`/`list` of length 2 whose first element is a `str` and whose second element is a `str` or `None`. For an invalid entry, raise `TypeError` with exactly `"Invalid example at index {i}: expected a string or a (usage, description) tuple."`, where `{i}` is the 0-based index of the first invalid entry in the passed sequence. (c) If an entry's usage is `""` or whitespace-only, raise `ValueError` with exactly `"Example usage must not be empty."`. Entries are checked in order, and the first problem found is the one reported.
- **REQ-3**: After normalization, `Command.examples` contains no duplicates. Two examples are duplicates when their normalized `(usage, description)` tuples are equal. Only the first occurrence is kept and the relative order of the remaining entries is preserved. Because rule REQ-1(d) runs first, `"x"`, `("x", None)` and `("x", "  ")` are all duplicates of each other. `("x", "A")` and `("x", "B")` are not duplicates. The same de-duplication applies to the merged list described in REQ-4.
- **REQ-4**: Add a new decorator `click.example(usage: str, description: str | None = None)`, defined in `src/click/decorators.py` and exported from the top-level `click` package (`from click import example`). It validates eagerly when called: if `usage` is not a `str`, raise `TypeError("Example usage must be a string.")`. If `description` is neither a `str` nor `None`, raise `TypeError("Example description must be a string or None.")`. If `usage` is empty or whitespace-only, raise `ValueError("Example usage must not be empty.")`. Ordering when stacked on a function under `@click.command` / `@click.group`: the resulting command's examples are the entries of the decorator's `examples=` keyword (if any) first, followed by the `@click.example` entries in top-to-bottom source order. The merged list is then normalized and de-duplicated per REQ-1 and REQ-3, keeping the first occurrence. Applying `@click.example` to an already-constructed `Command` instance (i.e. placed above `@click.command`) appends the normalized entry to the end of that command's `examples`, unless an equal entry is already present. In that case `examples` is left unchanged. The decorator returns the same object it received (the function or the `Command`). Stacking `@click.example` with `@click.option` / `@click.argument` in any interleaving must not affect parameters or their order.
- **REQ-5**: Add a public method `Command.format_examples(self, ctx: Context, formatter: HelpFormatter) -> None`. `Command.format_help` must call it after `self.format_options(ctx, formatter)` and before `self.format_epilog(ctx, formatter)`. For a `Group`, `format_options` already renders the "Commands:" section, so the "Examples:" section appears after "Commands:" and before the epilog. `format_examples` writes nothing at all, not even a blank line, when `self.examples` is empty or `ctx.show_examples` is `False` (see REQ-8). The section is rendered for every path that uses `format_help`, including `--help`, `no_args_is_help=True`, `Context.get_help()`, `Command.get_help(ctx)` and invocations with `standalone_mode=False`.
- **REQ-6**: Exact rendering rules for `format_examples` when it writes output. It uses `with formatter.section("Examples"):`, which produces a separating blank line when the buffer is non-empty, then the heading `Examples:` at the current indentation, then one indentation level for the body. Inside the section, process each example in `self.examples` order. (1) Write the rendered usage string (see REQ-7) as one line, prefixed by `formatter.current_indent` spaces and followed by `"\n"`. The usage line is never wrapped, even when it is longer than the formatter width. (2) If the description is not `None`, write it inside `with formatter.indentation():` using `formatter.write_text(description)`. It is therefore wrapped to `max(formatter.width - formatter.current_indent, 11)` columns, with every line indented by `formatter.current_indent` spaces. That is 4 spaces with the default `indent_increment=2`. No blank line is written between consecutive examples. Width comes from the formatter produced by `ctx.make_formatter()`, so `terminal_width` and `max_content_width` (including values inherited from a parent context or set via `context_settings`) affect description wrapping exactly as they affect other help text.
- **REQ-7**: When rendering (and only when rendering), every occurrence of the literal substring `{command_path}` in a usage string is replaced with `ctx.command_path`. Examples: `cli sync` for a subcommand `sync` of root group `cli`, and the value of `prog_name` when the root command is run via `main(prog_name=...)`. The replacement uses plain substring replacement, not `str.format`. Any other braces, such as `{}`, `{name}` or `{{`, are left untouched and must not raise. Descriptions are not subject to substitution. `Command.examples` and `to_info_dict()` always keep the raw, unsubstituted usage.
- **REQ-8**: `click.Context.__init__` gains a keyword parameter `show_examples: bool | None = None`, placed after `show_default`, and stores the resolved value in the public attribute `Context.show_examples: bool`. Resolution order: (1) the explicit argument if it is not `None`, (2) otherwise `parent.show_examples` if there is a parent context, (3) otherwise `True`. It can be set through `context_settings={"show_examples": False}` on any command or group. Because of inheritance, setting it on a group also hides the Examples section of all subcommands, unless a subcommand's own `context_settings` sets `show_examples=True`. The setting only affects help rendering and has no effect on `Command.examples` or `to_info_dict()`.
- **REQ-9**: `Command.to_info_dict(ctx)` includes a new key `"examples"`. Its value is a list with one dict per example, in `Command.examples` order. Each dict has exactly the keys `"usage"` (raw usage string, unsubstituted) and `"description"` (the stored `str` or `None`). The value is `[]` when there are no examples. Because `Group.to_info_dict` calls the base implementation and recursively includes subcommands, the key appears for groups and for every nested command entry in `Context.to_info_dict()` output. All existing keys and their values are unchanged.
- **REQ-10**: Existing behaviour is unchanged when the feature is not used. A command or group constructed without `examples` (or with `examples=None` / `[]`) and without `@click.example` produces byte-for-byte the same `--help` output, usage line, `get_short_help_str()` result and shell completion results as before. Examples never contribute to `short_help`, the usage line, the "Commands:" listing of a parent group, or parsing. `resilient_parsing=True` contexts and shell completion must not render or validate examples at parse time.

## Public API

- `click.Command.__init__(..., deprecated: bool | str = False, examples: cabc.Sequence[str | tuple[str, str | None]] | None = None) -> None`
- `click.Command.examples: list[tuple[str, str | None]]`
- `click.Command.format_examples(self, ctx: Context, formatter: HelpFormatter) -> None`
- `click.Context.__init__(..., show_default: bool | None = None, show_examples: bool | None = None) -> None`
- `click.Context.show_examples: bool`
- `click.example(usage: str, description: str | None = None) -> Callable[[T], T]  (exported from click and click.decorators)`
- `click.Command.to_info_dict(ctx) now includes key "examples": list[dict[str, str | None]] with keys "usage" and "description"`

## Examples

### Basic examples section between options and epilog

```python
import click
from click.testing import CliRunner

@click.command(
    epilog="See docs.",
    examples=[("{command_path} --name Ann", "Greet Ann politely."), "{command_path} --help"],
)
@click.option("--name", help="Who to greet.")
def hello(name):
    """Say hello."""

result = CliRunner().invoke(hello, ["--help"])
print(result.output, end="")
```

Expected:

```text
Usage: hello [OPTIONS]

  Say hello.

Options:
  --name TEXT  Who to greet.
  --help       Show this message and exit.

Examples:
  hello --name Ann
    Greet Ann politely.
  hello --help

  See docs.
```

### Nested command path substitution and description wrapping with inherited terminal_width

```python
import click
from click.testing import CliRunner

@click.group(context_settings={"terminal_width": 40})
def cli():
    pass

@cli.command(examples=[("{command_path} /data", "Process every file in the current directory and print a summary.")])
def sync():
    pass

result = CliRunner().invoke(cli, ["sync", "--help"])
print(result.output, end="")
```

Expected:

```text
Usage: cli sync [OPTIONS]

Options:
  --help  Show this message and exit.

Examples:
  cli sync /data
    Process every file in the
    current directory and print a
    summary.
```

### Decorator stacking order, de-duplication, info dict

```python
import click

@click.command(examples=["{command_path} a"])
@click.example("{command_path} b", "B.")
@click.example("{command_path} c")
@click.example("{command_path} a", "")
def tool():
    pass

print(tool.examples)
with click.Context(tool) as ctx:
    print(tool.to_info_dict(ctx)["examples"])
```

Expected:

```text
[('{command_path} a', None), ('{command_path} b', 'B.'), ('{command_path} c', None)]
[{'usage': '{command_path} a', 'description': None}, {'usage': '{command_path} b', 'description': 'B.'}, {'usage': '{command_path} c', 'description': None}]
```

### show_examples inheritance and validation errors

```python
import click
from click.testing import CliRunner

@click.group(context_settings={"show_examples": False}, examples=["{command_path} run"])
def cli():
    pass

@cli.command(examples=["{command_path} --fast"])
def run():
    pass

print("Examples:" in CliRunner().invoke(cli, ["--help"]).output)
print("Examples:" in CliRunner().invoke(cli, ["run", "--help"]).output)

for bad in ("cli run", [("a", "b", "c")], ["ok", 3], ["   "]):
    try:
        click.Command("x", examples=bad)
    except (TypeError, ValueError) as e:
        print(type(e).__name__, e)
```

Expected:

```text
False
False
TypeError 'examples' must be a list or tuple, not str.
TypeError Invalid example at index 0: expected a string or a (usage, description) tuple.
TypeError Invalid example at index 1: expected a string or a (usage, description) tuple.
ValueError Example usage must not be empty.
```

## Out of scope

- No placeholder other than the literal `{command_path}` is substituted; descriptions are never substituted.
- No per-example hidden flag, ordering key, or limit on the number of examples.
- No change to `Context.to_info_dict()` keys for the context itself (only the nested command dicts gain "examples").
- No special handling of newlines embedded in usage strings; usage is written verbatim.
- No styling or colour for the Examples section and no change to `HelpFormatter` itself.
- Examples are not shown in `short_help`, in a parent group's Commands listing, or in usage error messages.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
