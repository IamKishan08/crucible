import importlib
import random
import sys
import typing

import click
import pytest
from click.testing import CliRunner


SENTINEL = 42


@pytest.fixture
def fake_open(monkeypatch):
    """Patch click._termui_impl.open_url so nothing is ever really opened."""
    impl = importlib.import_module("click._termui_impl")
    calls = []

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        return SENTINEL

    monkeypatch.setattr(impl, "open_url", fake)
    return calls


def _LC():
    import click.testing as ct

    return ct.LaunchCall


# ---------------------------------------------------------------- REQ-1


def test_req1_launchcall_fields_defaults_and_export():
    """REQ-1; technique: equivalence partitioning"""
    import click.testing as ct

    LaunchCall = ct.LaunchCall
    assert not hasattr(click, "LaunchCall")
    assert issubclass(LaunchCall, tuple)
    assert LaunchCall._fields == ("url", "wait", "locate")
    assert LaunchCall._field_defaults == {"wait": False, "locate": False}
    assert typing.get_type_hints(LaunchCall) == {
        "url": str,
        "wait": bool,
        "locate": bool,
    }
    with pytest.raises(TypeError):
        LaunchCall()


def test_req1_launchcall_tuple_semantics_examples():
    """REQ-1; technique: equivalence partitioning"""
    LaunchCall = _LC()
    assert (LaunchCall("x") == ("x", False, False)) is True
    assert repr(LaunchCall("x")) == "LaunchCall(url='x', wait=False, locate=False)"
    lc = LaunchCall("x", True, True)
    assert lc.url == "x" and lc.wait is True and lc.locate is True
    with pytest.raises(AttributeError):
        lc.url = "y"
    with pytest.raises(TypeError):
        lc[0] = "y"


def test_req1_launchcall_property_random():
    """REQ-1; technique: property"""
    LaunchCall = _LC()
    rng = random.Random(1234)
    alphabet = "abcXYZ019/:._-' \"\\é"
    for _ in range(200):
        url = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 20)))
        wait = rng.choice([True, False])
        locate = rng.choice([True, False])
        lc = LaunchCall(url, wait, locate)
        assert lc == (url, wait, locate)
        assert LaunchCall(url=url, wait=wait, locate=locate) == lc
        assert tuple(lc) == (url, wait, locate)
        assert lc[0] == url and lc[1] == wait and lc[2] == locate
        assert repr(lc) == f"LaunchCall(url={url!r}, wait={wait!r}, locate={locate!r})"
        assert LaunchCall(url) == (url, False, False)
        with pytest.raises(AttributeError):
            lc.wait = not wait


# ---------------------------------------------------------------- REQ-2


def test_req2_result_launches_default_and_none():
    """REQ-2; technique: equivalence partitioning"""
    from click.testing import Result

    r = Result(CliRunner(), b"", b"", b"", None, 0, None)
    assert r.launches == []
    assert isinstance(r.launches, list)
    assert r.exit_code == 0
    assert r.exception is None
    assert r.return_value is None
    assert r.output == ""

    r2 = Result(CliRunner(), b"", b"", b"", None, 0, None, None, None)
    assert r2.launches == []
    r3 = Result(CliRunner(), b"", b"", b"", None, 0, None, launches=None)
    assert r3.launches == []
    assert r2.launches is not r3.launches


def test_req2_result_launches_given_list_copied():
    """REQ-2; technique: equivalence partitioning"""
    from click.testing import Result

    LaunchCall = _LC()
    given = [LaunchCall("a"), LaunchCall("b", True, False)]
    # positional: launches is placed right after exc_info
    r = Result(CliRunner(), b"", b"", b"", None, 0, None, None, given)
    assert r.launches == [LaunchCall("a"), LaunchCall("b", True, False)]
    assert isinstance(r.launches, list)
    assert r.launches is not given
    given.append(LaunchCall("c"))
    assert r.launches == [LaunchCall("a"), LaunchCall("b", True, False)]


