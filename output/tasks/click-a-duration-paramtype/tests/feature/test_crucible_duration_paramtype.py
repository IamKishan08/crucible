import datetime

import pytest

import click
from click.testing import CliRunner

td = datetime.timedelta


def _fail_msg(t, value):
    with pytest.raises(click.BadParameter) as e:
        t.convert(value, None, None)
    return e.value.message


def test_req1_constructor_attributes_and_validation():
    from click.types import Duration

    assert click.Duration is Duration
    assert Duration.name == "duration"
    assert issubclass(Duration, click.ParamType)

    d = Duration()
    assert d.min is None and d.max is None
    assert d.min_open is False and d.max_open is False

    d = Duration(min=td(minutes=1), max=td(hours=2), min_open=True, max_open=True)
    assert d.min == td(minutes=1)
    assert d.max == td(hours=2)
    assert d.min_open is True and d.max_open is True

    # (a) type errors
    with pytest.raises(TypeError) as e:
        Duration(min=5)
    assert str(e.value) == "Duration bounds must be datetime.timedelta or None."
    with pytest.raises(TypeError) as e:
        Duration(max="1h")
    assert str(e.value) == "Duration bounds must be datetime.timedelta or None."
    # (a) checked before (b)
    with pytest.raises(TypeError):
        Duration(min=td(seconds=-1), max=60)

    # (b) negative bounds
    with pytest.raises(ValueError) as e:
        Duration(min=td(seconds=-1))
    assert str(e.value) == "Duration bounds must not be negative."
    # (b) checked before (c): min > max and max negative
    with pytest.raises(ValueError) as e:
        Duration(min=td(seconds=1), max=td(seconds=-1))
    assert str(e.value) == "Duration bounds must not be negative."

    # (c) min > max, checked before (d)
    with pytest.raises(ValueError) as e:
        Duration(min=td(hours=2), max=td(hours=1), min_open=True)
    assert str(e.value) == "min must not be greater than max."

    # (d) empty range
    with pytest.raises(ValueError) as e:
        Duration(min=td(hours=1), max=td(hours=1), min_open=True)
    assert str(e.value) == "Duration range is empty."
    with pytest.raises(ValueError) as e:
        Duration(min=td(hours=1), max=td(hours=1), max_open=True)
    assert str(e.value) == "Duration range is empty."

    # min == max closed is allowed
    d = Duration(min=td(hours=1), max=td(hours=1))
    assert d.convert("1h", None, None) == td(hours=1)

    # open flags ignored when the corresponding bound is None
    d = Duration(min_open=True, max_open=True)
    assert d.convert("0s", None, None) == td(0)
    d = Duration(max=td(0), min_open=True)
    assert d.convert("0s", None, None) == td(0)


def test_req2_non_string_input():
    from click.types import Duration

    t = Duration()
    v = td(minutes=5)
    assert t.convert(v, None, None) is v
    neg = td(seconds=-5)
    assert t.convert(neg, None, None) is neg

    bounded = Duration(min=td(minutes=1), max=td(hours=2))
    v2 = td(hours=2)
    assert bounded.convert(v2, None, None) is v2

    assert _fail_msg(t, 90) == "90 is not a valid duration."
    assert _fail_msg(t, 1.5) == "1.5 is not a valid duration."
    assert _fail_msg(t, b"1h") == "b'1h' is not a valid duration."
    assert _fail_msg(t, None) == "None is not a valid duration."


def test_req3_parses_valid_strings():
    from click.types import Duration

    t = Duration()
    assert t.convert("90s", None, None) == td(seconds=90)
    assert t.convert("1h30m", None, None) == td(seconds=5400)
    assert t.convert("1w2d", None, None) == td(days=9)
    assert t.convert("0s", None, None) == td(0)
    assert t.convert("0w0d", None, None) == td(0)
    assert t.convert("007s", None, None) == td(seconds=7)
    assert t.convert("  2h ", None, None) == td(hours=2)
    assert t.convert("1w5m", None, None) == td(weeks=1, minutes=5)
    assert t.convert("1w1d1h1m1s", None, None) == td(
        weeks=1, days=1, hours=1, minutes=1, seconds=1
    )
    assert t.convert("90m", None, None) == td(minutes=90)
    assert _fail_msg(t, "") == "Duration cannot be empty."
    assert _fail_msg(t, "   ") == "Duration cannot be empty."


