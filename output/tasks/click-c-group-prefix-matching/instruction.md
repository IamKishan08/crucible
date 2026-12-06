# Add opt-in unambiguous prefix matching for Group subcommands

`click.Group.resolve_command` maps the first remaining command-line token to a subcommand by exact name, optionally retried after `Context.token_normalize_func`. Users of CLIs with long subcommand names (`status`, `configure`, `remote`) often want to type only enough of the name to identify it, as tools like git aliases or Mercurial allow. This feature adds that behaviour to `Group` behind an opt-in flag. With the flag on, the resolved command must be indistinguishable from one invoked by its full name. That means context info names, command paths, `default_map` lookups, auto envvar prefixes, help usage lines and chained invocation all use the canonical command name, not the typed prefix. Shell completion and `resilient_parsing` must never raise. With the flag off (the default), Click behaves exactly as before.

## Requirements

- **REQ-1**: `click.Group.__init__` (in `src/click/core.py`) gains a keyword parameter `prefix_matching: bool = False`, stored unchanged on the instance as the public attribute `prefix_matching`.
- Because `click.group` / `Group.group` forward keyword arguments to the class, `@click.group(prefix_matching=True)` and `@parent.group(prefix_matching=True)` must work.
- `click.CommandCollection` accepts the same keyword via `**kwargs`. Its prefix matching considers every name returned by its `list_commands` (its own commands plus all sources).
- When `prefix_matching` is `False`, all behaviour is byte-for-byte identical to the base commit. This includes error messages, `resolve_command` return values, help output and `to_info_dict()` output.
- Enabling the flag does not change the group's own `--help` output in any way.
- **REQ-2**: When `prefix_matching` is `True`, `Group.resolve_command(ctx, args)` resolves the token `T = args[0]` in this exact order and stops at the first step that yields a command:
(a) `self.get_command(ctx, T)`.
(b) If `ctx.token_normalize_func` is not None, `self.get_command(ctx, ctx.token_normalize_func(T))`. Steps (a) and (b) are the existing exact-match logic, so an exact match always wins over any prefix match.
(c) Prefix matching, as described in REQ-3.

Prefix matching (step c) is skipped entirely, falling through to the existing 'no such command' handling, if either of these holds:
- `T` is the empty string `""`.
- `T` starts with `"-"`.
- **REQ-3**: Candidate collection for prefix matching (step c of REQ-2):
- Let `norm` be `ctx.token_normalize_func` if set, otherwise the identity function.
- Iterate over the names returned by `self.list_commands(ctx)`, de-duplicating repeated names so that each name is considered at most once.
- A name `N` is a candidate if `norm(N).startswith(norm(T))` and `cmd = self.get_command(ctx, N)` is not None and `cmd.hidden` is falsy.
- Hidden commands are never prefix-matched. They remain invocable by their exact name as before.
- Deprecated commands are ordinary candidates.
- Ambiguity is decided by distinct names: two names registered for the same `Command` object are still two candidates.
- Exact-after-normalization precedence: if at least one candidate satisfies `norm(N) == norm(T)`, the candidate set is reduced to only those candidates.
- Exactly one candidate means the token resolves to it (REQ-4). Two or more means an ambiguity error (REQ-6). Zero means the existing no-match handling (REQ-7).
- **REQ-4**: When a prefix resolves uniquely to candidate `N`, `resolve_command` returns `(N, cmd, args[1:])`, where `N` is the full canonical name as returned by `list_commands`, never the typed prefix. Consequently:
- `ctx.invoked_subcommand` of the group context equals the full name.
- The sub-context's `info_name` equals the full name.
- The sub-context's `command_path` ends with the full name (e.g. `cli status`).
- Usage lines in help and errors of the subcommand show the full name (e.g. `cli st --help` prints a first line `Usage: cli status [OPTIONS]`).
- Invoking a deprecated command via a prefix emits exactly the same deprecation output as invoking it by its full name.
- **REQ-5**: Parameter sources of a prefix-resolved subcommand behave exactly as if the full name had been typed.
- `default_map`: given `default_map={"status": {"count": 5}}` passed to the root, invoking `cli sta` gives the `status` command's `--count` the value `5`, and `ctx.get_parameter_source("count")` returns `ParameterSource.DEFAULT_MAP`.
- Auto envvar prefix: with `auto_envvar_prefix="APP"` on the root, the sub-context's `auto_envvar_prefix` is `"APP_STATUS"`. Option `--count` of `status` is therefore read from envvar `APP_STATUS_COUNT` when invoked as `cli sta`, with source `ParameterSource.ENVIRONMENT`.
- Values given on the command line still take precedence as usual.
- **REQ-6**: When two or more candidates remain and `ctx.resilient_parsing` is False, `resolve_command` calls `ctx.fail(...)`. This raises `click.UsageError` whose `ctx` is the group's context.

