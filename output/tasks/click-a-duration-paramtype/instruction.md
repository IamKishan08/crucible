# Add a Duration parameter type

Click has value types for numbers, ranges, dates, files and paths, but none for durations. CLIs often accept timeouts, intervals, TTLs and retention periods, and authors currently parse strings like `1h30m` by hand inside callbacks. That approach gives inconsistent error messages, no bounds checking and ugly help output such as `[default: 1:30:00]`. This feature adds `click.Duration` to `click/types.py`. It also wires it into existing machinery: `convert_type` infers it from `datetime.timedelta`, `Option` help renders `timedelta` defaults compactly when `show_default` is enabled, and `click.prompt` renders `timedelta` defaults compactly. Throughout this spec, the DISPLAY FORM of a value means: if the value is a `datetime.timedelta` greater than or equal to `timedelta(0)`, the result of `Duration.format(value)`; otherwise `str(value)`.

## Requirements

- **REQ-1**: Add `class Duration(ParamType[datetime.timedelta])` in `click/types.py` and export it as `click.Duration` from `click/__init__.py`. Its class attribute is `name = "duration"`. Constructor signature: `Duration(min: datetime.timedelta | None = None, max: datetime.timedelta | None = None, min_open: bool = False, max_open: bool = False)`. The arguments are stored as the attributes `min`, `max`, `min_open` and `max_open`. The constructor validates its arguments in this exact order and raises the first applicable error. (a) If `min` or `max` is neither `None` nor a `datetime.timedelta` instance, raise `TypeError("Duration bounds must be datetime.timedelta or None.")`. (b) If either bound is less than `timedelta(0)`, raise `ValueError("Duration bounds must not be negative.")`. (c) If both bounds are set and `min > max`, raise `ValueError("min must not be greater than max.")`. (d) If both bounds are set, `min == max`, and `min_open` or `max_open` is True, raise `ValueError("Duration range is empty.")`. `min == max` with both bounds closed is allowed. `min_open` is ignored when `min` is None, and `max_open` is ignored when `max` is None.
- **REQ-2**: `Duration.convert(value, param, ctx)` handles non-string input as follows. If `value` is a `datetime.timedelta` instance, it is not parsed. It is checked against the bounds of REQ-5 and, if accepted, the same object is returned unchanged (`result is value`). Without bounds, any timedelta is returned, including a negative one. If `value` is not a `str` and not a `timedelta` (for example `int`, `float`, `bytes` or `None` passed directly to `convert`), conversion fails through `self.fail(...)` (raising `click.BadParameter`) with the message `f"{value!r} is not a valid duration."`. For example, `convert(90, None, None)` fails with `90 is not a valid duration.`.
- **REQ-3**: String input is first stripped of leading and trailing whitespace with `str.strip()`. Call the result S. If S is empty, conversion fails with exactly `Duration cannot be empty.`. Otherwise S must consist of one or more components. Each component is one or more ASCII digits `0`-`9` (leading zeros allowed) immediately followed by exactly one unit character from the lowercase set `w`, `d`, `h`, `m`, `s` (weeks, days, hours, minutes, seconds). No whitespace, signs, decimal points or uppercase units are allowed between or inside components. Each unit may appear at most once, and units must appear in strictly descending order w > d > h > m > s; units may be skipped, as in `1w5m`. The result is `datetime.timedelta(weeks=W, days=D, hours=H, minutes=M, seconds=Sec)`, with each missing unit counted as 0. Examples: `90s` gives `timedelta(seconds=90)`, `1h30m` gives `timedelta(seconds=5400)`, `1w2d` gives `timedelta(days=9)`, `0s` and `0w0d` give `timedelta(0)`, `007s` gives `timedelta(seconds=7)`, and `  2h ` gives `timedelta(hours=2)`. The result is then checked against the bounds of REQ-5. This conversion applies to every parameter source: command line, environment variable, `default_map` and `default`. For `multiple=True` options reading an environment variable, the inherited `ParamType.split_envvar_value` is used unchanged, so a value of `"1m 2h"` produces `(timedelta(minutes=1), timedelta(hours=2))`.
- **REQ-4**: Grammar errors are detected by scanning S (the stripped string) from left to right, one component at a time. The first error found determines the message; each message below is passed to `self.fail(...)`, which raises `click.BadParameter`. In each message, `{S!r}` is the repr of the stripped string. For each component starting at 0-based index i of S, check in order: (1) If the character at i is not an ASCII digit, fail with `f"{S!r} is not a valid duration: expected a number at position {i}."`. (2) Read the maximal run of digits; call it `digits`. If the end of S follows, fail with `f"{S!r} is not a valid duration: missing unit after {digits!r}."`. (3) If the next character c is not one of `wdhms`, fail with `f"{S!r} is not a valid duration: unknown unit {c!r}."`. (4) If unit u was already seen in an earlier component, fail with `f"{S!r} is not a valid duration: unit {u!r} repeated."`. (5) If u is not strictly smaller than the previous component's unit p in the order w > d > h > m > s, fail with `f"{S!r} is not a valid duration: unit {u!r} must come before {p!r}."`. Examples: `-5m` gives `'-5m' is not a valid duration: expected a number at position 0.`; `5ms` gives `'5ms' is not a valid duration: expected a number at position 2.`; `90` gives `'90' is not a valid duration: missing unit after '90'.`; `1.5h` gives `'1.5h' is not a valid duration: unknown unit '.'.`; `1H` gives `'1H' is not a valid duration: unknown unit 'H'.`; `1h2m1h` gives `'1h2m1h' is not a valid duration: unit 'h' repeated.`; `30m1h` gives `'30m1h' is not a valid duration: unit 'h' must come before 'm'.`. If building the timedelta raises `OverflowError`, as for `99999999999999999999w`, fail with `f"{S!r} is not a valid duration: value too large."`.
- **REQ-5**: Bounds checking applies to both parsed strings and passed-through timedeltas. Let v be the timedelta value and `shown` be its DISPLAY FORM. Bounds are checked in this order, and the first violated rule raises through `self.fail(...)`. If `min` is set and `min_open` is False and `v < min`: `f"{shown} is shorter than the minimum of {Duration.format(min)}."`. If `min` is set and `min_open` is True and `v <= min`: `f"{shown} must be longer than {Duration.format(min)}."`. If `max` is set and `max_open` is False and `v > max`: `f"{shown} is longer than the maximum of {Duration.format(max)}."`. If `max` is set and `max_open` is True and `v >= max`: `f"{shown} must be shorter than {Duration.format(max)}."`. Closed bounds are inclusive, so a value equal to a closed bound is accepted. Examples with `Duration(min=timedelta(minutes=1), max=timedelta(hours=2))`: `1m` and `2h` are accepted, `59s` fails with `59s is shorter than the minimum of 1m.`, and `2h1s` fails with `2h1s is longer than the maximum of 2h.`. With `Duration(max=timedelta(hours=1), max_open=True)`, `60m` fails with `1h must be shorter than 1h.`. With `Duration(min=timedelta(0))`, `convert(timedelta(seconds=-5), None, None)` fails with `-1 day, 23:59:55 is shorter than the minimum of 0s.`.
- **REQ-6**: Add `Duration.format(value: datetime.timedelta) -> str` as a `@staticmethod`. It produces the canonical compact form. Let `total = value.days * 86400 + value.seconds`; microseconds are ignored, which truncates them. If `value < timedelta(0)`, raise `ValueError("Cannot format a negative duration.")`. Otherwise decompose `total` into weeks (604800 s), days (86400 s), hours (3600 s), minutes (60 s) and seconds. Emit each non-zero part as `<int><unit>` in the order w, d, h, m, s, with no separators. If every part is zero, return `"0s"`. Examples: `timedelta(seconds=90)` gives `"1m30s"`, `timedelta(days=9, hours=1)` gives `"1w2d1h"`, `timedelta(hours=2)` gives `"2h"`, `timedelta(0)` gives `"0s"`, `timedelta(seconds=90, microseconds=500000)` gives `"1m30s"`, and `timedelta(microseconds=1)` gives `"0s"`.
- **REQ-7**: `Duration.to_info_dict()` returns the base `ParamType` info dict plus four keys, so the full result is `{"param_type": "Duration", "name": "duration", "min": <float|None>, "max": <float|None>, "min_open": <bool>, "max_open": <bool>}`. `min` and `max` are `bound.total_seconds()`, a float, or `None` when the bound is unset. For example, `Duration(min=timedelta(minutes=1)).to_info_dict()` returns `{"param_type": "Duration", "name": "duration", "min": 60.0, "max": None, "min_open": False, "max_open": False}`. No custom `get_metavar` is required; an option using this type shows the metavar `DURATION` in help output, as in `--timeout DURATION`.
- **REQ-8**: Extend the existing `click.types.convert_type`. (a) `convert_type(datetime.timedelta)` returns a new `Duration` instance with no bounds. (b) When `ty` is None and `default` is a `datetime.timedelta` instance, `convert_type(None, default=...)` returns a `Duration` instead of the guessed `STRING`. The same applies to a list or tuple default whose first element is a timedelta under the existing tuple-inference rules: `convert_type(None, default=(timedelta(1), timedelta(2)))` returns a `click.Tuple` whose `types` are both `Duration` instances. As a consequence, `@click.option("--t", default=timedelta(seconds=90))` with no `type=` converts `--t 5m` to `timedelta(minutes=5)`, and `@click.option("--t", type=datetime.timedelta)` uses `Duration`. Inference for every other type is unchanged.
- **REQ-9**: Change `Option`'s help extra rendering (`Option.get_help_extra` in `click/core.py`) only for options whose `type` is a `click.Duration` instance, and only when the default is shown (`show_default=True`, or `Context.show_default` is True and the option does not set `show_default`). The shown default is resolved as today, through `get_default(ctx, call=False)`, so a `default_map` entry takes precedence over `default`. Rendering rules: if the resolved default is a `timedelta`, show its DISPLAY FORM, for example `[default: 1m30s]` instead of `[default: 0:01:30]`. If it is a list or tuple (for example with `multiple=True`), render each element with its DISPLAY FORM if the element is a timedelta and `str()` otherwise, joined with `", "`, so `(timedelta(minutes=1), timedelta(hours=2))` gives `[default: 1m, 2h]`. String defaults are shown unchanged, so `default="90s"` gives `[default: 90s]` and a `default_map` value of `"5m"` gives `[default: 5m]`. Callable defaults still show `(dynamic)`, and a `show_default` string still overrides the display. Help output for options of any other type is unchanged.
- **REQ-10**: Change `click.prompt` (via its default formatting in `click/termui.py`). When the `default` passed to `click.prompt` is a `datetime.timedelta` and `show_default` is True, the bracketed default in the prompt text is its DISPLAY FORM. For example, `click.prompt("Timeout", default=timedelta(seconds=90))` displays `Timeout [1m30s]: `. If the user enters nothing, the default is converted through the inferred `Duration` type (REQ-8) and the same timedelta is returned. If the user enters `2h`, `timedelta(hours=2)` is returned. Prompt rendering for defaults of all other types is unchanged.