def test_req3_all_parameter_sources():
    seen = {}

    @click.command()
    @click.option("--t", type=click.Duration(), default="90s")
    @click.option("--m", type=click.Duration(), multiple=True, envvar="DUR_M")
    @click.option("--e", type=click.Duration(), envvar="DUR_E")
    def cli(t, m, e):
        seen["t"] = t
        seen["m"] = m
        seen["e"] = e

    runner = CliRunner()
    r = runner.invoke(cli, ["--t", "1h30m"])
    assert r.exit_code == 0, r.output
    assert seen["t"] == td(seconds=5400)

    r = runner.invoke(cli, [])
    assert r.exit_code == 0, r.output
    assert seen["t"] == td(seconds=90)

    r = runner.invoke(cli, [], env={"DUR_M": "1m 2h", "DUR_E": "1h30m"})
    assert r.exit_code == 0, r.output
    assert seen["m"] == (td(minutes=1), td(hours=2))
    assert seen["e"] == td(seconds=5400)

    r = runner.invoke(cli, [], default_map={"t": "5m"})
    assert r.exit_code == 0, r.output
    assert seen["t"] == td(minutes=5)


def test_req4_grammar_errors():
    from click.types import Duration

    t = Duration()
    cases = {
        "-5m": "'-5m' is not a valid duration: expected a number at position 0.",
        "5ms": "'5ms' is not a valid duration: expected a number at position 2.",
        "90": "'90' is not a valid duration: missing unit after '90'.",
        "1h30": "'1h30' is not a valid duration: missing unit after '30'.",
        "1.5h": "'1.5h' is not a valid duration: unknown unit '.'.",
        "1H": "'1H' is not a valid duration: unknown unit 'H'.",
        "5x": "'5x' is not a valid duration: unknown unit 'x'.",
        "1h2m1h": "'1h2m1h' is not a valid duration: unit 'h' repeated.",
        "1h2h": "'1h2h' is not a valid duration: unit 'h' repeated.",
        "1s1s": "'1s1s' is not a valid duration: unit 's' repeated.",
        "30m1h": "'30m1h' is not a valid duration: unit 'h' must come before 'm'.",
        "1s1w": "'1s1w' is not a valid duration: unit 'w' must come before 's'.",
        " 90 ": "'90' is not a valid duration: missing unit after '90'.",
    }
    for value, msg in cases.items():
        assert _fail_msg(t, value) == msg, value

    assert (
        _fail_msg(t, "99999999999999999999w")
        == "'99999999999999999999w' is not a valid duration: value too large."
    )


