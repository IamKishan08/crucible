# Add declarative `requires` and `excludes` constraints to `click.Option`

Click CLIs often have options that only make sense together (`--user` needs `--password`) or that conflict with each other (`--json` vs `--yaml`). Today authors check this by hand inside the command callback or with custom parameter callbacks. Those callbacks are fragile because they depend on processing order and cannot tell an explicitly passed value from a default. This feature adds declarative cross-parameter constraints to `click.Option` in `src/click/core.py`. A constraint only fires when the user actually supplied a value, from the command line or an environment variable. Constraints are checked in `Command.parse_args` once every parameter has been processed, so declaration order and `is_eager` do not matter. Violations raise `click.UsageError`, so in standalone mode they produce the normal Click usage error output with exit code 2.

## Requirements

- **REQ-1**: `click.Option.__init__` accepts two new keyword-only-style keyword arguments, `requires: str | cabc.Sequence[str] | None = None` and `excludes: str | cabc.Sequence[str] | None = None`. Each value names other parameters by their Python parameter name (`Parameter.name`, e.g. `"password"` for `--password`), not by flag. The values are stored on the instance as `option.requires` and `option.excludes`, always as a `tuple[str, ...]`. `None` becomes `()`, a single `str` such as `"password"` becomes `("password",)`, and a list or tuple is converted to a tuple preserving order. Both are passable through the `@click.option(...)` decorator. When neither is given, behaviour is identical to Click 8.5.1. This includes help output, `to_info_dict()` (which must NOT gain new keys), error messages and parameter processing.
- **REQ-2**: A parameter counts as "provided" if and only if `ctx.get_parameter_source(name)` is `click.core.ParameterSource.COMMANDLINE` or `click.core.ParameterSource.ENVIRONMENT` after parsing. Any other source counts as NOT provided: `DEFAULT`, `DEFAULT_MAP`, `PROMPT`, or `None` (e.g. the parameter was not processed). Constraints are evaluated only for options that are themselves provided. If an option with `requires`/`excludes` is not provided, its constraints are ignored entirely.
- **REQ-3**: Requires rule. If option A is provided and a name `n` in `A.requires` refers to a parameter that is not provided, `click.UsageError` is raised with the message `Option '<A>' requires '<N>'.`. Here `<A>` and `<N>` are the display names defined in REQ-5. Example: `Option '--user' requires '--password'.` The error is raised with the current context (`ctx=ctx`). In standalone mode this prints the usage line, the `Try '... --help' for help.` hint, and `Error: <message>`, and exits with code 2.
- **REQ-4**: Excludes rule. If option A is provided and a name `n` in `A.excludes` refers to a parameter that is also provided, `click.UsageError` is raised (with `ctx=ctx`) with the message `Option '<A>' cannot be used together with '<N>'.`. Example: `Option '--json' cannot be used together with '--yaml'.` `excludes` is not automatically symmetric: only options that list a name in their own `excludes` are checked. A name in `requires` or `excludes` equal to the option's own name is ignored.
- **REQ-5**: Display names in messages. For an `Option`, the display name is the first string in its `opts` list (declaration order) that starts with `--`. If there is none, it is `opts[0]`. For example, `@click.option("-u", "--user")` displays as `--user`, and `@click.option("-v")` displays as `-v`. Names in `requires`/`excludes` may also refer to a `click.Argument` of the same command. An Argument's display name is its `human_readable_name` (e.g. `FILE` for `click.argument("file")`). An Argument counts as provided under REQ-2 like any other parameter.
- **REQ-6**: Timing and ordering. Validation happens in `Command.parse_args` after every parameter of the command has been processed via `handle_parse_result`, including all parameter callbacks. It runs before the existing "Got unexpected extra argument(s)" check and before the command callback is invoked. It therefore applies to `click.Group` and subcommands too, each validated against its own context's parameters. Options are checked in the order returned by `self.get_params(ctx)`. For each option, all names in `requires` are checked in order, then all names in `excludes` in order. Only the first violation found is raised. When `ctx.resilient_parsing` is true (e.g. during shell completion), no constraint validation is performed.
- **REQ-7**: Unknown names. During validation (when not `resilient_parsing`), every name in every option's `requires` and `excludes` must match the `name` of some parameter in `self.get_params(ctx)`. This is checked for all options before any requires/excludes rule is evaluated, regardless of whether the options are provided. Otherwise a `ValueError` (not a `UsageError`) is raised with the message `Option '<A>' references unknown parameter '<n>'.`. Here `<A>` is the display name from REQ-5 and `<n>` is the unknown name exactly as given, e.g. `Option '--user' references unknown parameter 'pasword'.`

