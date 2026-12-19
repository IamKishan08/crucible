# Record `click.launch()` calls made during `CliRunner.invoke`

When a command calls `click.launch()` while it runs under `CliRunner.invoke`, nothing should be opened. No browser, file manager, or viewer should start. Instead, each call is recorded in order and made available on the returned `Result` as `Result.launches`. This lets developers check which URLs or files their command would have opened, and with which options, without any side effects on the host machine.

## Requirements

**REQ-1: `LaunchCall` record type.**

- A new class `LaunchCall` is defined in `click.testing`.
- It is **not** exported from the top-level `click` package.
- It is a `typing.NamedTuple` subclass with exactly three fields, in this order:
  - `url`, annotated `str`, with no default;
  - `wait`, annotated `bool`, default `False`;
  - `locate`, annotated `bool`, default `False`.
- Because it is a named tuple, these hold:
  - `LaunchCall("x") == ("x", False, False)` is `True`.
  - `repr(LaunchCall("x"))` is `LaunchCall(url='x', wait=False, locate=False)`.
  - Instances are immutable.

**REQ-2: `Result.launches`.**

- `click.testing.Result.__init__` gains one new trailing parameter `launches: list[LaunchCall] | None = None`, placed after `exc_info`.
- The value is stored as the attribute `Result.launches`, which is always a `list`:
  - If `None` or omitted, it is a new empty list `[]`.
  - Otherwise it is a new list containing the given items in the same order.
- Constructing a `Result` without `launches` works exactly as before. All existing attributes are unchanged.

**REQ-3: Interception during `invoke`.**

- While the command runs inside `CliRunner.invoke(...)`, every call to `click.launch(...)` does not open anything. In particular it does not call `click._termui_impl.open_url`.
- Each intercepted call returns the integer `0`.
- An intercepted call writes nothing to stdout or stderr, so `Result.output`, `Result.stdout` and `Result.stderr` are unaffected.
- Interception applies however the function is reached: `click.launch`, `click.termui.launch`, or a name bound earlier with `from click import launch`.

**REQ-4: What is recorded.**

- Each intercepted call appends exactly one `LaunchCall(url, wait, locate)` to that invocation's `Result.launches`.
- The values are those the caller passed, positionally or by keyword, stored as given without conversion or validation. For example, `click.launch("a", 1)` records `LaunchCall(url="a", wait=1, locate=False)`.
- Arguments not passed take `launch`'s defaults (`wait=False`, `locate=False`).
- Any `url` value is accepted and recorded as given, including the empty string `""` and non-string values. This never raises.

**REQ-5: Ordering.**

- `Result.launches` lists the calls in the exact order they were made during the invocation.
- Repeated identical calls each produce their own entry; nothing is de-duplicated.
- Calls made from a group callback, its subcommands, chained commands, or result callbacks all go into the same list, in call order.

**REQ-6: Empty and per-invocation state.**

- If the command never calls `click.launch`, `Result.launches == []`.
- Each `invoke` call starts with a fresh, empty record. Calling `invoke` several times on the same `CliRunner` gives each `Result` only the calls made during that invocation.
- Two `Result` objects never share the same list object.

**REQ-7: Failing commands.**

- Calls made before the command ends are recorded, whatever way it ends:
  - normal return;
  - `ctx.exit(n)` / `SystemExit`;
  - a `click.UsageError` (exit code 2);
  - `click.Abort`;
  - an unexpected exception caught by the runner (exit code 1).
- These calls appear in `Result.launches`.
- Recording does not change `exit_code`, `exception`, `return_value` or output.
- If `catch_exceptions=False` and the exception propagates out of `invoke`, no `Result` is produced. Interception still ends before the exception leaves `invoke`.

**REQ-8: Scope and unchanged behaviour.**

- Interception is active only while `CliRunner.invoke` runs.
- After `invoke` returns or raises, `click.launch(url, wait=..., locate=...)` again delegates to `click._termui_impl.open_url(url, wait=wait, locate=locate)` and returns its result, exactly as before.
- Using the `CliRunner.isolation()` context manager directly, without `invoke`, does not intercept `click.launch`.
- When the feature is not used, all existing behaviour of click is unchanged. This covers `click.launch`, `CliRunner`, `CliRunner.isolation`, and `Result`.

## Examples

```python
import click
from click.testing import CliRunner, LaunchCall

@click.command()
def cli():
    rc = click.launch("https://example.com")
    click.launch("/tmp/report.txt", locate=True)
    click.launch("https://example.com", True)
    click.echo(f"rc={rc}")

result = CliRunner().invoke(cli)
print(result.output, end="")
for call in result.launches:
    print(call)
print(result.launches[1] == ("/tmp/report.txt", False, True))
```

Output:

```
rc=0
LaunchCall(url='https://example.com', wait=False, locate=False)
LaunchCall(url='/tmp/report.txt', wait=False, locate=True)
LaunchCall(url='https://example.com', wait=True, locate=False)
True
```

A command that launches nothing, and a command that fails after launching:

```python
@click.command()
def quiet():
    click.echo("hi")

@click.command()
def failing():
    click.launch("a.html", wait=True)
    raise click.UsageError("nope")

runner = CliRunner()
print(runner.invoke(quiet).launches)
r = runner.invoke(failing)
print(r.exit_code, r.launches)
```

Output:

```
[]
2 [LaunchCall(url='a.html', wait=True, locate=False)]
```

Constructing a `Result` directly:

```python
from click.testing import Result
r = Result(CliRunner(), b"", b"", b"", None, 0, None)
print(r.launches)
```

Output:

```
[]
```
