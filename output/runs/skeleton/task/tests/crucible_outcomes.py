"""pytest plugin: record the final outcome of every test node id as JSON."""
import json
import os

_outcomes: dict[str, str] = {}


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "call":
        if report.passed:
            _outcomes[nodeid] = "xpassed" if hasattr(report, "wasxfail") else "passed"
        elif report.skipped:
            _outcomes[nodeid] = "xfailed" if hasattr(report, "wasxfail") else "skipped"
        else:
            _outcomes[nodeid] = "failed"
    elif report.failed:  # setup/teardown errors override everything
        _outcomes[nodeid] = "error"
    elif report.skipped and report.when == "setup":
        _outcomes[nodeid] = "skipped"


def pytest_collectreport(report):
    if report.failed:
        _outcomes["__collect_error__::" + report.nodeid] = "error"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("CRUCIBLE_OUTCOMES")
    if path:
        with open(path, "w") as fh:
            json.dump(_outcomes, fh, indent=0, sort_keys=True)