def test_req2_result_launches_boundary_sizes():
    """REQ-2; technique: boundary values"""
    from click.testing import Result

    LaunchCall = _LC()
    for n in (0, 1, 2, 100):
        items = [LaunchCall(f"u{i}", i % 2 == 0, i % 3 == 0) for i in range(n)]
        r = Result(CliRunner(), b"", b"", b"", None, 0, None, launches=items)
        assert r.launches == items
        assert len(r.launches) == n
        assert isinstance(r.launches, list)
        assert r.launches is not items
    # a tuple input still yields a list with the same order
    tup = (LaunchCall("z"), LaunchCall("y"))
    r = Result(CliRunner(), b"", b"", b"", None, 0, None, launches=list(tup))
    assert r.launches == [LaunchCall("z"), LaunchCall("y")]


# ---------------------------------------------------------------- REQ-3


def test_req3_all_access_routes_intercepted(fake_open):
    """REQ-3; technique: equivalence partitioning"""
    LaunchCall = _LC()
    from click import launch as bound_launch

    rcs = []

    @click.command()
    def cli():
        rcs.append(click.launch("one"))
        rcs.append(click.termui.launch("two"))
        rcs.append(bound_launch("three"))

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    assert rcs == [0, 0, 0]
    assert all(type(rc) is int for rc in rcs)
    assert fake_open == []
    assert result.launches == [
        LaunchCall("one"),
        LaunchCall("two"),
        LaunchCall("three"),
    ]


def test_req3_no_output_written(fake_open):
    """REQ-3; technique: equivalence partitioning"""
    LaunchCall = _LC()

    @click.command()
    def cli():
        rc = click.launch("https://example.com")
        click.launch("/tmp/report.txt", locate=True)
        click.echo(f"rc={rc}")

    result = CliRunner().invoke(cli)
    assert result.output == "rc=0\n"
    assert result.stdout == "rc=0\n"
    assert result.stderr == ""
    assert fake_open == []
    assert result.launches == [
        LaunchCall("https://example.com", False, False),
        LaunchCall("/tmp/report.txt", False, True),
    ]


def test_req3_property_random_calls_return_zero_silently(fake_open):
    """REQ-3; technique: property"""
    rng = random.Random(1234)
    specs = []
    for i in range(200):
        url = "".join(rng.choice("abc/:.x") for _ in range(rng.randint(0, 10)))
        mode = rng.randint(0, 3)
        specs.append((url, mode, rng.choice([True, False]), rng.choice([True, False])))
    rcs = []

    @click.command()
    def cli():
        for url, mode, w, l in specs:
            if mode == 0:
                rcs.append(click.launch(url))
            elif mode == 1:
                rcs.append(click.launch(url, w))
            elif mode == 2:
                rcs.append(click.launch(url, wait=w, locate=l))
            else:
                rcs.append(click.termui.launch(url, w, l))

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    assert rcs == [0] * 200
    assert result.output == ""
    assert result.stderr == ""
    assert fake_open == []
    assert len(result.launches) == 200


# ---------------------------------------------------------------- REQ-4


def test_req4_positional_and_keyword_recorded_as_given(fake_open):
    """REQ-4; technique: equivalence partitioning"""
    LaunchCall = _LC()

    @click.command()
    def cli():
        click.launch("a", 1)
        click.launch("b", True, True)
        click.launch(url="c", locate=True)
        click.launch("d", wait=0)

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    launches = result.launches
    assert launches[0] == LaunchCall(url="a", wait=1, locate=False)
    assert type(launches[0].wait) is int
    assert launches[1] == LaunchCall("b", True, True)
    assert launches[2] == LaunchCall("c", False, True)
    assert launches[3] == LaunchCall("d", 0, False)
    assert type(launches[3].wait) is int
    assert all(type(c) is LaunchCall for c in launches)
    assert len(launches) == 4


