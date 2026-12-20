# Option dependencies and conflicts: `requires` and `excludes`

Command line tools often have options that only make sense together, such as `--password` needing `--user`, or options that must never be combined, such as `--token` and `--password`. This feature adds two new keyword arguments to `click.Option`, `requires` and `excludes`, that declare these relationships by parameter name. Click then enforces them while parsing. Only values the user actually gave count: values from the command line, an environment variable, or a prompt. Default values never count. Invalid declarations, including circular `requires` chains, are rejected when the command is created.

## Requirements

**REQ-1: New `Option` keyword arguments and attributes.**

- `click.Option.__init__` (in `click.core`, exported as `click.Option`) accepts two new keyword arguments:
  - `requires: str | collections.abc.Sequence[str] | None = None`
  - `excludes: str | collections.abc.Sequence[str] | None = None`
- Both pass through `@click.option(...)` like any other option attribute.
- Each entry is the parameter *name* of another option of the same command. This is the Python identifier, for example `"user"` for `@click.option("--user")`, or `"dry_run"` for `--dry-run`.
- The values are normalized and stored on the instance as the attributes `Option.requires` and `Option.excludes`:
  - Each attribute is always a `tuple[str, ...]`.
  - `None` becomes `()`.
  - A single string `"x"` becomes `("x",)`.
  - Any other sequence becomes a tuple in the given order, with duplicates removed (the first occurrence is kept).
  - An empty sequence becomes `()`.
- Example: `Option(["--a"], requires=["b", "c", "b"]).requires == ("b", "c")`.
- `Option.to_info_dict()`, help output, and usage output are not changed by this feature.

**REQ-2: Display name of an option.**

- In every message below, an option is shown by its *display name*. This is the first entry of its `opts` list, which is the first option string as declared.
  - For `@click.option("-v", "--verbose")` the display name is `-v`.
  - For `@click.option("--user")` it is `--user`.
- If `opts` is empty, the first entry of `secondary_opts` is used instead.
- When a name is the target of a constraint and several options of the command share that parameter name, the first such option in declaration order provides the display name.

**REQ-3: Definition-time validation of names.**

- Validation runs when a `click.Command` (or any subclass such as `click.Group`) is constructed. This includes construction through `@click.command()` and `@click.group()`.
- The command inspects every `Option` in its `params` in declaration order. The declaration order is the order of `Command.params`. With decorators, this is top-to-bottom.
- For each option, the checks run in the order below. The first failure raises `ValueError` with the exact message shown, where `{opt}` is the option's display name.
  1. For each name in `requires` and then each name in `excludes`, in listed order:
     - If the name equals the option's own name, raise `Option '{opt}' cannot require or exclude itself.`
     - Otherwise, if no `Option` in the command's `params` has that name, raise `Option '{opt}' refers to unknown option '{name}'.` A name that belongs only to an `Argument` counts as unknown.
  2. If a name appears in both `requires` and `excludes`, take the first such name in `requires` order. Raise `Option '{opt}' cannot both require and exclude option '{target}'.`, where `{target}` is that option's display name.
- An `Option` created on its own, without a command, is not validated.

**REQ-4: Definition-time cycle detection for `requires`.**

- This check runs after REQ-3 passes for all options. It detects cycles in the directed graph with an edge from A to B whenever option A lists B in `requires`. `excludes` never contributes edges.
- The search is a depth-first search:
  - Roots are taken in declaration order. Options already fully explored are skipped.
  - From each option, the search follows its `requires` entries in their stored order.
  - The first time an entry points to an option currently on the search stack, a cycle has been found.
- When a cycle is found, `ValueError` is raised with this message:
  `Cycle detected in 'requires': '{o1}' -> '{o2}' -> ... -> '{o1}'.`
  - The listed options are the stack slice from the option that was revisited down to the current option.
  - The revisited option is repeated at the end.
  - All options are shown by display name.
- Examples:
  - `--a` requires `b` and `--b` requires `a` gives `Cycle detected in 'requires': '--a' -> '--b' -> '--a'.`
  - `--a` requires `b`, `--b` requires `c`, and `--c` requires `b` gives `Cycle detected in 'requires': '--b' -> '--c' -> '--b'.`
- Chains without cycles are allowed, for example a requires b and b requires c. Diamonds are also allowed.

**REQ-5: Meaning of "supplied".**

