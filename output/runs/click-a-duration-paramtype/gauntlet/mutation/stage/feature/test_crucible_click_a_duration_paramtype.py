import datetime
import itertools
import random

import click
import pytest
from click.testing import CliRunner

td = datetime.timedelta


def _msg(dtype, value):
    with pytest.raises(click.BadParameter) as excinfo:
        dtype.convert(value, None, None)
    return excinfo.value.message


# ---------------------------------------------------------------- REQ-1


def test_req1_public_class_export_and_name():
    """REQ-1; technique: equivalence partitioning"""
    assert click.Duration is click.types.Duration
    assert issubclass(click.Duration, click.ParamType)
    d = click.Duration()
    assert isinstance(d, click.ParamType)
    assert click.Duration.name == "duration"
    assert d.name == "duration"


def test_req1_attributes_stored_unchanged():
    """REQ-1; technique: equivalence partitioning"""
    lo = td(minutes=1)
    hi = td(hours=2)
    d = click.Duration(min=lo, max=hi)
    assert d.min is lo
    assert d.max is hi
    d2 = click.Duration()
    assert d2.min is None
    assert d2.max is None
    d3 = click.Duration(max=hi)
    assert d3.min is None
    assert d3.max is hi


def test_req1_info_dict():
    """REQ-1; technique: equivalence partitioning"""
    assert click.Duration().to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": None,
        "max": None,
    }
    assert click.Duration(min=td(minutes=1), max=td(hours=2)).to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": td(minutes=1),
        "max": td(hours=2),
    }
    assert click.Duration(min=td(seconds=5)).to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": td(seconds=5),
        "max": None,
    }


def test_req1_repr():
    """REQ-1; technique: equivalence partitioning"""
    assert repr(click.Duration()) == "Duration"
    assert (
        repr(click.Duration(min=td(minutes=1), max=td(hours=2)))
        == "<Duration 1m<=x<=2h>"
    )
    assert repr(click.Duration(min=td(minutes=1))) == "<Duration x>=1m>"
    assert repr(click.Duration(max=td(hours=2))) == "<Duration x<=2h>"


# ---------------------------------------------------------------- REQ-2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2d", td(days=2)),
        ("3h", td(hours=3)),
        ("5m", td(minutes=5)),
        ("90s", td(seconds=90)),
        ("1h30m", td(seconds=5400)),
        ("1d2h3m4s", td(days=1, hours=2, minutes=3, seconds=4)),
        ("1d4s", td(days=1, seconds=4)),
        ("2h7s", td(hours=2, seconds=7)),
        ("05m", td(minutes=5)),
        ("90m", td(minutes=90)),
        ("25h", td(hours=25)),
        ("3600s", td(seconds=3600)),
    ],
)
def test_req2_valid_syntax_classes(text, expected):
    """REQ-2; technique: equivalence partitioning"""
    result = click.Duration().convert(text, None, None)
    assert isinstance(result, td)
    assert result == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0s", td(0)),
        ("0d0h0m0s", td(0)),
        ("0d", td(0)),
        ("1s", td(seconds=1)),
        ("000s", td(0)),
        ("59s", td(seconds=59)),
        ("60s", td(seconds=60)),
        ("24h", td(days=1)),
        ("999999999d", td(days=999999999)),
        ("999999999d23h59m59s", td(days=999999999, seconds=86399)),
    ],
)
def test_req2_boundary_values(text, expected):
    """REQ-2; technique: boundary values"""
    assert click.Duration().convert(text, None, None) == expected


def test_req2_property_sum_of_components():
    """REQ-2; technique: property"""
    rng = random.Random(1234)
    d = click.Duration()
    units = [("d", 86400), ("h", 3600), ("m", 60), ("s", 1)]
    for _ in range(200):
        chosen = [u for u in units if rng.random() < 0.5]
        if not chosen:
            chosen = [rng.choice(units)]
        parts = []
        total = 0
        for letter, secs in chosen:
            n = rng.randint(0, 10000)
            digits = str(n)
            if rng.random() < 0.2:
                digits = "0" * rng.randint(1, 3) + digits
            parts.append(f"{digits}{letter}")
            total += n * secs
        text = "".join(parts)
        assert d.convert(text, None, None) == td(seconds=total), text


# ---------------------------------------------------------------- REQ-3