def test_req4_decision_table_wait_locate(fake_open):
    """REQ-4; technique: decision table"""
    LaunchCall = _LC()
    options = ["absent", True, False]
    cases = []
    for w in options:
        for l in options:
            cases.append((w, l))

    @click.command()
    def cli():
        for i, (w, l) in enumerate(cases):
            kwargs = {}
            if w != "absent":
                kwargs["wait"] = w
            if l != "absent":
                kwargs["locate"] = l
            click.launch(f"u{i}", **kwargs)

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    expected = []
    for i, (w, l) in enumerate(cases):
        expected.append(
            LaunchCall(
                f"u{i}",
                False if w == "absent" else w,
                False if l == "absent" else l,
            )
        )
    assert result.launches == expected
    assert fake_open == []


def test_req4_url_boundary_values(fake_open):
    """REQ-4; technique: boundary values"""
    LaunchCall = _LC()
    long_url = "x" * 10000
    values = ["", " ", long_url, None, 123, b"bytes"]

    @click.command()
    def cli():
        for v in values:
            click.launch(v)

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    assert result.exception is None
    assert result.launches == [LaunchCall(v, False, False) for v in values]
    assert result.launches[0].url == ""
    assert result.launches[3].url is None
    assert result.launches[4].url == 123
    assert fake_open == []


# ---------------------------------------------------------------- REQ-5


def test_req5_order_follows_call_order_for_every_permutation(fake_open):
    """REQ-5; technique: order / permutation"""
    import itertools

    LaunchCall = _LC()
    base = [("a", False, False), ("b", True, False), ("c", False, True)]
    for perm in itertools.permutations(base):

        @click.command()
        def cli(perm=perm):
            for u, w, l in perm:
                click.launch(u, wait=w, locate=l)

        result = CliRunner().invoke(cli)
        assert result.exit_code == 0
        assert result.launches == [LaunchCall(*p) for p in perm]
        assert sorted(result.launches) == sorted(LaunchCall(*b) for b in base)


def test_req5_duplicates_not_deduplicated(fake_open):
    """REQ-5; technique: order / permutation"""
    LaunchCall = _LC()

    @click.command()
    def cli():
        click.launch("same")
        click.launch("other")
        click.launch("same")
        click.launch("same")

    result = CliRunner().invoke(cli)
    assert result.launches == [
        LaunchCall("same"),
        LaunchCall("other"),
        LaunchCall("same"),
        LaunchCall("same"),
    ]


def test_req5_chained_group_and_result_callback_sequence(fake_open):
    """REQ-5; technique: state / sequence"""
    LaunchCall = _LC()

    @click.group(chain=True)
    def grp():
        click.launch("group")

    @grp.result_callback()
    def done(results):
        click.launch("result", True)

    @grp.command("a")
    def a():
        click.launch("a")

    @grp.command("b")
    def b():
        click.launch("b", locate=True)

    result = CliRunner().invoke(grp, ["a", "b", "a"])
    assert result.exit_code == 0, result.output
    assert result.launches == [
        LaunchCall("group"),
        LaunchCall("a"),
        LaunchCall("b", False, True),
        LaunchCall("a"),
        LaunchCall("result", True, False),
    ]
    assert fake_open == []


def test_req5_group_and_subcommand_sequence(fake_open):
    """REQ-5; technique: state / sequence"""
    LaunchCall = _LC()

    @click.group()
    def grp():
        click.launch("g1")

    @grp.command()
    def sub():
        click.launch("s1")
        click.launch("s2", wait=True)

    result = CliRunner().invoke(grp, ["sub"])
    assert result.exit_code == 0, result.output
    assert result.launches == [
        LaunchCall("g1"),
        LaunchCall("s1"),
        LaunchCall("s2", True, False),
    ]


# ---------------------------------------------------------------- REQ-6