def test_req5_bounds_checking():
    from click.types import Duration

    t = Duration(min=td(minutes=1), max=td(hours=2))
    assert t.convert("1m", None, None) == td(minutes=1)
    assert t.convert("2h", None, None) == td(hours=2)
    assert _fail_msg(t, "59s") == "59s is shorter than the minimum of 1m."
    assert _fail_msg(t, "2h1s") == "2h1s is longer than the maximum of 2h."
    assert _fail_msg(t, td(hours=3)) == "3h is longer than the maximum of 2h."

    t = Duration(max=td(hours=1), max_open=True)
    assert _fail_msg(t, "60m") == "1h must be shorter than 1h."
    assert t.convert("59m59s", None, None) == td(minutes=59, seconds=59)

    t = Duration(min=td(minutes=1), min_open=True)
    assert _fail_msg(t, "60s") == "1m must be longer than 1m."
    assert _fail_msg(t, "30s") == "30s must be longer than 1m."
    assert t.convert("61s", None, None) == td(seconds=61)

    t = Duration(min=td(0))
    assert (
        _fail_msg(t, td(seconds=-5))
        == "-1 day, 23:59:55 is shorter than the minimum of 0s."
    )
    assert t.convert("0s", None, None) == td(0)

    @click.command()
    @click.option(
        "--timeout",
        type=click.Duration(max=td(hours=2)),
        default=td(seconds=90),
        show_default=True,
    )
    def cli(timeout):
        click.echo(repr(timeout))

    runner = CliRunner()
    r1 = runner.invoke(cli, ["--timeout", "1h30m"])
    assert r1.exit_code == 0
    assert r1.output == "datetime.timedelta(seconds=5400)\n"
    r2 = runner.invoke(cli, ["--timeout", "3h"])
    assert r2.exit_code == 2
    assert r2.output.endswith(
        "Error: Invalid value for '--timeout': 3h is longer than the maximum of 2h.\n"
    )


def test_req6_format():
    from click.types import Duration

    assert Duration.format(td(seconds=90)) == "1m30s"
    assert Duration.format(td(days=9, hours=1)) == "1w2d1h"
    assert Duration.format(td(hours=2)) == "2h"
    assert Duration.format(td(0)) == "0s"
    assert Duration.format(td(seconds=90, microseconds=500000)) == "1m30s"
    assert Duration.format(td(microseconds=1)) == "0s"
    assert Duration.format(td(weeks=2, seconds=1)) == "2w1s"
    assert Duration.format(td(days=1, hours=2, minutes=3, seconds=4)) == "1d2h3m4s"
    assert Duration().format(td(minutes=60)) == "1h"

    with pytest.raises(ValueError) as e:
        Duration.format(td(seconds=-1))
    assert str(e.value) == "Cannot format a negative duration."


def test_req7_info_dict_and_metavar():
    from click.types import Duration

    assert Duration(min=td(minutes=1)).to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": 60.0,
        "max": None,
        "min_open": False,
        "max_open": False,
    }
    info = Duration(min=td(0), max=td(hours=1), max_open=True).to_info_dict()
    assert info == {
        "param_type": "Duration",
        "name": "duration",
        "min": 0.0,
        "max": 3600.0,
        "min_open": False,
        "max_open": True,
    }
    assert isinstance(info["max"], float)

    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    r = CliRunner().invoke(cli, ["--help"])
    assert "--timeout DURATION" in r.output


def test_req8_convert_type_inference():
    from click.types import Duration, convert_type

    d = convert_type(datetime.timedelta)
    assert isinstance(d, Duration)
    assert d.min is None and d.max is None
    assert convert_type(datetime.timedelta) is not convert_type(datetime.timedelta)

    assert isinstance(convert_type(None, default=td(seconds=5)), Duration)

    # existing tuple-inference rules: a flat sequence default infers the
    # type of its first element, a sequence of tuples infers a Tuple type
    assert isinstance(convert_type(None, default=(td(1), td(2))), Duration)
    assert isinstance(convert_type(None, default=[td(1)]), Duration)
    tup = convert_type(None, default=((td(1), td(2)),))
    assert isinstance(tup, click.Tuple)
    assert len(tup.types) == 2
    assert all(isinstance(x, Duration) for x in tup.types)

    # other inference unchanged
    assert convert_type(int) is click.INT
    assert convert_type(None, default=1) is click.INT
    assert convert_type(None, default="x") is click.STRING
    assert convert_type(None, default=1.5) is click.FLOAT

    seen = {}

    @click.command()
    @click.option("--t", default=td(seconds=90))
    @click.option("--u", type=datetime.timedelta)
    def cli(t, u):
        seen["t"] = t
        seen["u"] = u

    runner = CliRunner()
    r = runner.invoke(cli, ["--t", "5m", "--u", "1h30m"])
    assert r.exit_code == 0, r.output
    assert seen["t"] == td(minutes=5)
    assert seen["u"] == td(seconds=5400)
    assert isinstance(cli.params[0].type, Duration)
    assert isinstance(cli.params[1].type, Duration)

    r = runner.invoke(cli, ["--t", "5x"])
    assert r.exit_code == 2
    assert "'5x' is not a valid duration: unknown unit 'x'." in r.output


