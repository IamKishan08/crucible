# Command aliases for groups

Groups can now declare alternative names for their subcommands. With `Group(command_aliases={"ls": "list"})`, running `cli ls` runs the `list` subcommand. Aliases are not listed as separate commands. They are shown in parentheses next to the real command name in the group's `--help` output. An alias that clashes with a real command name, or that points to a name that is not a registered command, is rejected with an exact error message.

## Requirements

**REQ-1: Constructor parameter and attribute**

- `click.Group.__init__` (in `click.core`, exported as `click.Group`) gains a keyword parameter `command_aliases: collections.abc.Mapping[str, str] | None = None`.
- Each key is an alias. Each value is the name of the subcommand that the alias stands for (its "target").
- The value is stored on the instance as the public attribute `Group.command_aliases`:
  - It is always a new `dict[str, str]`, a copy of the given mapping that keeps its insertion order.
  - When the parameter is `None` or omitted, the attribute is an empty `dict`.
  - Later changes to the original mapping do not affect the group.
- The parameter passes through the existing decorators unchanged, because they forward keyword arguments to the class:
  - `@click.group(command_aliases=...)`
  - `@some_group.group(command_aliases=...)`
  - `click.CommandCollection(..., command_aliases=...)`
- No new names are added to the top-level `click` namespace.
- Keys and values are not type-checked at construction time.

**REQ-2: Alias resolution**

`Group.resolve_command(ctx, args)` resolves the first token, `tok` (which is `args[0]`), by trying these steps in order. It stops at the first step that finds a command.

1. `self.get_command(ctx, tok)`.
2. If `tok` is a key of `command_aliases`: `self.get_command(ctx, command_aliases[tok])`.
3. If `ctx.token_normalize_func` is set, let `norm = ctx.token_normalize_func(tok)`. Try `self.get_command(ctx, norm)`.
4. If `ctx.token_normalize_func` is set and `norm` is a key of `command_aliases`: `self.get_command(ctx, command_aliases[norm])`.

Effects of this lookup:

- Invoking a group with an alias runs the target command exactly as if the target name had been typed. The remaining tokens are passed to the target unchanged.
- This works in normal mode and in `chain=True` mode, where each subcommand token in the chain may be an alias.
- Any number of aliases may point to the same target.
- An alias may point to a hidden command. The alias still resolves.

**REQ-3: The real name is used after resolution**

When a command is found through an alias, everything downstream sees the target's real name, never the alias:

- `resolve_command` returns the target's real name as its first tuple element.
- `ctx.invoked_subcommand` is the real name in non-chain mode.
- The subcommand's context gets the real name as its `info_name`.

For example, `cli ls --help` prints a usage line of `Usage: cli list [OPTIONS]`.

**REQ-4: Aliases are not commands**

The following behave exactly as before:

- `Group.list_commands(ctx)` does not include aliases.
- `Group.get_command(ctx, alias)` returns `None` for an alias that is not itself a registered command name.
- `Group.to_info_dict` is unchanged.
- Shell completion of subcommand names does not offer aliases.

A token that is neither a command nor an alias (nor matches after normalization) behaves exactly as before:

- `NoSuchCommand` is raised, for example `Error: No such command 'frobnicate'.`, exit code 2.
- Suggestions are computed from registered command names only, never from aliases.

**REQ-5: Aliases in help output**

In the "Commands" section of the group's help:

- A visible command that has one or more aliases is listed with first column `<name> (<alias1>, <alias2>, ...)`:
  - The aliases are those whose target equals `<name>`.
  - They appear in the insertion order of `command_aliases`.
  - They are separated by `, ` (comma and space).
  - The list is placed in parentheses after one space.
- Commands without aliases are shown exactly as before.
- Hidden commands are still omitted, together with their aliases.
- The width limit passed to `get_short_help_str` is computed from the lengths of these first-column strings, aliases included.

**REQ-6: Conflicting alias error**