## Public API

- `click.Option.__init__(..., requires: str | collections.abc.Sequence[str] | None = None, excludes: str | collections.abc.Sequence[str] | None = None, **attrs) -- new keyword arguments, also accepted by click.option(...)`
- `click.Option.requires: tuple[str, ...]  (default ())`
- `click.Option.excludes: tuple[str, ...]  (default ())`
- `click.UsageError message 'Option '<A>' requires '<N>'.' raised from Command.parse_args`
- `click.UsageError message 'Option '<A>' cannot be used together with '<N>'.' raised from Command.parse_args`
- `ValueError message 'Option '<A>' references unknown parameter '<n>'.' raised from Command.parse_args`

## Examples

### requires: missing companion option

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-u", "--user", requires=["password"])
@click.option("--password")
def cli(user, password):
    click.echo(f"{user}:{password}")

r = CliRunner().invoke(cli, ["--user", "alice"])
print(r.exit_code)
print(r.output, end="")
print(CliRunner().invoke(cli, ["-u", "alice", "--password", "s3"]).output, end="")
print(CliRunner().invoke(cli, []).output, end="")
```

Expected:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Option '--user' requires '--password'.
alice:s3
None:None
```

### excludes: two flags passed together; defaults do not count

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--json", "as_json", is_flag=True, excludes="as_yaml")
@click.option("--yaml", "as_yaml", is_flag=True, default=True)
def cli(as_json, as_yaml):
    click.echo(f"json={as_json} yaml={as_yaml}")

r = CliRunner().invoke(cli, ["--json", "--yaml"])
print(r.exit_code)
print(r.output.splitlines()[-1])
print(CliRunner().invoke(cli, ["--json"]).output, end="")
```

Expected:

```text
2
Error: Option '--json' cannot be used together with '--yaml'.
json=True yaml=True
```

### environment variables count as provided

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--user", envvar="APP_USER", requires="password")
@click.option("--password", envvar="APP_PASSWORD")
def cli(user, password):
    click.echo(f"{user}:{password}")

r1 = CliRunner().invoke(cli, [], env={"APP_USER": "bob"})
print(r1.exit_code, r1.output.splitlines()[-1])
r2 = CliRunner().invoke(cli, ["--user", "bob"], env={"APP_PASSWORD": "pw"})
print(r2.exit_code, r2.output, end="")
```

Expected:

```text
2 Error: Option '--user' requires '--password'.
0 bob:pw
```

### unknown parameter name and normalized attributes

```python
import click
from click.testing import CliRunner

opt = click.Option(["--user"], requires="pasword")
print(opt.requires, opt.excludes)

@click.command(params=[opt, click.Option(["--password"])])
def cli(user, password):
    pass

r = CliRunner().invoke(cli, [])
print(type(r.exception).__name__, r.exception)
```

Expected:

```text
('pasword',) ()
ValueError Option '--user' references unknown parameter 'pasword'.
```

## Out of scope

- No changes to help output (no annotations such as '[requires: ...]' in --help).
- No new keys in Option.to_info_dict() or Command.to_info_dict().
- No `requires`/`excludes` support on click.Argument itself (Arguments may only be referenced as targets).
- No automatic symmetry: `excludes` on A does not add a constraint on B.
- No constraints across parent/child contexts (a subcommand option cannot reference a group option).
- No group-level constraint objects (e.g. 'exactly one of', 'at least one of').
- Values from defaults, default_map or prompts never count as provided; no option to change this.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