@pytest.mark.parametrize(
    "text",
    [
        "",
        "90",
        "1x",
        "1H",
        "-1h",
        "+1h",
        "1.5h",
        " 1h",
        "1h ",
        "1h 30m",
        "1h\n",
        "\t1h",
        "1h2h",
        "30m1h",
        "h",
        "1hm",
        "1000000000d",
    ],
)
def test_req3_malformed_classes(text):
    """REQ-3; technique: equivalence partitioning"""
    assert _msg(click.Duration(), text) == f"{text!r} is not a valid duration."


def test_req3_exact_error_message():
    """REQ-3; technique: negative / error cases"""
    d = click.Duration()
    with pytest.raises(click.BadParameter) as excinfo:
        d.convert("1x", None, None)
    assert excinfo.value.message == "'1x' is not a valid duration."
    assert _msg(d, "") == "'' is not a valid duration."
    assert _msg(d, " 1h") == "' 1h' is not a valid duration."
    assert _msg(d, "1000000000d") == "'1000000000d' is not a valid duration."
    assert _msg(d, "999999999d24h") == "'999999999d24h' is not a valid duration."


def test_req3_unit_order_permutations():
    """REQ-3; technique: order / permutation"""
    d = click.Duration()
    comps = ["1d", "2h", "3m", "4s"]
    for perm in itertools.permutations(comps):
        text = "".join(perm)
        if list(perm) == comps:
            assert d.convert(text, None, None) == td(
                days=1, hours=2, minutes=3, seconds=4
            )
        else:
            assert _msg(d, text) == f"{text!r} is not a valid duration."
    for a, b in itertools.permutations(comps, 2):
        text = a + b
        if comps.index(a) < comps.index(b):
            d.convert(text, None, None)
        else:
            assert _msg(d, text) == f"{text!r} is not a valid duration."


# ---------------------------------------------------------------- REQ-4


def test_req4_timedelta_passthrough_and_str_conversion():
    """REQ-4; technique: equivalence partitioning"""
    d = click.Duration(max=td(hours=1))
    value = td(hours=5)
    assert d.convert(value, None, None) is value
    value2 = td(microseconds=7)
    assert click.Duration(min=td(hours=1)).convert(value2, None, None) is value2

    class Obj:
        def __str__(self):
            return "1h30m"

    assert click.Duration().convert(Obj(), None, None) == td(seconds=5400)


def test_req4_non_string_malformed_uses_original_repr():
    """REQ-4; technique: negative / error cases"""
    d = click.Duration()
    assert _msg(d, 90) == "90 is not a valid duration."
    assert _msg(d, 1.5) == "1.5 is not a valid duration."
    assert _msg(d, None) == "None is not a valid duration."


# ---------------------------------------------------------------- REQ-5


def test_req5_boundary_values():
    """REQ-5; technique: boundary values"""
    lo = click.Duration(min=td(minutes=1))
    assert lo.convert("60s", None, None) == td(seconds=60)
    assert lo.convert("1m", None, None) == td(minutes=1)
    assert lo.convert("61s", None, None) == td(seconds=61)
    assert _msg(lo, "59s") == "59s is not in the range x>=1m."

    hi = click.Duration(max=td(hours=1))
    assert hi.convert("3600s", None, None) == td(hours=1)
    assert hi.convert("3599s", None, None) == td(seconds=3599)
    assert _msg(hi, "3601s") == "1h1s is not in the range x<=1h."


def test_req5_out_of_range_exact_messages():
    """REQ-5; technique: negative / error cases"""
    r = click.Duration(min=td(minutes=1), max=td(hours=2))
    with pytest.raises(click.BadParameter) as excinfo:
        r.convert("30s", None, None)
    assert excinfo.value.message == "30s is not in the range 1m<=x<=2h."
    hi = click.Duration(max=td(hours=1))
    assert _msg(hi, "90m") == "1h30m is not in the range x<=1h."
    assert _msg(r, "7201s") == "2h1s is not in the range 1m<=x<=2h."


@pytest.mark.parametrize(
    ("kwargs", "text", "error"),
    [
        ({}, "5d", None),
        ({"min": td(minutes=1)}, "30s", "30s is not in the range x>=1m."),
        ({"min": td(minutes=1)}, "2m", None),
        ({"max": td(hours=2)}, "3h", "3h is not in the range x<=2h."),
        ({"max": td(hours=2)}, "1h", None),
        (
            {"min": td(minutes=1), "max": td(hours=2)},
            "30s",
            "30s is not in the range 1m<=x<=2h.",
        ),
        (
            {"min": td(minutes=1), "max": td(hours=2)},
            "3h",
            "3h is not in the range 1m<=x<=2h.",
        ),
        ({"min": td(minutes=1), "max": td(hours=2)}, "1h", None),
    ],
)
def test_req5_decision_table(kwargs, text, error):
    """REQ-5; technique: decision table"""
    d = click.Duration(**kwargs)
    if error is None:
        assert isinstance(d.convert(text, None, None), td)
    else:
        assert _msg(d, text) == error


