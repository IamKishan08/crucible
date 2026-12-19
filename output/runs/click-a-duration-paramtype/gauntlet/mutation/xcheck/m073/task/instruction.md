# `click.Duration` parameter type

Command-line tools often take time spans such as timeouts, intervals or retention periods. This feature adds a `click.Duration` parameter type. It turns compact strings like `"1h30m"`, `"90s"` or `"2d"` into `datetime.timedelta` objects. It can also limit the accepted values with an inclusive minimum and/or maximum. Invalid input produces a usage error with an exact, predictable message.

Nothing else in click changes when `Duration` is not used. In particular:
- `type=datetime.timedelta` keeps its current behaviour, so it is **not** mapped to `Duration`.
- No existing type, message, help output or exit code is modified.

## Requirements

**REQ-1: Public API.**
- A new class `Duration` is defined in `click.types` and exported from the top-level package as `click.Duration`. It subclasses `click.ParamType`.
- Constructor signature: `Duration(min: datetime.timedelta | None = None, max: datetime.timedelta | None = None)`.
- Both arguments are stored unchanged as the attributes `min` and `max`.
- The class attribute `name` is `"duration"`.
- `to_info_dict()` returns exactly `{"param_type": "Duration", "name": "duration", "min": <min>, "max": <max>}`, where `<min>` and `<max>` are the stored values (a `timedelta` or `None`).
- `repr()` depends on the bounds:
  - With no bounds, it is exactly `Duration`.
  - With at least one bound, it is `<Duration RANGE>`, where `RANGE` is the range description from REQ-6. Example: `<Duration 1m<=x<=2h>`.

**REQ-2: Accepted syntax.** A string is a valid duration when it **fully** matches this grammar:
- It is a sequence of one or more components.
- Each component is one or more ASCII digits `0`–`9` followed immediately by a unit letter.
- The unit letters are lowercase `d` (days, 86400 seconds), `h` (hours, 3600 seconds), `m` (minutes, 60 seconds) and `s` (seconds).
- Each unit may appear at most once.
- Units must appear in the order `d`, `h`, `m`, `s`. Any unit may be omitted, but the units that are present must keep that relative order.
- Leading zeros are allowed (`"05m"`).
- A component's number is not limited by the next larger unit. For example, `"90m"`, `"25h"` and `"3600s"` are all valid.

`convert` returns a `datetime.timedelta` equal to the sum of the components. Examples:
- `"0s"` gives `timedelta(0)`.
- `"1h30m"` gives `timedelta(seconds=5400)`.
- `"1d2h3m4s"` gives `timedelta(days=1, hours=2, minutes=3, seconds=4)`.

**REQ-3: Malformed input.** Any string that does not fully match REQ-2 is malformed. This includes:
- the empty string;
- a bare number with no unit (`"90"`);
- an unknown or uppercase unit (`"1x"`, `"1H"`);
- a sign (`"-1h"`, `"+1h"`);
- a decimal point (`"1.5h"`);
- any whitespace anywhere, including leading or trailing whitespace (`" 1h"`, `"1h 30m"`);
- a repeated unit (`"1h2h"`);
- units out of order (`"30m1h"`);
- a unit with no number (`"h"`).

A string is also malformed when it matches the grammar but its total cannot be represented as a `datetime.timedelta`. For example, `"1000000000d"` is malformed.

For a malformed value, `convert` fails through `self.fail(...)`, which raises `click.BadParameter`. The message is exactly:

`{value!r} is not a valid duration.`

Here `{value!r}` is the `repr()` of the value exactly as it was received, before any processing. Example: `'1x' is not a valid duration.`

**REQ-4: Non-string input.**
- If the value is already a `datetime.timedelta`, it is returned unchanged. No bounds check is performed on it.
- Any other non-string value is converted with `str()` and then parsed as in REQ-2.
- If that string is malformed, the message from REQ-3 uses the `repr()` of the **original** value. For example, the integer `90` gives `90 is not a valid duration.`

**REQ-5: Bounds.**
- Bounds are inclusive. A parsed duration `v` is accepted when both of these hold:
  - `min is None or v >= min`
  - `max is None or v <= max`
