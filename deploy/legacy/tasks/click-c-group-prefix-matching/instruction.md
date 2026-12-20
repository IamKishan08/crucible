# Add opt-in unambiguous prefix matching for Group subcommands

Click's `Group` resolves subcommands in `Group.resolve_command` by exact name lookup through `get_command`, optionally retrying with `Context.token_normalize_func`. Users of CLIs with long subcommand names (`status`, `checkout`, `install`) often want to type a short unambiguous prefix (`st`, `ch`, `ins`), as tools like Mercurial allow. Today this needs a custom `Group` subclass that overrides `get_command`, which is easy to get subtly wrong (exact-match precedence, ambiguity errors, the name shown in usage/help). This feature adds a first-class opt-in flag on `Group`. When it is enabled and exact lookup fails, the group searches its listed commands for names starting with the typed token. It dispatches to the single match, or fails with a clear usage error listing all matches. Groups that do not opt in behave exactly as before.

## Requirements

- **REQ-1**: `click.Group.__init__` (in `src/click/core.py`) gains a keyword parameter `prefix_matching: bool = False`, stored on the instance as the public attribute `prefix_matching`. It is accepted through `**attrs` by `@click.group(...)`, `Group.group(...)`, and `click.CommandCollection(...)`, so `@click.group(prefix_matching=True)` produces a group whose `.prefix_matching` is `True`. With the default `False`, command resolution, error messages, help output and shell completion are byte-for-byte unchanged from current behaviour.
- **REQ-2**: When `prefix_matching` is `True`, `Group.resolve_command(ctx, args)` first performs the existing exact lookup unchanged. That means `self.get_command(ctx, cmd_name)`, then, if `ctx.token_normalize_func` is set, a retry with the normalized token. Only if both return `None` is prefix matching attempted. An exact match always wins over prefix matching. Example: with commands `stat` and `status`, the token `stat` runs `stat` and is not reported as ambiguous.
- **REQ-3**: Prefix matching collects the candidate names from `self.list_commands(ctx)`. A candidate matches if its name starts with the token. When `ctx.token_normalize_func` is set, the normalized token is used; otherwise the original token is used. Candidate names are compared as returned by `list_commands` and are not normalized. A candidate is skipped if `self.get_command(ctx, name)` returns `None` or returns a command whose `hidden` attribute is `True`. Hidden commands therefore remain invocable by their exact name only. An empty-string token never prefix-matches anything.
- **REQ-4**: If exactly one candidate matches, resolution succeeds with that command. `resolve_command` returns the candidate's full registered name, not the typed prefix, as its first tuple element. The sub-context's `info_name` is therefore the full name. For example, `ctx.info_name == "status"` and `ctx.command_path == "cli status"` when invoked as `cli st`, so usage lines and `--help` output of the subcommand show the full name. The remaining arguments (`args[1:]`) are passed through unchanged.
- **REQ-5**: If two or more candidates match, resolution fails with `click.UsageError`, raised via `ctx.fail(...)` so that `ctx` is attached to the exception. The message is exactly `Ambiguous command {token!r}. Could be: {names}.`. Here `{token!r}` is the repr of the original, un-normalized token as typed. `{names}` is the matching command names sorted alphabetically with `sorted()` and joined with `", "`. Example: `Ambiguous command 'st'. Could be: start, status.` In standalone mode this produces exit code 2 and the standard usage-error output on stderr (usage line, `Try '... --help' for help.` hint, blank line, `Error: ...`). The error is raised even when `ctx.resilient_parsing` is `True`, because an ambiguous token cannot be resolved.
- **REQ-6**: If no candidate matches, behaviour is identical to the existing no-match path. In particular, the existing `Error: No such command 'xyz'.` message (with the original token) is produced, and the existing handling of option-like tokens and of `resilient_parsing` is unchanged.
- **REQ-7**: Prefix matching is a per-group setting and is not inherited. A nested group created with `parent.group()` or added with `add_command` uses only its own `prefix_matching` value. For example, if the outer group has `prefix_matching=True` and an inner group does not, `cli db mig` resolves `db` by prefix only at the outer level, while `mig` must match the inner group's commands exactly. If the outer group does not opt in and the inner group does, `cli database mig` resolves `mig` by prefix but `cli dat mig` fails with `No such command 'dat'.`.
- **REQ-8**: Prefix matching also applies to each subcommand token in chained groups (`chain=True`), since those tokens are resolved through `resolve_command`. For `CommandCollection`, it applies to commands from all sources, because candidates come from `list_commands`. The group's own `--help` output, its `to_info_dict()` output and shell completion results do not change because of this flag.

## Public API

- `click.Group.__init__(self, name: str | None = None, commands: cabc.MutableMapping[str, Command] | cabc.Sequence[Command] | None = None, invoke_without_command: bool = False, no_args_is_help: bool | None = None, subcommand_metavar: str | None = None, chain: bool = False, result_callback: t.Callable[..., t.Any] | None = None, prefix_matching: bool = False, **kwargs: t.Any) -> None`
- `click.Group.prefix_matching: bool  (public instance attribute, default False)`
- `click.group(..., prefix_matching=True) / Group.group(..., prefix_matching=True) / CommandCollection(..., prefix_matching=True) accept the new keyword via existing **attrs/**kwargs forwarding`
- `click.Group.resolve_command(ctx, args) -> tuple[str | None, Command | None, list[str]]  (signature unchanged; behaviour extended when prefix_matching is True)`

## Examples

### Unique prefix runs the full command and shows its full name

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
def status():
    click.echo(f"running {click.get_current_context().command_path}")

@cli.command()
def push():
    click.echo("pushing")

result = CliRunner().invoke(cli, ["st"])
print(result.exit_code)
print(result.output, end="")
```

Expected:

```text
0
running cli status
```

### Ambiguous prefix fails with sorted candidates

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
def status():
    pass

@cli.command()
def start():
    pass

result = CliRunner().invoke(cli, ["st"])
print(result.exit_code)
print(result.output, end="")
```

Expected:

```text
2
Usage: cli [OPTIONS] COMMAND [ARGS]...
Try 'cli --help' for help.

Error: Ambiguous command 'st'. Could be: start, status.
```

### Exact match wins over longer names sharing the prefix

```python
import click
from click.testing import CliRunner

@click.group(prefix_matching=True)
def cli():
    pass

@cli.command()
def stat():
    click.echo("stat")

@cli.command()
def status():
    click.echo("status")

print(CliRunner().invoke(cli, ["stat"]).output, end="")
```

Expected:

```text
stat
```

### Default behaviour unchanged without the flag

```python
import click
from click.testing import CliRunner

@click.group()
def cli():
    pass

@cli.command()
def status():
    pass

result = CliRunner().invoke(cli, ["st"])
print(result.exit_code)
print(result.output.splitlines()[-1])
```

Expected:

```text
2
Error: No such command 'st'.
```

## Out of scope

- No change to `Group.get_command` semantics: it continues to perform exact lookup only, so code that calls it directly is unaffected.
- No prefix matching for options or option names.
- No inheritance of `prefix_matching` to nested groups and no new `Context` or `context_settings` key.
- No changes to help output, `to_info_dict()` output, or shell completion.
- No fuzzy, case-insensitive (beyond what `token_normalize_func` already provides), or 'did you mean' suggestions.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
