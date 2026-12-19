# "See also" section for command help pages

Commands often have close relatives that users should know about, such as `status`, `log` and `diff` in a version-control tool. This feature adds a `see_also` parameter to `click.Command` and its subclasses, which names related commands. When the command's `--help` page is rendered, a "See also:" section lists those names. When the command is registered in a group, each name that matches a sibling subcommand is shown with that sibling's short help.

## Requirements

**REQ-1: New constructor parameter and attribute.**
- `click.Command.__init__` (module `click.core`, class exported as `click.Command`) accepts a new keyword parameter `see_also: collections.abc.Iterable[str] | None = None`.
- Because `click.Group` and `click.CommandCollection` forward extra keyword arguments to `Command`, they also accept it.
- The decorators `click.command(...)`, `click.group(...)`, `Group.command(...)` and `Group.group(...)` accept `see_also=` and pass it through to the class.
- The value is stored on the instance as the public attribute `see_also`. This attribute is always a new `list[str]`:
  - It is `[]` when the parameter is `None` or omitted, or when an empty iterable is given.
  - Otherwise it contains the given names in their original order, with later duplicates removed and the first occurrence kept. For example, `see_also=("a", "b", "a")` gives `["a", "b"]`.
  - Entries are stored verbatim. They are not stripped or normalised.

**REQ-2: Validation.** The value is validated in `__init__`. Checks run in this order, and the first failure raises:
1. If `see_also` is a `str`, raise `TypeError` with the message `'see_also' must be a list of command names, not a string.`
2. Entries are then checked one by one, in iteration order. Validation stops at the first offending entry.
   - An entry that is not a `str` raises `TypeError` with the message `'see_also' entries must be strings, got <typename>.` Here `<typename>` is `type(entry).__name__`. For example, `see_also=["a", 3]` gives `'see_also' entries must be strings, got int.`
   - An entry equal to the empty string `""` raises `ValueError` with the message `'see_also' entries must not be empty.`

**REQ-3: New help method and placement.**
- `Command` gains a public method `format_see_also(self, ctx: Context, formatter: HelpFormatter) -> None` that writes the section.
- `Command.format_help` calls the following methods in this order:
  1. `format_usage`
  2. `format_help_text`
  3. `format_arguments`
  4. `format_options`
  5. `format_see_also`
  6. `format_epilog`
- For a `Group`, `format_options` also writes the "Commands:" section. The "See also:" section therefore appears after "Commands:" and before the epilog.

**REQ-4: Section format.**
- When `see_also` is non-empty, `format_see_also` writes the section using `formatter.section("See also")`, so the heading line is `See also:`.
- Inside the section it calls `formatter.write_dl(rows)`, with one row `(name, description)` per entry, in the order of the `see_also` attribute.
- The section has the same layout as the existing "Options:" and "Commands:" sections:
  - Names are indented by 2 spaces.
  - Descriptions are aligned in a column 2 spaces after the longest name.
  - A row with an empty description is just the indented name, with no trailing spaces.
- When `see_also` is empty, nothing at all is written: no heading and no blank line.

**REQ-5: Resolving sibling names.** A name's description is resolved as follows:
1. If `ctx.parent` is not `None` and `ctx.parent.command` is an instance of `click.Group`, look the name up with `ctx.parent.command.get_command(ctx.parent, name)`.
   - The lookup is exact. `token_normalize_func` is not applied.
   - If the lookup returns a command, the description is that command's `get_short_help_str(limit)`. Here `limit = formatter.width - 6 - max(len(n) for n in see_also)`, the same rule used for the "Commands:" listing.
   - Because `get_short_help_str` is used, the description:
     - uses `short_help` if set, and otherwise is derived from `help`;
     - includes the `(DEPRECATED)` label for deprecated siblings;
     - is empty for a sibling with no help.
   - Hidden siblings are still resolved and shown.
   - A name equal to the command's own name resolves to the command itself.
2. In all other cases the description is the empty string:
   - the lookup returns `None`;
   - there is no parent context;
   - the parent command is not a `Group`.

   Such names are still listed, as name-only rows.
3. Only the immediate parent group is consulted. Grandparent groups are never searched.

**REQ-6: Help output only.**
- `see_also` affects only help rendering.
- It does not change parsing, invocation, exit codes, usage lines, error messages, shell completion, or the "Commands:" listing of the parent group.
- `Command.to_info_dict` is unchanged and does not gain a `see_also` key.
- Names in `see_also` do not need to exist. No error is raised for unknown names, either at construction or at render time.

**REQ-7: No change when unused.** When `see_also` is not given, or is empty, the help output and all other behaviour of every command and group stays byte-for-byte identical to the current behaviour.

## Examples

Example 1: a subcommand in a group.

```python
import click
from click.testing import CliRunner

@click.group()
def cli():
    """Version control tool."""

@cli.command(see_also=["log", "push", "docs", "log"])
def status():
    """Show the working tree status."""

@cli.command()
def log():
    """Show commit logs."""

@cli.command(short_help="Upload local commits.")
def push():
    """Push changes to the remote."""

print(status.see_also)
print(CliRunner().invoke(cli, ["status", "--help"]).output, end="")
```

Expected output:

```
['log', 'push', 'docs']
Usage: cli status [OPTIONS]

  Show the working tree status.

Options:
  --help  Show this message and exit.

See also:
  log   Show commit logs.
  push  Upload local commits.
  docs
```

Example 2: a standalone command has no siblings, so only names are shown.

```python
@click.command(see_also=["git-log", "git-diff"])
def status():
    """Show status."""

print(CliRunner().invoke(status, ["--help"]).output, end="")
```

Expected output:

```
Usage: status [OPTIONS]

  Show status.

Options:
  --help  Show this message and exit.

See also:
  git-log
  git-diff
```

Example 3: the "See also:" section is placed before the epilog. Here `log` is the subcommand from Example 1.

```python
@cli.command(see_also=["log"], epilog="Run with care.")
def reset():
    """Reset state."""
```

Running `cli reset --help` ends with:

```
Options:
  --help  Show this message and exit.

See also:
  log  Show commit logs.

  Run with care.
```

Example 4: validation errors.

```python
click.Command("x", see_also="log")
# TypeError: 'see_also' must be a list of command names, not a string.
click.Command("x", see_also=["log", 3])
# TypeError: 'see_also' entries must be strings, got int.
click.Command("x", see_also=["log", ""])
# ValueError: 'see_also' entries must not be empty.
```