def test_req9_help_default_rendering():
    @click.command()
    @click.option(
        "--timeout",
        type=click.Duration(max=td(hours=2)),
        default=td(seconds=90),
        show_default=True,
    )
    def cli(timeout):
        pass

    runner = CliRunner()
    r3 = runner.invoke(cli, ["--help"])
    assert r3.output == (
        "Usage: cli [OPTIONS]\n\nOptions:\n"
        "  --timeout DURATION  [default: 1m30s]\n"
        "  --help              Show this message and exit.\n"
    )

    # default_map takes precedence, both timedelta and string values
    r = runner.invoke(cli, ["--help"], default_map={"timeout": td(minutes=5)})
    assert "[default: 5m]" in r.output
    r = runner.invoke(cli, ["--help"], default_map={"timeout": "5m"})
    assert "[default: 5m]" in r.output

    @click.command()
    @click.option(
        "--m",
        type=click.Duration(),
        multiple=True,
        default=(td(minutes=1), td(hours=2)),
        show_default=True,
    )
    @click.option("--s", type=click.Duration(), default="90s", show_default=True)
    @click.option(
        "--c", type=click.Duration(), default=lambda: td(1), show_default=True
    )
    @click.option(
        "--o", type=click.Duration(), default=td(seconds=90), show_default="soon"
    )
    @click.option("--n", type=click.Duration(), default=td(seconds=-5), show_default=True)
    @click.option("--h", type=click.Duration(), default=td(seconds=90))
    @click.option("--x", type=click.STRING, default=td(seconds=90), show_default=True)
    def cli2(m, s, c, o, n, h, x):
        pass

    out = runner.invoke(cli2, ["--help"]).output
    assert "[default: 1m, 2h]" in out
    assert "[default: 90s]" in out
    assert "(dynamic)" in out
    # a show_default string still overrides the display (existing rendering)
    assert "[default: (soon)]" in out
    assert "[default: -1 day, 23:59:55]" in out
    assert "[default: 0:01:30]" in out  # non-Duration option unchanged
    assert "1m30s" not in out  # --h hidden, --o overridden

    @click.command(context_settings={"show_default": True})
    @click.option("--t", type=click.Duration(), default=td(hours=2))
    def cli3(t):
        pass

    assert "[default: 2h]" in runner.invoke(cli3, ["--help"]).output


def test_req10_prompt_default_rendering():
    @click.command()
    def cli():
        v = click.prompt("Timeout", default=td(seconds=90))
        click.echo(repr(v))

    runner = CliRunner()
    r = runner.invoke(cli, input="\n")
    assert r.exit_code == 0, r.output
    assert r.output == "Timeout [1m30s]: \ndatetime.timedelta(seconds=90)\n"

    r = runner.invoke(cli, input="2h\n")
    assert r.exit_code == 0, r.output
    assert r.output.startswith("Timeout [1m30s]: ")
    assert r.output.endswith("datetime.timedelta(seconds=7200)\n")

    @click.command()
    def cli_hidden():
        v = click.prompt("Timeout", default=td(seconds=90), show_default=False)
        click.echo(repr(v))

    r = runner.invoke(cli_hidden, input="\n")
    assert r.output == "Timeout: \ndatetime.timedelta(seconds=90)\n"

    @click.command()
    def cli_int():
        v = click.prompt("Count", default=5)
        click.echo(repr(v))

    r = runner.invoke(cli_int, input="\n")
    assert r.output == "Count [5]: \n5\n"