- An option counts as supplied in an invocation only when `ctx.get_parameter_source(name)` is one of the following:
  - `ParameterSource.COMMANDLINE`
  - `ParameterSource.ENVIRONMENT` (an explicit `envvar` or an automatic envvar prefix)
  - `ParameterSource.PROMPT`
- An option does not count as supplied in these cases:
  - Its source is `ParameterSource.DEFAULT` or `ParameterSource.DEFAULT_MAP`.
  - Its source is `None`.
- The option's value is irrelevant.
  - `--no-flag` given on the command line counts as supplied.
  - An option given on the command line with a value equal to its default counts as supplied.
  - An option with a default that the user did not give does not count, even though it has a value.

**REQ-6: `requires` rule.**

- If option A is supplied and lists B in `requires`, but B is not supplied, parsing fails.
- Click raises `click.UsageError` with the exact message `Option '{A}' requires option '{B}'.` (display names).
- In standalone mode this behaves like every click usage error:
  - The usage line and the `Try '... --help' for help.` hint are printed.
  - Then a blank line is printed, followed by `Error: Option '{A}' requires option '{B}'.`
  - The process exits with code 2.
- If A is not supplied, its `requires` list imposes nothing.

**REQ-7: `excludes` rule.**

- If option A is supplied, lists C in `excludes`, and C is also supplied, parsing fails.
- Click raises `click.UsageError` with the exact message `Option '{A}' cannot be used together with option '{C}'.`
- The output format and exit code 2 are the same as in REQ-6.
- `excludes` is only enforced from the declaring option. The message always names the declaring option first.

**REQ-8: When constraints are checked and which violation is reported.**

- The checks run in `Command.parse_args`, after every parameter has been processed. They run before the "Got unexpected extra argument(s)" check.
- Consequences of this placement:
  - Errors raised while processing parameters are reported instead of any constraint violation. Examples are a missing required parameter, an invalid value, and eager options such as `--help` or `--version` that exit early.
  - Unexpected extra arguments are only reported when no constraint is violated.
- When several constraints are violated, only the first is reported, in this order:
  - Options are checked in declaration order.
  - For each option, its `requires` entries are checked first, in stored order.
  - Then its `excludes` entries are checked, in stored order.
- The order in which the user typed the options on the command line never affects which constraints are violated, and never affects which message is reported.
- No checks run when `ctx.resilient_parsing` is `True`, for example during shell completion.
- Each command checks only its own options in its own context. A group and its subcommand are checked independently.

**REQ-9: No change when unused.**

- When no option uses `requires` or `excludes`, parsing, error messages, help output, `to_info_dict()`, and exit codes behave exactly as before.
- No new top-level names are added to the `click` package.

## Examples

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--user", envvar="DEMO_USER", default="admin")
@click.option("--password", requires=["user"])
@click.option("--token", excludes="password")
def cli(user, password, token):
    click.echo("ok")

r = CliRunner()

res = r.invoke(cli, ["--password", "x"])
print(res.exit_code)   # 2
print(res.output)
# Usage: cli [OPTIONS]
# Try 'cli --help' for help.
#
# Error: Option '--password' requires option '--user'.
# (the default "admin" does not count as supplied)

print(r.invoke(cli, ["--password", "x"], env={"DEMO_USER": "bob"}).output)  # ok
print(r.invoke(cli, ["--password", "x", "--user", "bob"]).output)           # ok

res = r.invoke(cli, ["--user", "u", "--token", "t", "--password", "p"])
print(res.exit_code)   # 2
print(res.output.splitlines()[-1])
# Error: Option '--token' cannot be used together with option '--password'.

print(cli.params[2].excludes)  # ('password',)
```

Definition-time errors:

```python
import click

click.Command("c", params=[
    click.Option(["--a"], requires=["b"]),
    click.Option(["--b"], requires=["a"]),
])
# ValueError: Cycle detected in 'requires': '--a' -> '--b' -> '--a'.

click.Command("c", params=[click.Option(["--a"], requires=["zzz"])])
# ValueError: Option '--a' refers to unknown option 'zzz'.

click.Command("c", params=[click.Option(["--a"], excludes=["a"])])
# ValueError: Option '--a' cannot require or exclude itself.

click.Command("c", params=[
    click.Option(["--a"], requires=["b"], excludes=["b"]),
    click.Option(["--b"]),
])
# ValueError: Option '--a' cannot both require and exclude option '--b'.
```
