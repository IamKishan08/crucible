# Add declarative `requires` and `excludes` constraints between Click options

Click validates each parameter on its own (type, required, callback). It has no built-in way to express rules *between* options, such as "`--user` needs `--password`" or "`--json` cannot be combined with `--csv`". Today authors hand-write these checks in callbacks. Those checks run in processing order, cannot see parameters processed later, and usually confuse values the user supplied with defaults. This feature adds declarative constraints to `click.Option` in `src/click/core.py`. They are evaluated in `Command.parse_args` once every parameter has been processed and its `ParameterSource` is known. Only values the user actually supplied count: values from the command line or from an environment variable. Values from a default, a `default_map` or a prompt do not count. The constraints also appear in `Option.to_info_dict()` and, when the option opts in, in the help output.

## Requirements

- **REQ-1**: `click.Option.__init__` accepts three new keyword-only arguments: `requires: str | cabc.Sequence[str] | None = None`, `excludes: str | cabc.Sequence[str] | None = None` and `show_constraints: bool = False`. They are stored as the attributes `option.requires`, `option.excludes` and `option.show_constraints`. `requires` and `excludes` are normalized as follows. `None` becomes `()`. A single `str` becomes a one-element tuple, so `requires="password"` is the same as `requires=["password"]`. Any other iterable of strings becomes a `tuple[str, ...]` with duplicates removed, keeping the first occurrence of each name. For example, `excludes=["b", "a", "b"]` is stored as `("b", "a")`. The entries are parameter *names*, meaning the Python identifier stored in `Parameter.name`, such as `"as_csv"`. They are not flags. When `requires` and `excludes` are both empty, the option behaves exactly as it does today, whatever `show_constraints` is set to. The decorator `click.option(...)` must forward these keyword arguments unchanged. Passing these keywords to `click.Argument` / `click.argument` is not supported.
- **REQ-2**: Constructor validation runs after the option's `name` has been computed from its declarations, and checks happen in this order. (a) Any entry of `requires` or `excludes` that is not a `str` raises `TypeError` with the exact message `f"'{kw}' must contain only parameter names (str), got {type(item).__name__}."`, where `kw` is `requires` or `excludes`. `requires` is checked first. (b) If the option's own `name` appears in `requires` or `excludes`, raise `ValueError` with the exact message `f"Option {name!r} cannot require or exclude itself."`. (c) If a name appears in both `requires` and `excludes`, raise `ValueError` with the exact message `f"Option {name!r} cannot both require and exclude {other!r}."`. Here `name` is the option's own name and `other` is the first such conflicting name in `requires` order. Example: `click.Option(["--a"], requires=["a"])` raises `ValueError("Option 'a' cannot require or exclude itself.")`.
- **REQ-3**: A parameter `p` counts as *provided* in a context `ctx` if and only if `ctx.get_parameter_source(p.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Sources `ParameterSource.DEFAULT`, `ParameterSource.DEFAULT_MAP`, `ParameterSource.PROMPT` and `None` all count as *not provided*. Consequences that tests may check:
- An environment variable counts whether it is set through `envvar=` or through `auto_envvar_prefix`.
- A value supplied through `default_map` does not count.
- A bool flag supplied through its secondary form counts as provided. For example, passing `--no-shout` for `--shout/--no-shout` counts.
- A `count=True` or `multiple=True` option given at least once on the command line counts as provided.
- **REQ-4**: Constraints are checked inside `Command.parse_args(ctx, args)`, after every parameter of that command has been processed by `handle_parse_result`. The check also runs after the existing "unexpected extra arguments" check, so that existing error takes precedence. Everything happens before `parse_args` returns, and therefore before any callback is invoked.
- Missing-required errors (`click.MissingParameter`) and type-conversion errors raised during parameter processing take precedence, because they occur first.
- Eager parameters that exit during processing, such as `--help` and `--version`, exit before the check runs. For example, `cli --user --help` prints help and exits 0, even if `--user` requires a missing option.
- Constraints are scoped to a single command. Referenced names resolve only against `command.get_params(ctx)` of the command that owns the option, never against parent or child contexts.
- For a `Group`, its own options' constraints are checked in the group's `parse_args`, before the subcommand is resolved or invoked. An invalid group invocation therefore fails even when a valid subcommand follows.
- In a `chain=True` group, each invoked subcommand checks its own constraints in its own context.
- **REQ-5**: `requires` semantics: when an option `o` is provided and one or more names in `o.requires` refer to parameters that are not provided, raise `click.UsageError(message, ctx)`. Here `ctx` is the context of the command that owns `o`. `message` is exactly `f"Option {D(o)} requires {missing}."`, where `missing` is the display strings (REQ-7) of *all* unprovided required parameters, joined by `", "`, in `o.requires` order. When `o` is not provided, its `requires` list is ignored, even if the parameter it names is provided. Requirements are not transitive. If `a` requires `b` and `b` requires `c`, then providing only `--a` reports only `'--b'` as missing. In standalone mode, Click's usual handling applies: usage and hint are printed, `Error: <message>` is printed, and the exit code is 2. With `standalone_mode=False`, the `UsageError` propagates to the caller. Its `.message` is the exact message above and its `.ctx` is the owning command's context.
- **REQ-6**: `excludes` semantics: when an option `o` is provided and one or more names in `o.excludes` refer to parameters that are also provided, raise `click.UsageError(message, ctx)`, with `ctx` defined as in REQ-5. `message` is exactly `f"Option {D(o)} cannot be used with {conflicts}."`, where `conflicts` is the display strings (REQ-7) of *all* provided excluded parameters, joined by `", "`, in `o.excludes` order. The order in which the user typed the options does not matter. An exclusion declared on only one side still triggers when both options are provided. The message always names the declaring option first.
- **REQ-7**: The display string `D(p)` used in error messages is the parameter's display name wrapped in single quotes. The display name is defined as follows. For an `Option`, it is the first entry of `p.opts`, in declaration order, whose first two characters are identical and non-alphanumeric, such as `--user`. If no entry qualifies, it is `p.opts[0]`. Secondary opts such as `--no-shout` are never used. For `click.option("-u", "--user")` the display name is `--user`. For `click.option("-v")` it is `-v`. For an `Argument`, it is `p.human_readable_name` (for example `SRC` for `click.argument("src")`). Display names always come from the declarations. They are never taken from the token the user typed, and they are unaffected by `Context.token_normalize_func`. For example, with a lower-casing normalizer, typing `--USER` still reports `'--user'`.
- **REQ-8**: Evaluation order and reporting: options are examined in the order returned by `command.get_params(ctx)`, which is declaration order. For each *provided* option, its `requires` rule is checked before its `excludes` rule. Only the first violation found is raised, as a single `UsageError`; later violations are not reported. Consequently, when `--a` excludes `b` and `--b` excludes `a`, and `a` is declared first, providing both raises only `Option '--a' cannot be used with '--b'.`.
- **REQ-9**: Unknown names: on every constraint check, before any violation is evaluated, every option of the command with non-empty `requires` or `excludes` is checked, whether or not it is provided. Options are checked in `get_params` order, with `requires` names before `excludes` names. A name is unknown if it does not equal the `name` of any parameter in `command.get_params(ctx)`. The first unknown name raises `TypeError` with the exact message `f"Option {o.name!r} references unknown parameter {name!r}."`. This is a developer error, not a `UsageError`, so it propagates even in standalone mode. When `ctx.resilient_parsing` is `True` (for example during shell completion), the entire constraint check is skipped, including the unknown-name check, and no error of any kind is raised by it.
- **REQ-10**: Introspection and help:
(a) `Option.to_info_dict()` gains two keys, `"requires"` and `"excludes"`. Each is a `list[str]` of the normalized names (REQ-1) and is `[]` when empty. All existing keys are unchanged.
(b) `click.types.OptionHelpExtra` gains two optional keys, `requires: list[str]` and `excludes: list[str]`. `Option.get_help_extra(ctx)` includes `"requires"` only when `show_constraints` is `True` and `requires` is non-empty, and likewise for `"excludes"`. Each value lists the referenced parameters' display names (REQ-7, *without* quotes), in stored order, resolved against `ctx.command.get_params(ctx)`. A name that cannot be resolved is displayed as the raw name, and help rendering never raises for unknown names. Hidden referenced options are still displayed.
(c) `Option.get_help_record` appends `requires: <names joined by ", ">`, and then `excludes: <names joined by ", ">`, to the bracketed extra items. These come after all existing items (env var, default, range, required) and use the existing `"; "` separator and `  [...]` formatting.
With `show_constraints=False` (the default), help output is byte-for-byte unchanged.

## Public API

- `click.Option.__init__(..., requires: str | collections.abc.Sequence[str] | None = None, excludes: str | collections.abc.Sequence[str] | None = None, show_constraints: bool = False, **attrs)`
- `click.Option.requires: tuple[str, ...]`
- `click.Option.excludes: tuple[str, ...]`
- `click.Option.show_constraints: bool`
- `click.Option.to_info_dict() -> dict now includes 'requires': list[str] and 'excludes': list[str]`
- `click.types.OptionHelpExtra gains optional keys 'requires': list[str] and 'excludes': list[str]`
- `click.Command.parse_args(ctx, args) now validates requires/excludes constraints after all parameters are processed (raises click.UsageError, or TypeError for unknown names)`

## Examples

### requires: env var counts, default_map does not

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-u", "--user", requires=["password"])
@click.option("--password", envvar="APP_PASSWORD")
def cli(user, password):
    click.echo(f"{user}:{password}")

runner = CliRunner()
r = runner.invoke(cli, ["-u", "bob"])
print(r.exit_code)
print(r.output, end="")
r = runner.invoke(cli, ["-u", "bob"], env={"APP_PASSWORD": "s3"})
print(r.exit_code)
print(r.output, end="")
r = runner.invoke(cli, ["-u", "bob"], default_map={"password": "dm"})
print(r.exit_code)
print(r.output.splitlines()[-1])
```