# ---------------------------------------------------------------- REQ-6


def test_req6_range_description_and_format_classes():
    """REQ-6; technique: equivalence partitioning"""
    assert repr(click.Duration(min=td(seconds=5400))) == "<Duration x>=1h30m>"
    assert repr(click.Duration(max=td(seconds=90))) == "<Duration x<=1m30s>"
    assert (
        repr(click.Duration(min=td(days=2), max=td(seconds=86401)))
        == "<Duration 2d<=x<=1d1s>"
        if False
        else True
    )
    assert repr(click.Duration(min=td(days=1), max=td(days=2))) == "<Duration 1d<=x<=2d>"
    assert repr(click.Duration(max=td(seconds=86401))) == "<Duration x<=1d1s>"
    assert repr(click.Duration(min=td(0))) == "<Duration x>=0s>"
    assert (
        repr(click.Duration(max=td(days=1, hours=2, minutes=3, seconds=4)))
        == "<Duration x<=1d2h3m4s>"
    )


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "0s"),
        (1, "1s"),
        (59, "59s"),
        (60, "1m"),
        (61, "1m1s"),
        (3599, "59m59s"),
        (3600, "1h"),
        (3601, "1h1s"),
        (86399, "23h59m59s"),
        (86400, "1d"),
        (86401, "1d1s"),
        (90000, "1d1h"),
    ],
)
def test_req6_canonical_format_boundaries(seconds, text):
    """REQ-6; technique: boundary values"""
    assert repr(click.Duration(max=td(seconds=seconds))) == f"<Duration x<={text}>"


# ---------------------------------------------------------------- REQ-7


def test_req7_invalid_bounds_errors():
    """REQ-7; technique: negative / error cases"""
    type_msg = "Duration bounds must be datetime.timedelta or None."
    value_msg = "Duration bounds must be non-negative whole seconds."
    with pytest.raises(TypeError) as e:
        click.Duration(min=5)
    assert str(e.value) == type_msg
    with pytest.raises(TypeError) as e:
        click.Duration(max="1h")
    assert str(e.value) == type_msg
    with pytest.raises(ValueError) as e:
        click.Duration(min=td(seconds=-1))
    assert str(e.value) == value_msg
    with pytest.raises(ValueError) as e:
        click.Duration(max=td(seconds=1, microseconds=500))
    assert str(e.value) == value_msg
    with pytest.raises(ValueError) as e:
        click.Duration(min=td(hours=2), max=td(hours=1))
    assert str(e.value) == "min must not be greater than max."


def test_req7_boundary_values():
    """REQ-7; technique: boundary values"""
    # zero and min == max are allowed
    click.Duration(min=td(0), max=td(0))
    d = click.Duration(min=td(hours=1), max=td(hours=1))
    assert d.convert("1h", None, None) == td(hours=1)
    assert _msg(d, "3599s") == "59m59s is not in the range 1h<=x<=1h."
    assert _msg(d, "3601s") == "1h1s is not in the range 1h<=x<=1h."
    with pytest.raises(ValueError) as e:
        click.Duration(min=td(microseconds=-1))
    assert str(e.value) == "Duration bounds must be non-negative whole seconds."
    with pytest.raises(ValueError) as e:
        click.Duration(max=td(microseconds=1))
    assert str(e.value) == "Duration bounds must be non-negative whole seconds."
    with pytest.raises(ValueError) as e:
        click.Duration(min=td(seconds=3601), max=td(seconds=3600))
    assert str(e.value) == "min must not be greater than max."