def test_req6_zero_one_many_calls(fake_open):
    """REQ-6; technique: boundary values"""
    LaunchCall = _LC()

    @click.command()
    @click.argument("n", type=int)
    def cli(n):
        click.echo("hi")
        for i in range(n):
            click.launch(f"u{i}")

    runner = CliRunner()
    r0 = runner.invoke(cli, ["0"])
    assert r0.launches == []
    assert isinstance(r0.launches, list)
    assert r0.output == "hi\n"
    r1 = runner.invoke(cli, ["1"])
    assert r1.launches == [LaunchCall("u0")]
    r50 = runner.invoke(cli, ["50"])
    assert r50.launches == [LaunchCall(f"u{i}") for i in range(50)]


def test_req6_fresh_record_per_invoke(fake_open):
    """REQ-6; technique: state / sequence"""
    LaunchCall = _LC()

    @click.command()
    @click.argument("names", nargs=-1)
    def cli(names):
        for n in names:
            click.launch(n)

    runner = CliRunner()
    r1 = runner.invoke(cli, ["a", "b"])
    r2 = runner.invoke(cli, [])
    r3 = runner.invoke(cli, ["c"])
    r4 = runner.invoke(cli, [])
    assert r1.launches == [LaunchCall("a"), LaunchCall("b")]
    assert r2.launches == []
    assert r3.launches == [LaunchCall("c")]
    assert r4.launches == []
    lists = [r1.launches, r2.launches, r3.launches, r4.launches]
    for i in range(len(lists)):
        for j in range(i + 1, len(lists)):
            assert lists[i] is not lists[j]
    # mutating one result does not affect another
    r2.launches.append(LaunchCall("zzz"))
    assert r4.launches == []
    assert fake_open == []


# ---------------------------------------------------------------- REQ-7


def _make_cmd(ending, do_launch):
    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo("start")
        if do_launch:
            click.launch("before", wait=True)
        if ending == "return":
            return "rv"
        if ending == "ctx_exit":
            ctx.exit(3)
        if ending == "sysexit":
            sys.exit(4)
        if ending == "usage":
            raise click.UsageError("nope")
        if ending == "abort":
            raise click.Abort()
        if ending == "error":
            raise RuntimeError("boom")

    return cli


def test_req7_decision_table_endings(fake_open):
    """REQ-7; technique: decision table"""
    LaunchCall = _LC()
    expected_codes = {
        "return": 0,
        "ctx_exit": 3,
        "sysexit": 4,
        "usage": 2,
        "error": 1,
    }
    for ending in ("return", "ctx_exit", "sysexit", "usage", "abort", "error"):
        results = {}
        for do_launch in (True, False):
            r = CliRunner().invoke(
                _make_cmd(ending, do_launch), [], standalone_mode=(ending != "return")
            )
            results[do_launch] = r
            if do_launch:
                assert r.launches == [LaunchCall("before", True, False)], ending
            else:
                assert r.launches == [], ending
        with_l, without_l = results[True], results[False]
        assert with_l.exit_code == without_l.exit_code, ending
        assert type(with_l.exception) is type(without_l.exception), ending
        assert str(with_l.exception) == str(without_l.exception), ending
        assert with_l.return_value == without_l.return_value, ending
        assert with_l.output == without_l.output, ending
        if ending in expected_codes:
            assert with_l.exit_code == expected_codes[ending], ending
        if ending == "return":
            assert with_l.return_value == "rv"
    assert fake_open == []


def test_req7_usage_error_and_unexpected_exception(fake_open):
    """REQ-7; technique: negative / error cases"""
    LaunchCall = _LC()

    @click.command()
    def failing():
        click.launch("a.html", wait=True)
        raise click.UsageError("nope")

    runner = CliRunner()
    r = runner.invoke(failing)
    assert r.exit_code == 2
    assert "nope" in r.output
    assert r.launches == [LaunchCall(url="a.html", wait=True, locate=False)]

    @click.command()
    def broken():
        click.launch("x")
        raise RuntimeError("boom")

    r = runner.invoke(broken)
    assert r.exit_code == 1
    assert isinstance(r.exception, RuntimeError)
    assert str(r.exception) == "boom"
    assert r.launches == [LaunchCall("x")]
    assert fake_open == []


