# Add a Duration parameter type

Click's type system (`src/click/types.py`) can already convert integers, floats, dates and paths, but command-line tools often take time spans such as timeouts, retention periods or polling intervals. Today, authors either take a plain integer number of seconds, which is hard to read, or write their own parsing callback. A built-in `click.Duration` type lets users write compact, readable values like `--timeout 1h30m` and gives the command a ready-to-use `datetime.timedelta`. It behaves like other built-in types: it works with defaults, environment variables, prompts and help output, and it reports errors through `BadParameter`, so the usual 'Invalid value for ...' usage error is shown.

## Requirements

- **REQ-1**: Define a new class `Duration(ParamType)` in `click.types` and export it from the package root so that `from click import Duration` and `click.Duration` work. Constructor signature: `Duration(min: datetime.timedelta | None = None, max: datetime.timedelta | None = None)`. Both parameters default to `None`, which means unbounded. The instance stores them as attributes `min` and `max`. The class attribute `name` is `"duration"`, so the default help metavar is `DURATION`. If both `min` and `max` are given and `min > max`, the constructor raises `ValueError` with the exact message `"min must not be greater than max"`.
- **REQ-2**: Parsing grammar for `str` values. First, strip leading and trailing whitespace. The stripped string must then fully match the regular expression `(?:[0-9]+[A-Za-z]+)+`. That is, it must consist of one or more segments, and each segment is a run of ASCII digits immediately followed by a run of ASCII letters, with no internal whitespace, signs, decimal points or separators. Each segment's letter run is its unit. The supported units are exactly `w` (weeks), `d` (days), `h` (hours), `m` (minutes) and `s` (seconds). Units are case-sensitive and lowercase only. Units may appear in any order. The result is `datetime.timedelta` built from the sum of all segments, for example `"1h30m"` gives `timedelta(hours=1, minutes=30)`, `"30m1h"` gives the same value, and `"0s"` gives `timedelta(0)`.
- **REQ-3**: Format and emptiness errors. All conversion errors are raised with `self.fail(...)`, so they surface as `click.BadParameter`. In the messages below, `{value!r}` is Python `repr()` of the original, unstripped input string. (a) If the stripped string is empty, the message is exactly `"Duration must not be empty."`. (b) If the stripped string is non-empty but does not fully match the grammar of REQ-2 (examples: `"90"`, `"1.5h"`, `"-5s"`, `"1h 30m"`, `"h"`), the message is exactly `f"{value!r} is not a valid duration. Expected a format like '1h30m'."`.
- **REQ-4**: Unit errors. After the format check passes, examine the segments from left to right. For each segment, first check whether its unit is supported, then check whether it repeats a unit already seen. Report only the first problem found. (a) If the unit is not one of `w, d, h, m, s`, the message is exactly `f"{value!r} contains unknown unit {unit!r}. Supported units: w, d, h, m, s."`. The `unit` is the whole letter run, so `"5ms"` reports unit `'ms'`, `"2H"` reports `'H'`, and `"3x"` reports `'x'`. (b) If the unit already occurred in an earlier segment, the message is exactly `f"{value!r} repeats unit {unit!r}."`, for example `"'1h2h' repeats unit 'h'."`. (c) If building the `timedelta` raises `OverflowError`, the message is exactly `f"{value!r} is too large."`.
- **REQ-5**: Non-string input. If the value is already a `datetime.timedelta`, return that same object unchanged, without reparsing it, but still apply the bounds check of REQ-6. Any other non-`str` value is first converted with `str(value)`, then parsed according to REQ-2 through REQ-4, with `{value!r}` in messages referring to that `str()` result. For example, the integer `90` fails with `"'90' is not a valid duration. Expected a format like '1h30m'."`.
- **REQ-6**: Bounds. `min` and `max` are inclusive. If the resulting timedelta `rv` is less than `min` or greater than `max`, fail with a message built using `str()` of the timedeltas: when both bounds are set, `f"{rv} is not in the range {min}<=x<={max}."`; when only `min` is set, `f"{rv} is not in the range x>={min}."`; when only `max` is set, `f"{rv} is not in the range x<={max}."`. For example, with `min=timedelta(seconds=10)` the input `"5s"` fails with `"0:00:05 is not in the range x>=0:00:10."`. A value exactly equal to a bound is accepted.
- **REQ-7**: `Duration.to_info_dict()` returns the base `ParamType` info dict extended with `min` and `max`, for example `Duration(max=timedelta(hours=1)).to_info_dict() == {"param_type": "Duration", "name": "duration", "min": None, "max": datetime.timedelta(seconds=3600)}`. `Duration` must also integrate with the standard parameter machinery without any special-casing. String defaults such as `default="1h"` are converted to `timedelta`. Values read from environment variables through `envvar=` are parsed the same way as command-line values. `--help` shows the metavar `DURATION` for an option like `--timeout`. Existing types and behaviour are unchanged, and `convert_type` does not map `datetime.timedelta` to `Duration` automatically.

## Public API

- `click.types.Duration(min: datetime.timedelta | None = None, max: datetime.timedelta | None = None) -- ParamType[datetime.timedelta] subclass, name = "duration"`
- `click.Duration -- re-export of click.types.Duration from src/click/__init__.py`
- `Duration.convert(value, param, ctx) -> datetime.timedelta`
- `Duration.to_info_dict() -> dict with keys param_type, name, min, max`

## Examples

### Parsing via an option

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--timeout", type=click.Duration(), default="1h")
def cli(timeout):
    click.echo(repr(timeout))

r = CliRunner()
print(r.invoke(cli, ["--timeout", "1w2d3h4m5s"]).output, end="")
print(r.invoke(cli, []).output, end="")
```

Expected:

```text
datetime.timedelta(days=9, seconds=11045)
datetime.timedelta(seconds=3600)
```

### Repeated unit produces a usage error

```python
result = CliRunner().invoke(cli, ["--timeout", "1h2h"])
print(result.exit_code)
print(result.output, end="")
```

Expected:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--timeout': '1h2h' repeats unit 'h'.
```

### Direct conversion errors

```python
import click
from datetime import timedelta
d = click.Duration(min=timedelta(seconds=10), max=timedelta(hours=1))
for v in ["5ms", "   ", "1.5h", "5s", "2h"]:
    try:
        d.convert(v, None, None)
    except click.BadParameter as e:
        print(e.message)
```

Expected:

```text
'5ms' contains unknown unit 'ms'. Supported units: w, d, h, m, s.
Duration must not be empty.
'1.5h' is not a valid duration. Expected a format like '1h30m'.
0:00:05 is not in the range 0:00:10<=x<=1:00:00.
2:00:00 is not in the range 0:00:10<=x<=1:00:00.
```

### timedelta passthrough and bounds equality

```python
td = timedelta(minutes=5)
d = click.Duration(max=timedelta(minutes=5))
print(d.convert(td, None, None) is td)
print(d.convert("300s", None, None))
```

Expected:

```text
True
0:05:00
```

## Out of scope

- Fractional or signed values (e.g. '1.5h', '-5s').
- Units other than w, d, h, m, s (no ms, us, months, years) and uppercase or long unit names such as 'hours'.
- Whitespace or separators between segments.
- Enforcing a particular unit order.
- Open (exclusive) bounds or clamping.
- Automatic inference of Duration from a timedelta default in convert_type.
- Formatting timedeltas back into compact strings, and shell completion.

## Constraints

- Do not break existing behaviour: the existing Click test suite must keep passing.
- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.
- Do not modify existing tests.