The message is exactly `Ambiguous command {T!r}. Could be: {names}.`, where:
- `T` is the original token as typed, not normalized, formatted with `repr` like the existing 'No such command' message.
- `names` is the de-duplicated candidate names sorted with Python's `sorted()` (case-sensitive code-point order) and joined with `", "`.

Example message: `Ambiguous command 'st'. Could be: stash, status.`

Behaviour by mode:
- In standalone mode the process exits with code 2 and stderr ends with `Error: Ambiguous command 'st'. Could be: stash, status.` preceded by the group's usage and the `Try '... --help' for help.` hint, as for any UsageError.
- With `standalone_mode=False`, the `UsageError` propagates out of `main()`.
- **REQ-7**: When prefix matching yields zero candidates, or is skipped per REQ-2, behaviour is exactly the base commit's no-match behaviour:
- If not resilient, a token that looks like an option is re-parsed against the group.
- Otherwise `UsageError` is raised with message `No such command {T!r}.` using the original token.

For example, `cli xyz` fails with `Error: No such command 'xyz'.` and `cli ""` fails with `Error: No such command ''.`
- **REQ-8**: Nested and chained groups:
- `prefix_matching` is never inherited. A subgroup of a prefix-matching group resolves its own subcommands by exact name only, unless that subgroup itself was created with `prefix_matching=True`. Given `cli` (prefix matching) containing group `remote` (not prefix matching) containing command `add`, `cli rem add` succeeds and `cli rem ad` fails with `No such command 'ad'.`
- In a group with `chain=True` and `prefix_matching=True`, every chained token is resolved independently against that chain group with the full algorithm of REQ-2/REQ-3. Commands run in command-line order, and an ambiguous token anywhere in the chain raises the REQ-6 error before any subcommand callback runs.
- **REQ-9**: Shell completion and resilient parsing:
- When `ctx.resilient_parsing` is True and the prefix is ambiguous, `resolve_command` must not raise and must not write any output; it returns `(None, None, args[1:])`, exactly as for an unknown command.
- A uniquely matching prefix resolves normally during resilient parsing. Shell completion (`click.shell_completion`) therefore completes the matched command's parameters: for a group with commands `status` (having option `--count`) and `push`, completing incomplete `"--"` after args `["sta"]` yields the same completion values as after args `["status"]`.
- With an ambiguous prefix earlier in the args, completion yields the same values as for an unknown command name in that position.
- `Group.shell_complete`'s own listing of subcommand names is unchanged.
- **REQ-10**: `Group.to_info_dict(ctx)` includes the key `"prefix_matching": True` only when the flag is enabled. When the flag is `False`, the key is absent, so existing info dicts are unchanged. This applies equally to `CommandCollection` and to nested entries under `"commands"`.

## Public API

