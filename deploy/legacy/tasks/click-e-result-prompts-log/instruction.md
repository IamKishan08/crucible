# Record prompts shown during CliRunner.invoke on Result.prompts

Click's testing utilities (`click.testing.CliRunner` and `click.testing.Result`) let users invoke commands with simulated stdin. Today the prompts a command shows are mixed into `result.output` together with the echoed input, error messages and normal output. That makes it awkward to check which questions were asked, in what order, and with which default or `[y/N]` hint. A new `Result.prompts` list records each prompt as it was rendered, so tests can assert on the interactive flow directly, for example `assert result.prompts == ['Name: ', 'Continue? [y/N]: ']`. This needs a small hook in `click/termui.py` so the full prompt text can be recorded while a `CliRunner` invocation is active. The full text matters because the existing prompt functions only receive a single space. The new attribute is filled in by `CliRunner.invoke`.

## Requirements

- **REQ-1**: `click.testing.Result` gains a public instance attribute `prompts` of type `list[str]`. `Result.__init__` accepts a new keyword parameter `prompts: list[str] | None = None`, added after `exc_info`. When it is `None`, `result.prompts` is a new empty list `[]`; a list passed in is stored as given. All existing positional and keyword parameters of `Result.__init__` keep their order and meaning. `CliRunner.invoke` always returns a `Result` whose `prompts` is a `list` (never `None`). That list is `[]` when the invoked command showed no prompt, and each `invoke` call starts with a new, independent list.
- **REQ-2**: Every time `click.prompt` (`click.termui.prompt`) shows a prompt during `CliRunner.invoke`, exactly one entry is appended to `result.prompts`. The entry is the complete prompt string exactly as Click builds it before display. It is formed from the prompt `text`, then ` (choice1, choice2, ...)` when `type` is a `click.Choice` and `show_choices` is true, then ` [<default>]` when a default exists and `show_default` is truthy (or ` [<show_default>]` when `show_default` is a string), then `prompt_suffix`. Trailing whitespace is included, so `click.prompt('Name')` records `'Name: '`, `click.prompt('Count', default=3)` records `'Count [3]: '`, and `click.prompt('Name', prompt_suffix='? ')` records `'Name? '`. The user's typed input and the trailing newline are never part of the entry. ANSI styling in `text` is recorded unchanged.
- **REQ-3**: Every time `click.confirm` (`click.termui.confirm`) shows its question during `CliRunner.invoke`, exactly one entry is appended to `result.prompts`. The entry is the full rendered string including the choice hint and suffix: `click.confirm('Continue?')` records `'Continue? [y/N]: '`, `click.confirm('Continue?', default=True)` records `'Continue? [Y/n]: '`, and `click.confirm('Continue?', default=None)` records `'Continue? [y/n]: '`. With `show_default=False` the bracketed hint is omitted, so `'Continue?: '` is recorded.
- **REQ-4**: Repeated displays are recorded each time they happen, in display order. If `click.prompt` rejects a value (for example `type=int` and input `abc`, which prints `Error: 'abc' is not a valid integer.`) or `click.confirm` rejects an answer (which prints `Error: invalid input`), the prompt shown again is appended again. Prompts from several `click.prompt`/`click.confirm` calls in one invocation appear in the order they were shown. Pressing Enter to accept a default still counts as one shown prompt.
- **REQ-5**: Hidden-input prompts (`hide_input=True`) are recorded the same way as visible ones. When `confirmation_prompt` is enabled, the confirmation prompt is a separate entry right after the first one. With `confirmation_prompt=True` the entry is `'Repeat for confirmation: '`; with a string such as `confirmation_prompt='Again'` it is that string followed by `prompt_suffix`, e.g. `'Again: '`. If the two values do not match, Click prints `Error: The two entered values do not match.` and asks again, and both prompts are appended again.
- **REQ-6**: Prompts issued indirectly through Click's normal machinery are recorded too, because they go through `click.prompt`/`click.confirm`. This covers options declared with `prompt=True` or `prompt='...'` (e.g. `@click.option('--name', prompt=True)` records `'Name: '`, and `@click.option('--count', prompt='How many', default=1)` records `'How many [1]: '`), `is_flag` options with `prompt=...` (rendered by `click.confirm`), and prompts written to stderr with `err=True`. When an option's value comes from the command line or an environment variable (`envvar` or `auto_envvar_prefix`) and no prompt is shown, nothing is recorded.
- **REQ-7**: A prompt is recorded when it is displayed, before input is read. If reading input then fails, the entry stays in `result.prompts`. This applies when the simulated input is exhausted and `click.exceptions.Abort` is raised (the result has `exit_code == 1`), when `confirm(..., abort=True)` aborts, and when the command later raises any exception (caught via `catch_exceptions=True`). Prompts recorded up to that point remain in `result.prompts` in order.
- **REQ-8**: Existing behaviour is unchanged. `result.output`, `result.stdout` and `result.stderr`, exit codes, and the text written to the terminal by `click.prompt`/`click.confirm` are byte-for-byte the same as before, both inside and outside `CliRunner`. Outside a `CliRunner.invoke` call nothing is recorded and no global state grows. After `invoke` returns (normally or via exception), recording stops and any patched functions are restored. `click.pause`, `click.getchar` and `click.edit` are not recorded.

