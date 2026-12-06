"""DEVFACTORY pytest reporter plugin.

Loaded with ``-p df_report`` (the tests directory is on PYTHONPATH). Writes exact pytest
node ids and their outcomes to ``--df-report <path>`` at session end. If this file never
appears the runner crashed, which the grader treats as an environment failure.
"""

from __future__ import annotations

import json
from pathlib import Path


def pytest_addoption(parser):
    parser.addoption("--df-report", action="store", default=None, help="DEVFACTORY results path")


class _Reporter:
    def __init__(self, path: Path):
        self.path = path
        self.outcomes: dict[str, str] = {}
        self.collect_errors: list[str] = []

    def pytest_collectreport(self, report):
        if report.failed:
            self.collect_errors.append(report.nodeid or "<session>")

    def pytest_runtest_logreport(self, report):
        nid = report.nodeid
        prev = self.outcomes.get(nid)
        if report.when == "setup":
            if report.skipped:
                self.outcomes[nid] = "skipped"
            elif report.failed:
                self.outcomes[nid] = "error"
        elif report.when == "call":
            if hasattr(report, "wasxfail"):
                self.outcomes[nid] = "xpassed" if report.passed else "xfailed"
            elif report.passed:
                self.outcomes[nid] = "passed"
            elif report.skipped:
                self.outcomes[nid] = "skipped"
            else:
                self.outcomes[nid] = "failed"
        elif report.when == "teardown" and report.failed and prev == "passed":
            self.outcomes[nid] = "error"

    def pytest_sessionfinish(self, session, exitstatus):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {
                    "exitstatus": int(exitstatus),
                    "outcomes": self.outcomes,
                    "collect_errors": self.collect_errors,
                },
                indent=1,
                sort_keys=True,
            ),
            encoding="utf-8",
        )


def pytest_configure(config):
    path = config.getoption("--df-report")
    if path:
        config.pluginmanager.register(_Reporter(Path(path)), "df_reporter")