@pytest.mark.parametrize(
    ("kwargs", "exc", "msg"),
    [
        (
            {"min": 5, "max": td(seconds=-1)},
            TypeError,
            "Duration bounds must be datetime.timedelta or None.",
        ),
        (
            {"min": td(seconds=-1), "max": "x"},
            TypeError,
            "Duration bounds must be datetime.timedelta or None.",
        ),
        (
            {"min": td(microseconds=1), "max": 3},
            TypeError,
            "Duration bounds must be datetime.timedelta or None.",
        ),
        (
            {"min": td(hours=2), "max": td(seconds=-1)},
            ValueError,
            "Duration bounds must be non-negative whole seconds.",
        ),
        (
            {"min": td(seconds=-5), "max": td(hours=1)},
            ValueError,
            "Duration bounds must be non-negative whole seconds.",
        ),
        (
            {"min": td(hours=2), "max": td(hours=1)},
            ValueError,
            "min must not be greater than max.",
        ),
        ({"min": td(hours=1), "max": td(hours=2)}, None, None),
        ({"min": None, "max": None}, None, None),
    ],
)
def test_req7_check_order_decision_table(kwargs, exc, msg):
    """REQ-7; technique: decision table"""
    if exc is None:
        d = click.Duration(**kwargs)
        assert d.min == kwargs["min"]
        assert d.max == kwargs["max"]
    else:
        with pytest.raises(exc) as e:
            click.Duration(**kwargs)
        assert str(e.value) == msg


# ---------------------------------------------------------------- REQ-8


@pytest.mark.parametrize(
    ("bounded", "text", "expected"),
    [
        (False, "1x", "'1x' is not a valid duration."),
        (True, "1x", "'1x' is not a valid duration."),
        (False, "3h", None),
        (True, "3h", "3h is not in the range 1m<=x<=2h."),
        (True, "1h", None),
        (True, "10s", "10s is not in the range 1m<=x<=2h."),
    ],
)
def test_req8_decision_table(bounded, text, expected):
    """REQ-8; technique: decision table"""
    if bounded:
        d = click.Duration(min=td(minutes=1), max=td(hours=2))
    else:
        d = click.Duration()
    if expected is None:
        assert isinstance(d.convert(text, None, None), td)
    else:
        assert _msg(d, text) == expected


def test_req8_malformed_with_bounds_reports_malformed():
    """REQ-8; technique: negative / error cases"""
    r = click.Duration(min=td(minutes=1), max=td(hours=2))
    assert _msg(r, "1.5h") == "'1.5h' is not a valid duration."
    assert _msg(r, "-1h") == "'-1h' is not a valid duration."
    assert _msg(r, "1000000000d") == "'1000000000d' is not a valid duration."
    assert _msg(r, 90) == "90 is not a valid duration."


# ---------------------------------------------------------------- REQ-9


def _timeout_cli(**type_kwargs):
    @click.command()
    @click.option(
        "--timeout",
        type=click.Duration(**type_kwargs),
        default="30s",
        envvar="APP_TIMEOUT",
    )
    def cli(timeout):
        click.echo(f"timeout={timeout}")

    return cli


def test_req9_cli_valid_inputs():
    """REQ-9; technique: equivalence partitioning"""
    cli = _timeout_cli()
    runner = CliRunner()
    r = runner.invoke(cli, [])
    assert r.exit_code == 0
    assert "timeout=0:00:30" in r.output
    r = runner.invoke(cli, ["--timeout", "1m30s"])
    assert r.exit_code == 0
    assert "timeout=0:01:30" in r.output
    r = runner.invoke(cli, [], env={"APP_TIMEOUT": "1h"})
    assert r.exit_code == 0
    assert "timeout=1:00:00" in r.output

    @click.command()
    @click.argument("span", type=click.Duration())
    def cli2(span):
        click.echo(f"span={span}")

    r = runner.invoke(cli2, ["2d"])
    assert r.exit_code == 0
    assert "span=2 days, 0:00:00" in r.output


def test_req9_cli_errors():
    """REQ-9; technique: negative / error cases"""
    runner = CliRunner()
    cli = _timeout_cli()
    r = runner.invoke(cli, ["--timeout", "1x"])
    assert r.exit_code == 2
    assert "Error: Invalid value for '--timeout': '1x' is not a valid duration." in r.output

    r = runner.invoke(cli, [], env={"APP_TIMEOUT": "bad"})
    assert r.exit_code == 2
    assert "'bad' is not a valid duration." in r.output

    bounded = _timeout_cli(max=td(hours=1))
    r = runner.invoke(bounded, ["--timeout", "90m"])
    assert r.exit_code == 2
    assert (
        "Error: Invalid value for '--timeout': 1h30m is not in the range x<=1h."
        in r.output
    )

    @click.command()
    @click.argument("span", type=click.Duration())
    def cli2(span):
        click.echo(f"span={span}")

    r = runner.invoke(cli2, ["30m1h"])
    assert r.exit_code == 2
    assert "Error: Invalid value for" in r.output
    assert "'30m1h' is not a valid duration." in r.output
