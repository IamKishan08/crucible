"""pytest plugin: record one outcome per test node id into $CRUCIBLE_OUTCOMES
(and, if $CRUCIBLE_DETAILS is set, the tail of each failure report)."""
import json
import os

_outcomes: dict[str, str] = {}
_details: dict[str, str] = {}


def pytest_runtest_logreport(report):
    prev = _outcomes.get(report.nodeid)
    if report.failed:
        _outcomes[report.nodeid] = "failed"
        _details.setdefault(report.nodeid, report.longreprtext[-2000:])
    elif report.skipped and prev is None:
        _outcomes[report.nodeid] = "xfailed" if hasattr(report, "wasxfail") else "skipped"
    elif report.when == "call" and report.passed and prev != "failed":
        _outcomes[report.nodeid] = "passed"


def pytest_collectreport(report):
    if report.failed:
        key = report.nodeid or "<collection>"
        _outcomes[key] = "collection-error"
        _details[key] = report.longreprtext[-2000:]


def pytest_sessionfinish(session, exitstatus):
    for var, data in (("CRUCIBLE_OUTCOMES", _outcomes), ("CRUCIBLE_DETAILS", _details)):
        path = os.environ.get(var)
        if path:
            with open(path, "w") as f:
                json.dump(data, f, indent=1, sort_keys=True)
