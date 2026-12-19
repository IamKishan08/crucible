# Record prompts and confirmations in `CliRunner` results

When a command is run with `click.testing.CliRunner.invoke`, every call to `click.prompt` and `click.confirm` made during that invocation is recorded in order. The records are exposed as `Result.prompts`. Each record holds the kind of question, the prompt text as shown, the input lines read, and the value returned. Hidden input, such as passwords, is masked in the record.

## Requirements

**REQ-1: `PromptRecord` class.**
A new class `PromptRecord` is defined in `click.testing`. It is not exported from the top-level `click` package.

It is a frozen dataclass (`dataclasses.dataclass(frozen=True)`) with exactly these fields, in this order:

| Field | Type | Meaning |
|---|---|---|
| `kind` | `str` | `"prompt"` for `click.prompt`, `"confirm"` for `click.confirm` |
| `text` | `str` | the prompt text as shown (see REQ-3) |
| `inputs` | `tuple[str, ...]` | the lines read (see REQ-4) |
| `value` | `typing.Any` | the returned value (see REQ-5) |
| `hidden` | `bool` | whether input was hidden |
| `aborted` | `bool` | whether the call raised instead of returning |

- The class can be constructed with keyword arguments.
- Instances compare equal when all fields are equal.
- Assigning to a field raises `dataclasses.FrozenInstanceError`.

**REQ-2: `Result.prompts`.**
`click.testing.Result` gains an attribute `prompts` of type `tuple[PromptRecord, ...]`.

- `Result.__init__` gains a new keyword parameter `prompts`, placed last, after `exc_info`. Its default is `None`.
- `None` is stored as the empty tuple `()`. Any other iterable is stored converted to a tuple.
- Existing code that constructs `Result` without `prompts` keeps working.
- `Result.__repr__` is unchanged.
- `CliRunner.invoke` always fills `prompts` with the records of that invocation, in the order the calls finished. If no prompt or confirm call happened, `prompts` is `()`.
- This includes:
  - prompts triggered by options declared with `prompt=...` (for example `@click.option("--name", prompt=True)`), which call `click.prompt`;
  - `click.confirm` calls made by `confirmation_option`, or by a boolean flag option that has `prompt=...`.
- Each `invoke` call records independently. Records never leak from one invocation into another.

**REQ-3: `text`.**
`text` is the first prompt string click builds for the call, with all ANSI escape sequences removed (as by `click.unstyle`). It includes:

- the choices list,
- the default preview,
- the prompt suffix.

It is identical to the prompt line written to the output, whatever the `color` setting. Examples:

- `click.prompt("Name", default="bob")` gives `"Name [bob]: "`.
- `click.prompt("Age", type=int)` gives `"Age: "`.
- `click.confirm("Continue?")` gives `"Continue? [y/N]: "`.
- `click.confirm("Continue?", default=None)` gives `"Continue? [y/n]: "`.
- `click.prompt("Pick", type=click.Choice(["a", "b"]))` gives `"Pick (a, b): "`.

The confirmation re-prompt text ("Repeat for confirmation: ") and repeated prompts after invalid input are not recorded as separate texts.

**REQ-4: `inputs`.**
`inputs` holds every line read from input during the call, in the order read.

- This includes lines rejected as invalid, such as a non-integer for `type=int` or `"maybe"` for `confirm`.
- This includes lines read for the confirmation re-prompt of `confirmation_prompt=True`.
- Each line is recorded exactly as received, without the trailing line terminator and without any lowercasing or stripping. For example, `confirm` receiving ` Y ` records `" Y "`.
- An empty line, which accepts the default, is recorded as `""`.
- If input runs out before any line is read, `inputs` is `()`.

**REQ-5: `value` and `aborted`.**
- If the call returns normally, `value` is exactly the object returned to the caller and `aborted` is `False`. For example:
  - a converted `int` for `type=int`,
  - the default when an empty line is entered,
  - a `bool` for `confirm`.
- If the call ends by raising any exception, `value` is `None` and `aborted` is `True`. The exception still propagates exactly as before. Cases include:
  - `click.Abort` because input ran out;
  - `click.Abort` from `confirm(..., abort=True)` answered negatively.
- When the exception is raised, the record is still appended to `Result.prompts`. The usual result is then `exit_code` 1 with `Aborted!` in the output.

**REQ-6: Hidden input masking.**
For `click.prompt(..., hide_input=True)`:

- `hidden` is `True`.
- Every element of `inputs` is replaced by the string `"***"`, including empty lines and confirmation lines.
- `value` is the string `"***"` if the call returned normally, whatever the real value or its type. It is `None` if the call raised.
- The real hidden text never appears in any field.

For all other calls `hidden` is `False`. `click.confirm` calls are never hidden.

**REQ-7: No change when not used.**
Recording happens only during `CliRunner.invoke`.

- Outside `invoke`, `click.prompt` and `click.confirm` behave exactly as before and record nothing.
- Inside `invoke`, recording does not change anything the command observes:
  - prompt output,
  - error messages,
  - return values,
  - exceptions,
  - `Result.output`, `Result.stdout`, `Result.stderr`,
  - `exit_code`,
  - `return_value`.
- `CliRunner.isolation` used directly keeps its current signature and yielded value.
- No new third-party dependencies are added.

## Examples

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    name = click.prompt("Name", default="bob")
    age = click.prompt("Age", type=int)
    pw = click.prompt("Password", hide_input=True)
    ok = click.confirm("Continue?")
    click.echo(f"{name} {age} {ok}")

result = CliRunner().invoke(cli, input="\nx\n42\nsecret\ny\n")
for r in result.prompts:
    print((r.kind, r.text, r.inputs, r.value, r.hidden, r.aborted))
```

Output:

```
('prompt', 'Name [bob]: ', ('',), 'bob', False, False)
('prompt', 'Age: ', ('x', '42'), 42, False, False)
('prompt', 'Password: ', ('***',), '***', True, False)
('confirm', 'Continue? [y/N]: ', ('y',), True, False, False)
```

Input running out:

```python
@click.command()
def ask():
    click.prompt("Name")

result = CliRunner().invoke(ask, input="")
print(result.exit_code)
print(result.prompts)
```

Output:

```
1
(PromptRecord(kind='prompt', text='Name: ', inputs=(), value=None, hidden=False, aborted=True),)
```

Negative answer with `abort=True`:

```python
@click.command()
def rm():
    click.confirm("Delete?", abort=True)

r = CliRunner().invoke(rm, input="n\n").prompts[0]
print(r.inputs, r.value, r.aborted)
```

Output:

```
('n',) None True
```

Option prompts, and the case with no prompts:

```python
from click.testing import PromptRecord

@click.command()
@click.option("--name", prompt=True)
def hello(name):
    click.echo(name)

runner = CliRunner()
print(runner.invoke(hello, input="Ann\n").prompts == (
    PromptRecord(kind="prompt", text="Name: ", inputs=("Ann",), value="Ann",
                 hidden=False, aborted=False),))
print(runner.invoke(hello, ["--name", "Ann"]).prompts)
```

Output:

```
True
()
```