- `click.Group.__init__(self, name: str | None = None, commands: cabc.MutableMapping[str, Command] | cabc.Sequence[Command] | None = None, invoke_without_command: bool = False, no_args_is_help: bool | None = None, subcommand_metavar: str | None = None, chain: bool = False, result_callback: t.Callable[..., t.Any] | None = None, prefix_matching: bool = False, **kwargs: t.Any) -> None`
- `click.Group.prefix_matching: bool  (public instance attribute, default False)`
- `click.group(..., prefix_matching=True) / Group.group(..., prefix_matching=True)  (forwarded via existing kwargs)`
- `click.CommandCollection(..., prefix_matching=True)  (forwarded via **kwargs to Group)`
- `click.Group.resolve_command(ctx, args) -> tuple[str | None, Command | None, list[str]]  (signature unchanged; behaviour extended when prefix_matching is True)`
- `click.Group.to_info_dict(ctx)  (adds key "prefix_matching": True only when enabled)`

## Examples

### Unique prefix, exact-match precedence, and ambiguity error

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
def status():
    click.echo("status!")

@cli.command()
def stash():
    click.echo("stash!")

@cli.command()
def log():
    click.echo("log!")

@cli.command()
def logs():
    click.echo("logs!")

runner = CliRunner()
print(runner.invoke(cli, ["stat"]).output, end="")
print(runner.invoke(cli, ["log"]).output, end="")
r = runner.invoke(cli, ["st"])
print(r.exit_code)
print(r.output, end="")
```

Expected:

```text
status!
log!
2
Usage: cli [OPTIONS] COMMAND [ARGS]...
Try 'cli --help' for help.

Error: Ambiguous command 'st'. Could be: stash, status.
```

### Canonical name used for info_name, command_path, invoked_subcommand, default_map and help

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
@click.option("--count", default=1)
@click.pass_context
def status(ctx, count):
    click.echo(f"{ctx.info_name}|{ctx.command_path}|{ctx.parent.invoked_subcommand}|{count}")

runner = CliRunner()
print(runner.invoke(cli, ["sta"], default_map={"status": {"count": 5}}).output, end="")
print(runner.invoke(cli, ["sta", "--help"]).output.splitlines()[0])
```

Expected:

```text
status|cli status|status|5
Usage: cli status [OPTIONS]
```

### Chained group and non-inheritance in nested groups

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True, chain=True)
def chained():
    pass

for name in ("push", "pull", "status"):
    chained.command(name)(lambda name=name: click.echo(name))

@click.group(prefix_matching=True)
def cli():
    pass

@cli.group()
def remote():
    pass

@remote.command()
def add():
    click.echo("added")

runner = CliRunner()
print(runner.invoke(chained, ["st", "pul", "pus"]).output, end="")
print(runner.invoke(cli, ["rem", "add"]).output, end="")
r = runner.invoke(cli, ["rem", "ad"])
print(r.exit_code)
print(r.output.splitlines()[-1])
```

Expected:

```text
status
pull
push
added
2
Error: No such command 'ad'.
```

### standalone_mode=False and to_info_dict

```python
import click

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
def status():
    pass

@cli.command()
def stash():
    pass

@click.group()
def plain():
    pass

try:
    cli.main(["s"], prog_name="cli", standalone_mode=False)
except click.UsageError as e:
    print(e.format_message())
    print(e.ctx.command is cli)

with click.Context(cli) as ctx:
    print(cli.to_info_dict(ctx)["prefix_matching"])
with click.Context(plain) as ctx:
    print("prefix_matching" in plain.to_info_dict(ctx))
```

Expected:

```text
Ambiguous command 's'. Could be: stash, status.
True
True
False
```

## Out of scope

- Prefix matching of option names or option values.
- Fuzzy matching, typo correction, or 'did you mean' suggestions.
- A `context_settings` key or `Context` attribute for prefix matching; the flag lives only on the Group.
- Implicit inheritance of `prefix_matching` by subgroups.
- Changing the list of subcommand names offered by shell completion.
- De-duplicating aliases by Command object identity; ambiguity is decided by names.
- Any change to behaviour when `prefix_matching` is False.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
