# Prefix matching for group subcommands

Command-line tools with long subcommand names are quicker to use when users can type a short, unambiguous abbreviation, for example `cli sta` for `cli status`. This feature adds an opt-in `prefix_matching` flag to `click.Group`. When it is enabled, a subcommand can be invoked by any unambiguous prefix of its name. An exact name always takes precedence, and an ambiguous prefix produces a clear usage error that lists the possible commands. When the flag is not enabled, nothing changes.

## Requirements

**REQ-1: Public API.**
- `click.Group.__init__` (in `click.core`, exported as `click.Group`) accepts a new keyword parameter `prefix_matching: bool = False`.
  - It is placed after `result_callback` and before `**kwargs`.
  - The value is stored on the instance as the public attribute `prefix_matching`.
  - `Group().prefix_matching` is `False`. `Group(prefix_matching=True).prefix_matching` is `True`.
- Because the decorators forward their extra keyword arguments to the class, the flag can also be set through them:
  - `click.group(prefix_matching=True)`
  - `some_group.group(prefix_matching=True)`
  - `click.CommandCollection(prefix_matching=True)`
- No new names are added to the top-level `click` package.
- The flag applies only to the group it is set on. Subgroups do not inherit it: a subgroup has `prefix_matching=False` unless the flag is passed for it explicitly.

**REQ-2: Default behaviour is unchanged.**
- When `prefix_matching` is `False`, which is the default, subcommand resolution behaves exactly as in click 8.5.1. This covers results, error messages, exit codes and `Group.resolve_command` return values.
- For example, with commands `start`, `status` and `stop`, invoking `sta` fails with `NoSuchCommand`. The output contains `Error: No such command 'sta'.` and the exit code is 2.

**REQ-3: Resolution order.** When `prefix_matching` is `True`, `Group.resolve_command(ctx, args)` resolves the first token `token = args[0]` in this order. The first step that finds a command wins.
1. Exact lookup: `self.get_command(ctx, token)`.
2. If step 1 found nothing and `ctx.token_normalize_func` is set: exact lookup of the normalized token. This is existing behaviour.
3. Prefix lookup, described in REQ-4. The *lookup token* used here is the normalized token if `ctx.token_normalize_func` is set, and `token` otherwise.
4. If nothing was found: the existing behaviour for unknown commands. A token that looks like an option is re-parsed as before. Otherwise `NoSuchCommand` is raised with the usual message `No such command '<token>'.` and the usual suggestions, and the exit code is 2.

Consequences of this order:
- An exact name always wins over any prefix match. With commands `st` and `start`, the token `st` invokes `st`.
- A full command name that is also a prefix of another name (for example `stop` vs `stopall`) invokes the exact command and is never reported as ambiguous.

**REQ-4: Candidate set.**
- Prefix lookup is attempted only when the lookup token is non-empty and its first character is alphanumeric (`str.isalnum()`).
  - Tokens such as `--help`, `-x`, `_foo`, or the empty string `""` are never prefix-matched. They go straight to step 4 of REQ-3.
- The candidates are the names returned by `self.list_commands(ctx)` that meet all of these conditions:
  - the name starts with the lookup token (case-sensitive `str.startswith`);
  - `self.get_command(ctx, name)` returns a command that is not `None`;
  - that command is not hidden (`hidden=True` commands are excluded).
- Hidden commands can still be invoked by their exact name. They are never chosen by prefix and never appear in candidate lists.
- For `CommandCollection`, the candidates include commands from its sources, because its `list_commands` includes them.

**REQ-5: Unique prefix.** If there is exactly one candidate, that command is invoked as if its full name had been typed:
- `resolve_command` returns `(full_name, command, args[1:])`.
- `ctx.invoked_subcommand` is the full name.
- The subcommand's context has `info_name` equal to the full name. For example, its usage line reads `Usage: cli status ...` even when `sta` was typed.
- Remaining arguments are passed to the subcommand normally.

**REQ-6: Ambiguous prefix.**
- If there are two or more candidates, a `click.UsageError` is raised. It is a plain `UsageError`, not a `NoSuchCommand`, and its `ctx` is set to the group's context.
- The message is exactly:
  `Ambiguous command '<lookup token>'. Could be: <names>.`
  - `<names>` is the candidate names sorted with Python's `sorted()` and joined by `", "` (comma and space).
  - The quotes around the lookup token are literal single quotes.
  - Example: `Ambiguous command 'st'. Could be: start, status, stop.`
- In standalone mode the process exits with code 2. The output is the group's usage line, the `Try '... --help' for help.` hint, and `Error: <message>`, like other click usage errors.

**REQ-7: Resilient parsing.**
- When `ctx.resilient_parsing` is `True` (for example during shell completion):
  - a unique prefix still resolves as in REQ-5;
  - an ambiguous prefix raises no error, and `resolve_command` returns `(None, None, args[1:])`;
  - no match returns `(None, None, args[1:])`, as before.

**REQ-8: Chain mode and nesting.**
- In a group with `chain=True` and `prefix_matching=True`, every subcommand token in the chain is resolved using REQ-3 to REQ-6. For example, `cli sta sto` invokes `start` and then `stop` when the commands are `start` and `stop`.
- In nested groups, each group applies its own `prefix_matching` setting when resolving its own subcommands.

## Examples

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
def start():
    click.echo("starting")

@cli.command()
def status():
    click.echo("all good")

@cli.command()
def stop():
    click.echo("stopping")

runner = CliRunner()

r = runner.invoke(cli, ["star"])
print(r.exit_code, repr(r.output))
# 0 'starting\n'

r = runner.invoke(cli, ["sto"])
print(r.exit_code, repr(r.output))
# 0 'stopping\n'

r = runner.invoke(cli, ["sta"])
print(r.exit_code)
# 2
print(r.output)
# Usage: cli [OPTIONS] COMMAND [ARGS]...
# Try 'cli --help' for help.
#
# Error: Ambiguous command 'sta'. Could be: start, status.

r = runner.invoke(cli, ["s"])
print(r.output.splitlines()[-1])
# Error: Ambiguous command 's'. Could be: start, status, stop.

r = runner.invoke(cli, ["xyz"])
print(r.exit_code, "Error: No such command 'xyz'." in r.output)
# 2 True
```

An exact name wins over a longer name that it is a prefix of:

```python
@click.group(prefix_matching=True)
def g():
    pass

@g.command("st")
def st_cmd():
    click.echo("exact st")

@g.command("start")
def start_cmd():
    click.echo("start")

print(CliRunner().invoke(g, ["st"]).output)
# exact st
```

The resolved full name is reported:

```python
@click.group(prefix_matching=True)
@click.pass_context
def h(ctx):
    click.echo(f"sub={ctx.invoked_subcommand}")

@h.command()
def deploy():
    click.echo("deploying")

print(CliRunner().invoke(h, ["dep"]).output)
# sub=deploy
# deploying
```

Without the flag, nothing changes:

```python
@click.group()
def plain():
    pass

@plain.command()
def status():
    pass

r = CliRunner().invoke(plain, ["stat"])
print(r.exit_code, "Error: No such command 'stat'." in r.output)
# 2 True
```
