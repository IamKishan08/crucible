# Add Result.prompts to record prompts shown during CliRunner.invoke

click.testing.CliRunner is Click's in-process test harness. Today, tests that check interactive commands can only search Result.output, where prompt text, echoed input, error messages and normal output are all mixed together. Stdin echo, hidden input and prompts written to stderr make that output hard to assert on. A test author wants a structured list of exactly which prompts the user saw and in what order, for example to check that an option prompt was skipped because an environment variable supplied the value, that a prompt was repeated after invalid input, or that the default shown in brackets is correct. Inside Click's prompt machinery, the prompt text is written with echo() and only a single space is passed to the patched input functions (visible_prompt_func / hidden_prompt_func). So the prompt text must be captured where click.prompt and click.confirm build the prompt string, not inside CliRunner's input replacements. This feature adds that capture and exposes it as Result.prompts.

## Requirements

- **REQ-1**: click.testing.Result gains a public attribute `prompts` of type `list[str]`. `Result.__init__` gains a new keyword-only parameter `prompts: list[str] | None = None`, placed after all existing parameters (after `exc_info`). When it is omitted or None, `result.prompts` is a new empty list `[]`. When a list is given, `result.prompts` equals that list. All existing positional and keyword constructions of Result keep working unchanged. A Result returned by `CliRunner.invoke` always has `prompts` set to a list (never None). The list is `[]` when no prompt was shown, including when the command raised an exception before prompting.
- **REQ-2**: During `CliRunner.invoke`, every call to `click.prompt` (`click.termui.prompt`) appends one entry to the result's prompts list each time it shows a prompt. The entry is the complete prompt string Click composed, made of these parts in order: (1) the `text` argument; (2) if `show_choices` is true and `type` is a `click.Choice`, the choices suffix Click already renders in parentheses; (3) if `default` is not None and `show_default` is truthy, ` [<default>]`, or ` [<show_default>]` when `show_default` is a str; when `show_default` is False no bracket part is added; (4) `prompt_suffix`. The entry never contains the user's typed input or a trailing newline. The entry is this composed string even though Click writes `text.rstrip(" ")` followed by a single space to the terminal. For example, `click.prompt("Name", prompt_suffix="")` records `"Name"`, not `"Name "`, and `click.prompt("Name", prompt_suffix=":   ")` records `"Name:   "`.
- **REQ-3**: During `CliRunner.invoke`, every call to `click.confirm` (`click.termui.confirm`) appends one entry each time it shows its question. The entry is `text`, followed by ` [y/n]` when `default` is None, ` [Y/n]` when `default` is True, or ` [y/N]` when `default` is False, but only if `show_default` is true (no bracket part when `show_default=False`), followed by `prompt_suffix`. Examples: `click.confirm("Continue?")` records `"Continue? [y/N]: "`; `click.confirm("Continue?", default=True, show_default=False)` records `"Continue?: "`.
- **REQ-4**: Repetition and ordering: entries appear in the exact chronological order the prompts were shown during the invocation. Duplicates are never removed. A prompt shown again is recorded again in each of these cases: after a value fails conversion (for example, `type=int` with input `abc`); after an empty line is entered for a `click.prompt` that has no default (Click silently asks again); and after an invalid answer to `click.confirm` (Click prints `Error: invalid input` and asks again). With `confirmation_prompt=True`, the confirmation prompt is recorded as its own entry, composed as the confirmation text plus `prompt_suffix`. The default confirmation text is `Repeat for confirmation`, so the entry is `"Repeat for confirmation: "` with the default suffix. When the two values do not match, Click prints `Error: The two entered values do not match.` and starts over, and both prompts are recorded again.
- **REQ-5**: Prompts with `hide_input=True` are recorded the same way as visible prompts (the composed prompt string, never the hidden input). Prompts written to stderr (`err=True`) are recorded in the same single list, in chronological order relative to stdout prompts. A prompt is recorded as soon as it is shown, even if reading the answer then fails. If input is exhausted and Click raises `click.Abort` (exit code 1, output ends with `Aborted!`), the prompt that was being answered is still the last entry. The same applies when `click.confirm(..., abort=True)` aborts because the answer was negative.
- **REQ-6**: Styling: if `CliRunner.invoke` is called with `color=False` (the default), entries have ANSI escape sequences removed, equivalent to `click.unstyle`. For example, `click.prompt(click.style("Name", fg="red"))` records `"Name: "`. If invoked with `color=True`, entries keep the ANSI sequences exactly as composed (for that example, `"\x1b[31mName\x1b[0m: "`).
- **REQ-7**: Interaction with Option prompting: prompts triggered by `click.Option(prompt=...)` are recorded through the same mechanism. With `prompt=True`, the text is derived from the option name (for example, `--user-name` gives `"User name: "`), and the option default appears in brackets according to the option's `show_default`. A boolean flag option with a prompt is recorded in confirm form (for example, `--force` with `is_flag=True, prompt="Force?"` records `"Force? [y/N]: "`). No entry is recorded for an option whose value was supplied on the command line or through its environment variable (via `envvar` or `auto_envvar_prefix` in `invoke(..., env=...)` or `CliRunner(env=...)`), because Click does not prompt in those cases. In nested groups, a parent group's option prompts are recorded before the subcommand's prompts. Within one command, entries follow Click's normal parameter processing order.
- **REQ-8**: Resilient parsing and shell completion: when Click does not prompt because `ctx.resilient_parsing` is true, nothing is recorded. For example, if a command with `@click.option("--name", prompt=True)` is run through CliRunner with `prog_name="cli"` and `env={"_CLI_COMPLETE": "bash_complete", "COMP_WORDS": "cli ", "COMP_CWORD": "1"}`, then `result.prompts == []`. The same is true when `invoke(..., resilient_parsing=True)` is passed through `**extra`.
- **REQ-9**: Exceptions and standalone_mode: prompts shown before an exception is raised are still in `result.prompts`. This holds for an exception caught by CliRunner (`catch_exceptions=True`, so `result.exception` is set), for `SystemExit` / `ctx.exit()`, and for `invoke(..., standalone_mode=False)`, where `result.return_value` holds the command's return value and `result.prompts` still lists every prompt shown. When `catch_exceptions=False` and the exception propagates out of `invoke`, no Result is returned, but recording must still be torn down as described in REQ-10.
- **REQ-10**: Isolation: each `CliRunner.invoke` call records into its own new list. Calling `invoke` repeatedly on the same CliRunner instance gives independent `prompts` lists, and an earlier Result's list is never changed by later invocations. Recording is active only while `invoke` runs. After `invoke` returns or raises, a `click.prompt` / `click.confirm` call made outside `invoke` (for example, with `visible_prompt_func` monkeypatched) is not recorded anywhere and behaves exactly as before. Outside `CliRunner.invoke`, the observable behaviour of `click.prompt` and `click.confirm` (output, return values, exceptions) does not change.

