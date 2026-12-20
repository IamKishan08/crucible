import datetime

import pytest

import click
from click.testing import CliRunner

td = datetime.timedelta


def _fail_message(dtype, value):
    with pytest.raises(click.BadParameter) as exc_info:
        dtype.convert(value, None, None)
    return exc_info.value.message


def test_req1_constructor_export_and_validation():
    from click import Duration
    from click.types import Duration as TypesDuration

    assert Duration is TypesDuration
    assert click.Duration is TypesDuration
    assert issubclass(Duration, click.ParamType)
    assert Duration.name == "duration"

    d = Duration()
    assert d.min is None
    assert d.max is None

    lo, hi = td(seconds=10), td(hours=1)
    d2 = Duration(min=lo, max=hi)
    assert d2.min == lo
    assert d2.max == hi
    d3 = Duration(max=hi)
    assert d3.min is None and d3.max == hi
    d4 = Duration(min=lo)
    assert d4.min == lo and d4.max is None

    # equal bounds are allowed
    d5 = Duration(min=lo, max=lo)
    assert d5.min == d5.max == lo

    with pytest.raises(ValueError) as exc_info:
        Duration(min=hi, max=lo)
    assert str(exc_info.value) == "min must not be greater than max"


def test_req2_parses_valid_strings():
    from click import Duration

    d = Duration()
    cases = {
        "1h30m": td(hours=1, minutes=30),
        "30m1h": td(hours=1, minutes=30),
        "0s": td(0),
        "1w2d3h4m5s": td(days=9, seconds=11045),
        "5s4m3h2d1w": td(days=9, seconds=11045),
        "90s": td(seconds=90),
        "90m": td(minutes=90),
        "2w": td(weeks=2),
        "3d": td(days=3),
        "007m": td(minutes=7),
        "  1h30m  ": td(hours=1, minutes=30),
        "\t45s\n": td(seconds=45),
    }
    for value, expected in cases.items():
        rv = d.convert(value, None, None)
        assert isinstance(rv, datetime.timedelta), value
        assert rv == expected, value


def test_req3_empty_and_format_errors():
    from click import Duration

    d = Duration()
    for value in ["", "   ", "\t\n "]:
        assert _fail_message(d, value) == "Duration must not be empty."

    suffix = " is not a valid duration. Expected a format like '1h30m'."
    for value in [
        "90",
        "1.5h",
        "-5s",
        "+5s",
        "1h 30m",
        "h",
        "1h,30m",
        "1h30",
        "1h-30m",
    ]:
        assert _fail_message(d, value) == f"{value!r}{suffix}", value

    # repr of the original, unstripped input
    value = "  1.5h "
    assert _fail_message(d, value) == f"{value!r}{suffix}"
    assert _fail_message(d, value) == "'  1.5h ' is not a valid duration. Expected a format like '1h30m'."


def test_req4_unit_errors_order_and_overflow():
    from click import Duration

    d = Duration()
    supported = " Supported units: w, d, h, m, s."
    assert _fail_message(d, "5ms") == "'5ms' contains unknown unit 'ms'." + supported
    assert _fail_message(d, "2H") == "'2H' contains unknown unit 'H'." + supported
    assert _fail_message(d, "3x") == "'3x' contains unknown unit 'x'." + supported
    assert _fail_message(d, "1hours") == "'1hours' contains unknown unit 'hours'." + supported
    assert _fail_message(d, "1h2D") == "'1h2D' contains unknown unit 'D'." + supported

    assert _fail_message(d, "1h2h") == "'1h2h' repeats unit 'h'."
    assert _fail_message(d, "1s2m3s") == "'1s2m3s' repeats unit 's'."

    # left to right, first problem wins
    assert _fail_message(d, "1h2h3x") == "'1h2h3x' repeats unit 'h'."
    assert _fail_message(d, "3x1h2h") == "'3x1h2h' contains unknown unit 'x'." + supported

    # unstripped repr is used in unit errors too
    assert _fail_message(d, " 1h2h ") == "' 1h2h ' repeats unit 'h'."

    big = "99999999999999999999w"
    assert _fail_message(d, big) == f"{big!r} is too large."