- A value exactly equal to a bound is accepted.
- Otherwise `convert` raises `click.BadParameter` with exactly this message:

  `{value} is not in the range {range}.`

  - `{value}` is the canonical format (REQ-6) of the parsed duration, not the original text. For example, input `"90m"` with `max=timedelta(hours=1)` gives `1h30m is not in the range x<=1h.`
  - `{range}` is the range description (REQ-6).

**REQ-6: Canonical format and range description.**

*Canonical format of a timedelta.* Let `total` be its whole number of seconds. Split `total` into days, hours (0–23), minutes (0–59) and seconds (0–59). Write each non-zero part as `<n>d`, `<n>h`, `<n>m` or `<n>s`, in that order, with no separators. If every part is zero, write `0s`. Examples:
- 5400 seconds gives `1h30m`.
- 90 seconds gives `1m30s`.
- 2 days gives `2d`.
- 86401 seconds gives `1d1s`.

*Range description.*

| Bounds set | Description |
|---|---|
| only `min` | `x>={min}` |
| only `max` | `x<={max}` |
| both | `{min}<=x<={max}` |

In each case the bounds are written in canonical format. Example: `1m<=x<=2h`.

**REQ-7: Validation of bounds at construction.** The constructor checks its arguments in the order below and raises on the first problem found:
1. `min` is checked, then `max`. Each must be `None` or a `datetime.timedelta`. Otherwise it raises `TypeError("Duration bounds must be datetime.timedelta or None.")`.
2. `min` is checked, then `max`. Each non-`None` bound must be non-negative and have `microseconds == 0`. Otherwise it raises `ValueError("Duration bounds must be non-negative whole seconds.")`.
3. If both bounds are set and `min > max`, it raises `ValueError("min must not be greater than max.")`.

`min == max` is allowed. In that case only that exact duration is accepted.

**REQ-8: Order of checks in `convert`.** Malformed-input checking (REQ-3) always happens first. A malformed value always reports the REQ-3 message, even when bounds are configured. The range check (REQ-5) is applied only to successfully parsed values.

**REQ-9: Command-line use.** `Duration()` works as the `type=` of options and arguments, including defaults given as strings and values from environment variables, which are parsed the same way.

When conversion fails during command-line processing:
- the command exits with code 2;
- the output contains click's usual usage-error line, `Error: Invalid value for '<param>': <message>`.

Example: `Error: Invalid value for '--timeout': '1x' is not a valid duration.`

## Examples

```python
import datetime
import click

d = click.Duration()
print(d.convert("1h30m", None, None))     # 1:30:00
print(d.convert("90s", None, None))       # 0:01:30
print(d.convert("2d", None, None))        # 2 days, 0:00:00
print(d.convert("0s", None, None))        # 0:00:00
print(repr(d))                            # Duration

try:
    d.convert("30m1h", None, None)
except click.BadParameter as e:
    print(e.message)                      # '30m1h' is not a valid duration.

r = click.Duration(min=datetime.timedelta(minutes=1), max=datetime.timedelta(hours=2))
print(repr(r))                            # <Duration 1m<=x<=2h>
print(r.convert("2h", None, None))        # 2:00:00
try:
    r.convert("30s", None, None)
except click.BadParameter as e:
    print(e.message)                      # 30s is not in the range 1m<=x<=2h.
try:
    click.Duration(max=datetime.timedelta(hours=1)).convert("90m", None, None)
except click.BadParameter as e:
    print(e.message)                      # 1h30m is not in the range x<=1h.
try:
    r.convert("1.5h", None, None)
except click.BadParameter as e:
    print(e.message)                      # '1.5h' is not a valid duration.
```

```python
import click

@click.command()
@click.option("--timeout", type=click.Duration(), default="30s")
def cli(timeout):
    click.echo(f"timeout={timeout}")
```

Running this command with different arguments:

| Arguments | Output | Exit code |
|---|---|---|
| (none) | `timeout=0:00:30` | 0 |
| `--timeout 1m30s` | `timeout=0:01:30` | 0 |
| `--timeout 1x` | output contains `Error: Invalid value for '--timeout': '1x' is not a valid duration.` | 2 |