def test_req7_catch_exceptions_false_propagates(fake_open):
    """REQ-7; technique: negative / error cases"""
    LaunchCall = _LC()

    @click.command()
    def broken():
        click.launch("inside", locate=True)
        raise RuntimeError("boom")

    runner = CliRunner()
    with pytest.raises(RuntimeError, match="boom"):
        runner.invoke(broken, catch_exceptions=False)
    # intercepted during invoke: open_url was not used
    assert fake_open == []
    # interception ended before the exception left invoke
    assert click.launch("after", wait=True, locate=False) == SENTINEL
    assert fake_open == [(("after",), {"wait": True, "locate": False})]

    @click.command()
    def ok():
        click.launch("ok")

    r = runner.invoke(ok)
    assert r.launches == [LaunchCall("ok")]
    assert len(fake_open) == 1


# ---------------------------------------------------------------- REQ-8


def test_req8_isolation_does_not_intercept(fake_open):
    """REQ-8; technique: state / sequence"""
    LaunchCall = _LC()
    rcs = []

    @click.command()
    def cli():
        rcs.append(click.launch("u", wait=True))

    runner = CliRunner()
    r = runner.invoke(cli)
    assert r.launches == [LaunchCall("u", True, False)]
    assert rcs == [0]
    assert fake_open == []

    with runner.isolation():
        rv = click.launch("x", wait=True, locate=True)
    assert rv == SENTINEL
    assert fake_open == [(("x",), {"wait": True, "locate": True})]

    @click.command()
    def cli2():
        click.launch("later")

    r2 = runner.invoke(cli2)
    assert r2.launches == [LaunchCall("later")]
    assert len(fake_open) == 1


def test_req8_launch_outside_invoke_unchanged_regression(fake_open):
    """REQ-8; technique: state / sequence"""
    LaunchCall = _LC()

    @click.command()
    def cli():
        click.launch("u", wait=True, locate=True)

    runner = CliRunner()
    result = runner.invoke(cli)
    assert result.launches == [LaunchCall("u", True, True)]
    assert fake_open == []

    # after invoke returns: delegation restored
    assert click.launch("x", wait=True, locate=False) == SENTINEL
    assert fake_open == [(("x",), {"wait": True, "locate": False})]

    # after an invoke that raises with catch_exceptions=False
    @click.command()
    def boom():
        click.launch("in-boom")
        raise ValueError("bad")

    with pytest.raises(ValueError, match="bad"):
        runner.invoke(boom, catch_exceptions=False)
    assert len(fake_open) == 1  # in-boom was intercepted
    assert click.launch("y", wait=False, locate=True) == SENTINEL
    assert fake_open[-1] == (("y",), {"wait": False, "locate": True})
    assert len(fake_open) == 2

    # isolation() used directly does not intercept
    with runner.isolation():
        assert click.launch("z", wait=True, locate=True) == SENTINEL
    assert fake_open[-1] == (("z",), {"wait": True, "locate": True})
    assert len(fake_open) == 3


def test_req8_after_raising_invoke_delegates(fake_open):
    """REQ-8; technique: negative / error cases"""
    LaunchCall = _LC()

    @click.command()
    def failing():
        click.launch("first", wait=True)
        raise KeyError("k")

    runner = CliRunner()
    with pytest.raises(KeyError):
        runner.invoke(failing, catch_exceptions=False)
    assert fake_open == []

    assert click.termui.launch("p", wait=False, locate=False) == SENTINEL
    assert fake_open == [(("p",), {"wait": False, "locate": False})]

    # caught failure: recorded, and delegation restored afterwards
    r = runner.invoke(failing)
    assert r.exit_code == 1
    assert isinstance(r.exception, KeyError)
    assert r.launches == [LaunchCall("first", True, False)]
    assert len(fake_open) == 1
    assert click.launch("q") == SENTINEL
    assert fake_open[-1] == (("q",), {"wait": False, "locate": False})