## Public API

- `click.testing.Result.prompts: list[str]  (new instance attribute)`
- `click.testing.Result.__init__(self, runner: CliRunner, stdout_bytes: bytes, stderr_bytes: bytes, output_bytes: bytes, return_value: t.Any, exit_code: int, exception: BaseException | None, exc_info: ExceptionInfo | None = None, prompts: list[str] | None = None) -> None`
- `click.testing.CliRunner.invoke(...) -> Result  (signature unchanged; returned Result has prompts populated)`

## Examples

### Option prompts with defaults

```python
import click
from click.testing import CliRunner

@click.command()
@click.option('--name', prompt=True)
@click.option('--count', prompt='How many', default=1, type=int)
def cli(name, count):
    click.echo(f'{name} x{count}')

result = CliRunner().invoke(cli, input='Ada\n\n')
print(result.prompts)
print(repr(result.output))
```

Expected:

```text
['Name: ', 'How many [1]: ']
'Name: Ada\nHow many [1]: \nAda x1\n'
```

### Repeated confirm after invalid answer, then abort

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    click.confirm('Delete?', abort=True)
    click.echo('deleted')

result = CliRunner().invoke(cli, input='maybe\nn\n')
print(result.prompts)
print(result.exit_code)
print('Error: invalid input' in result.output)
```

Expected:

```text
['Delete? [y/N]: ', 'Delete? [y/N]: ']
1
True
```

### Hidden input with mismatched confirmation

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    pw = click.prompt('Password', hide_input=True, confirmation_prompt=True)
    click.echo(f'len={len(pw)}')

result = CliRunner().invoke(cli, input='a\nb\nsecret\nsecret\n')
print(result.prompts)
print(result.output.splitlines()[-1])
```

Expected:

```text
['Password: ', 'Repeat for confirmation: ', 'Password: ', 'Repeat for confirmation: ']
len=6
```

### No prompts, invalid int retry, and value from command line

```python
import click
from click.testing import CliRunner

@click.command()
@click.option('--n', prompt='Number', type=int)
def cli(n):
    click.echo(n)

runner = CliRunner()
print(runner.invoke(cli, ['--n', '5']).prompts)
print(runner.invoke(cli, input='abc\n3\n').prompts)
```

Expected:

```text
[]
['Number: ', 'Number: ']
```

## Out of scope

- Recording the user's typed responses, or pairing prompts with answers.
- Recording output from click.pause, click.getchar, click.edit, click.echo or progress bars.
- Exposing recorded prompts from CliRunner.isolation() directly or adding new parameters to CliRunner.__init__ or CliRunner.invoke.
- Stripping ANSI styles from recorded prompts or normalizing whitespace.
- Changing how prompts are rendered or written to stdout/stderr.
- Thread safety beyond CliRunner's existing single-threaded guarantees.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