Expected:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Option '--user' requires '--password'.
0
bob:s3
2
Error: Option '--user' requires '--password'.
```

### excludes: de-duplication, ordering, standalone_mode=False, to_info_dict

```python
import click

@click.command()
@click.option("--json", "as_json", is_flag=True, excludes=["as_csv", "as_yaml", "as_csv"])
@click.option("--csv", "as_csv", is_flag=True)
@click.option("--yaml", "as_yaml", is_flag=True)
def cli(as_json, as_csv, as_yaml):
    pass

print(cli.params[0].excludes)
print(cli.params[0].to_info_dict()["excludes"], cli.params[0].to_info_dict()["requires"])
try:
    cli.main(["--yaml", "--json", "--csv"], standalone_mode=False)
except click.UsageError as e:
    print(type(e).__name__, e.message, e.ctx.command is cli)
```

Expected:

```text
('as_csv', 'as_yaml')
['as_csv', 'as_yaml'] []
UsageError Option '--json' cannot be used with '--csv', '--yaml'. True
```

### show_constraints in help output

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--json", "as_json", is_flag=True, excludes="as_csv", show_constraints=True, help="Emit JSON.")
@click.option("--csv", "as_csv", is_flag=True, help="Emit CSV.")
def cli(as_json, as_csv):
    pass

print(CliRunner().invoke(cli, ["--help"]).output, end="")
```

Expected:

```text
Usage: cli [OPTIONS]

Options:
  --json  Emit JSON.  [excludes: --csv]
  --csv   Emit CSV.
  --help  Show this message and exit.
```

## Out of scope

- No constraints on click.Argument (Arguments cannot declare requires/excludes, though Options may reference Arguments by name).
- No cross-command constraints: names never resolve against parent/child/chained contexts.
- No transitive closure of requires, and no automatic symmetric registration of excludes on the other option.
- No value-based conditions (e.g. 'requires X only when value == 3'); only presence matters.
- No changes to help output unless show_constraints=True.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