## Public API

- `click.Duration (defined in click.types, exported from click)`
- `click.types.Duration(min: datetime.timedelta | None = None, max: datetime.timedelta | None = None, min_open: bool = False, max_open: bool = False)`
- `Duration.name = "duration"`
- `Duration.convert(value, param, ctx) -> datetime.timedelta`
- `@staticmethod Duration.format(value: datetime.timedelta) -> str`
- `Duration.to_info_dict() -> dict with keys param_type, name, min, max, min_open, max_open`
- `click.types.convert_type: datetime.timedelta (as type or inferred from a default) maps to Duration`
- `Option.get_help_extra: timedelta defaults rendered compactly for Duration-typed options`
- `click.prompt: timedelta defaults rendered compactly in the prompt text`

## Examples

### Option with bounds, show_default and an out-of-range value

```python
import click
from datetime import timedelta
from click.testing import CliRunner

@click.command()
@click.option("--timeout", type=click.Duration(max=timedelta(hours=2)), default=timedelta(seconds=90), show_default=True)
def cli(timeout):
    click.echo(repr(timeout))

runner = CliRunner()
r1 = runner.invoke(cli, ["--timeout", "1h30m"])
r2 = runner.invoke(cli, ["--timeout", "3h"])
r3 = runner.invoke(cli, ["--help"])
```