An alias is conflicting when it is equal to a name in `self.list_commands(ctx)`. It is rejected with `ValueError` and this exact message:

`Alias '<alias>' conflicts with a registered command of the same name.`

The alias is formatted with Python `repr()`, so `Alias 'ls' conflicts with a registered command of the same name.` is the result for the alias `ls`.

**REQ-7: Dangling alias error**

An alias is dangling when its target is not in `self.list_commands(ctx)`. It is rejected with `ValueError` and this exact message:

`Alias '<alias>' points to '<target>', which is not a registered command.`

Both names are formatted with `repr()`. This rule also covers:

- an alias whose target is another alias, and
- an alias pointing to itself when no command of that name exists.

**REQ-8: When validation happens, and precedence**

Validation runs at the very beginning of `Group.parse_args(ctx, args)`. It runs on every call, before any other processing:

- before the `no_args_is_help` check,
- before `--help` is handled,
- before command resolution, and
- regardless of `ctx.resilient_parsing`.

Validation order:

- Aliases are checked in the insertion order of `command_aliases`.
- For each alias, the conflict rule (REQ-6) is checked before the dangling rule (REQ-7).
- The first violation found is raised and no further checks run.
- If an alias is both conflicting and dangling, the conflict message is reported.

Other timing rules:

- Constructing the group never raises for invalid aliases. Commands may be registered after construction.
- A nested group's aliases are only validated when that nested group itself parses arguments.

Because the error is a `ValueError` and not a `ClickException`:

- It is not turned into an `Error:` usage message.
- With `CliRunner.invoke` the result has `exit_code == 1` and `result.exception` is that `ValueError`.
- With `standalone_mode=False` the `ValueError` propagates to the caller.

An empty `command_aliases` never raises.

**REQ-9: Behaviour without the feature is unchanged**

When `command_aliases` is omitted, `None`, or empty, every existing behaviour stays exactly as it is today. This covers:

- parsing, resolution, help output, error messages, completion, and `to_info_dict`.

## Examples

```python
import click
from click.testing import CliRunner

@click.group(command_aliases={"ls": "list", "rm": "remove", "l": "list"})
def cli():
    """Manage items."""

@cli.command("list")
def list_():
    """List all items."""
    click.echo("listing")

@cli.command()
@click.argument("name")
def remove(name):
    """Remove an item."""
    click.echo(f"removing {name}")

r = CliRunner()
print(r.invoke(cli, ["ls"]).output, end="")         # listing
print(r.invoke(cli, ["rm", "foo"]).output, end="")  # removing foo
print(r.invoke(cli, ["--help"]).output, end="")
```

The `--help` call prints:

```
Usage: cli [OPTIONS] COMMAND [ARGS]...

  Manage items.

Options:
  --help  Show this message and exit.

Commands:
  list (ls, l)  List all items.
  remove (rm)   Remove an item.
```

`r.invoke(cli, ["ls", "--help"]).output` is:

```
Usage: cli list [OPTIONS]

  List all items.

Options:
  --help  Show this message and exit.
```

`cli.list_commands(ctx)` returns `['list', 'remove']`.

A dangling alias:

```python
@click.group(command_aliases={"ls": "lst"})
def bad():
    pass

@bad.command("list")
def list2():
    pass

res = CliRunner().invoke(bad, ["ls"])
print(res.exit_code)          # 1
print(type(res.exception))    # <class 'ValueError'>
print(res.exception)          # Alias 'ls' points to 'lst', which is not a registered command.
```

A conflicting alias, with an ordering example:

```python
@click.group(command_aliases={"list": "remove", "x": "nope"})
def bad2():
    pass

@bad2.command("list")
def l():
    pass

@bad2.command()
def remove():
    pass

print(CliRunner().invoke(bad2, ["--help"]).exception)
# Alias 'list' conflicts with a registered command of the same name.
```

Here `"list"` is checked first because it comes first in insertion order, so its conflict error is reported before the dangling alias `"x"` is considered.