## Public API

- `click.testing.Result.prompts: list[str]`
- `click.testing.Result.__init__(self, runner: CliRunner, stdout_bytes: bytes, stderr_bytes: bytes, output_bytes: bytes, return_value: t.Any, exit_code: int, exception: BaseException | None, exc_info: ExceptionInfo | None = None, *, prompts: list[str] | None = None) -> None`
- `click.testing.CliRunner.invoke(...) -> Result  (signature unchanged; the returned Result now has prompts populated)`

## Examples

### Option prompts with default and a retry after a conversion error

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--name", prompt=True, default="World")
@click.option("--age", prompt="Your age", type=int)
def cli(name, age):
    click.echo(f"{name} {age}")

result = CliRunner().invoke(cli, input="\nabc\n30\n")
print(result.exit_code)
print(result.prompts)
print(CliRunner().invoke(cli, ["--name", "Bob"], input="5\n").prompts)
```

Expected:

```text
0
['Name [World]: ', 'Your age: ', 'Your age: ']
['Your age: ']
```

### Hidden prompt with confirmation mismatch

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    click.prompt("Password", hide_input=True, confirmation_prompt=True)

result = CliRunner().invoke(cli, input="a\nb\nc\nc\n")
print(result.prompts)
```

Expected:

```text
['Password: ', 'Repeat for confirmation: ', 'Password: ', 'Repeat for confirmation: ']
```

### Confirm with invalid answer, then abort

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    click.confirm("Delete?", default=None)
    click.confirm("Really?", abort=True)

result = CliRunner().invoke(cli, input="maybe\ny\nn\n")
print(result.exit_code)
print(result.prompts)
```

Expected:

```text
1
['Delete? [y/n]: ', 'Delete? [y/n]: ', 'Really? [y/N]: ']
```

### Input exhausted, envvar skips prompt, no prompts

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--token", prompt=True, envvar="TOKEN")
def cli(token):
    click.echo(token)

runner = CliRunner()
r1 = runner.invoke(cli)
r2 = runner.invoke(cli, env={"TOKEN": "x"})
print(r1.exit_code, r1.prompts)
print(r2.exit_code, r2.prompts)
```

Expected:

```text
1 ['Token: ']
0 []
```

## Out of scope

- Recording click.pause, click.getchar, click.edit, click.launch or progress bars.
- Recording the user's typed answers or pairing prompts with their answers.
- Recording prompts outside CliRunner.invoke, including inside CliRunner.isolation used directly.
- Changing the text Click writes to stdout/stderr for prompts, or changing Result.output.
- Thread safety beyond CliRunner's existing single-threaded guarantee.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