Expected:

```text
r1.exit_code == 0 and r1.output == "datetime.timedelta(seconds=5400)\n"
r2.exit_code == 2 and r2.output ends with "Error: Invalid value for '--timeout': 3h is longer than the maximum of 2h.\n"
r3.output == "Usage: cli [OPTIONS]\n\nOptions:\n  --timeout DURATION  [default: 1m30s]\n  --help              Show this message and exit.\n"
```

### Direct conversion and grammar errors

```python
import click, pytest
t = click.Duration()
print(repr(t.convert("1w2d", None, None)))
for bad in ["", "30m1h", "1h2h", "5x", "90"]:
    with pytest.raises(click.BadParameter) as e:
        t.convert(bad, None, None)
    print(e.value.message)
```

Expected:

```text
datetime.timedelta(days=9)
Duration cannot be empty.
'30m1h' is not a valid duration: unit 'h' must come before 'm'.
'1h2h' is not a valid duration: unit 'h' repeated.
'5x' is not a valid duration: unknown unit 'x'.
'90' is not a valid duration: missing unit after '90'.
```

### format, to_info_dict and convert_type inference

```python
import click
from datetime import timedelta
from click.types import convert_type
print(click.Duration.format(timedelta(days=9, hours=1)))
print(click.Duration.format(timedelta(0)))
print(click.Duration(min=timedelta(minutes=1)).to_info_dict())
print(type(convert_type(None, default=timedelta(seconds=5))).__name__)
```

Expected:

```text
1w2d1h
0s
{'param_type': 'Duration', 'name': 'duration', 'min': 60.0, 'max': None, 'min_open': False, 'max_open': False}
Duration
```

### Prompt default rendering

```python
import click
from datetime import timedelta
from click.testing import CliRunner

@click.command()
def cli():
    v = click.prompt("Timeout", default=timedelta(seconds=90))
    click.echo(repr(v))

r = CliRunner().invoke(cli, input="\n")
```

Expected:

```text
r.output == "Timeout [1m30s]: \ndatetime.timedelta(seconds=90)\n"
```

## Out of scope

- Fractional amounts (`1.5h`), units such as milliseconds, months or years, and negative duration strings.
- Whitespace or separators between components (`1h 30m`, `1h,30m`).
- Uppercase or long unit names (`1H`, `1hour`).
- Custom shell completion; Duration inherits the default ParamType.shell_complete, which returns an empty list.
- Clamping out-of-range values to the bounds.
- Changing the help or prompt rendering of non-timedelta defaults or non-Duration options.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