def test_req5_non_string_input():
    from click import Duration

    d = Duration()
    value = td(minutes=5)
    assert d.convert(value, None, None) is value

    assert _fail_message(d, 90) == "'90' is not a valid duration. Expected a format like '1h30m'."

    class Custom:
        def __str__(self):
            return "2m3s"

    assert d.convert(Custom(), None, None) == td(minutes=2, seconds=3)

    # timedelta passthrough still applies bounds
    bounded = Duration(max=td(minutes=5))
    same = td(minutes=5)
    assert bounded.convert(same, None, None) is same
    assert (
        _fail_message(bounded, td(minutes=6))
        == "0:06:00 is not in the range x<=0:05:00."
    )


def test_req6_bounds_messages_and_inclusive():
    from click import Duration

    both = Duration(min=td(seconds=10), max=td(hours=1))
    assert _fail_message(both, "5s") == "0:00:05 is not in the range 0:00:10<=x<=1:00:00."
    assert _fail_message(both, "2h") == "2:00:00 is not in the range 0:00:10<=x<=1:00:00."
    assert both.convert("10s", None, None) == td(seconds=10)
    assert both.convert("1h", None, None) == td(hours=1)
    assert both.convert("60m", None, None) == td(hours=1)
    assert both.convert("30m", None, None) == td(minutes=30)

    only_min = Duration(min=td(seconds=10))
    assert _fail_message(only_min, "5s") == "0:00:05 is not in the range x>=0:00:10."
    assert only_min.convert("10s", None, None) == td(seconds=10)
    assert only_min.convert("52w", None, None) == td(weeks=52)

    only_max = Duration(max=td(minutes=5))
    assert _fail_message(only_max, "301s") == "0:05:01 is not in the range x<=0:05:00."
    assert only_max.convert("300s", None, None) == td(minutes=5)
    assert only_max.convert("0s", None, None) == td(0)


def test_req7_info_dict_and_convert_type():
    from click import Duration

    assert Duration(max=td(hours=1)).to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": None,
        "max": td(seconds=3600),
    }
    assert Duration().to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": None,
        "max": None,
    }
    assert Duration(min=td(seconds=1), max=td(days=1)).to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": td(seconds=1),
        "max": td(days=1),
    }

    guessed = click.types.convert_type(None, td(hours=1))
    assert not isinstance(guessed, Duration)


def test_req7_cli_integration_default_envvar_help_prompt_errors():
    from click import Duration

    @click.command()
    @click.option("--timeout", type=Duration(), default="1h", envvar="TIMEOUT")
    def cli(timeout):
        click.echo(repr(timeout))

    r = CliRunner()
    result = r.invoke(cli, ["--timeout", "1w2d3h4m5s"])
    assert result.exit_code == 0, result.output
    assert result.output == "datetime.timedelta(days=9, seconds=11045)\n"

    result = r.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "datetime.timedelta(seconds=3600)\n"

    result = r.invoke(cli, [], env={"TIMEOUT": "90s"})
    assert result.exit_code == 0, result.output
    assert result.output == "datetime.timedelta(seconds=90)\n"

    result = r.invoke(cli, [], env={"TIMEOUT": "1h2h"})
    assert result.exit_code == 2
    assert "'1h2h' repeats unit 'h'." in result.output

    result = r.invoke(cli, ["--timeout", "1h2h"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '--timeout': '1h2h' repeats unit 'h'.\n"
    )

    result = r.invoke(cli, ["--timeout", "5ms"])
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--timeout': '5ms' contains unknown unit 'ms'."
        in result.output
    )

    result = r.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "--timeout DURATION" in result.output

    @click.command()
    @click.option("--wait", type=Duration(), prompt=True)
    def prompted(wait):
        click.echo(repr(wait))

    result = r.invoke(prompted, [], input="1h30m\n")
    assert result.exit_code == 0, result.output
    assert "datetime.timedelta(seconds=5400)" in result.output
