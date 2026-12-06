import json

import pytest

from devfactory.adapters import get_adapter
from devfactory.adapters.experimental import parse_ctest_junit, parse_vitest_json
from devfactory.core.exceptions import ConfigurationError


def test_click_is_verified():
    a = get_adapter("pallets/click")
    assert a.support_level == "verified"
    assert a.feature_glob("df-bytesize") == "test_df_bytesize.py"
    assert a.feature_test_relpath("opt-env") == "tests/test_df_opt_env.py"


@pytest.mark.parametrize("repo", ["colinhacks/zod", "open-source-parsers/jsoncpp"])
def test_experimental_refused_by_default(repo):
    with pytest.raises(ConfigurationError):
        get_adapter(repo)
    assert get_adapter(repo, allow_experimental=True).support_level == "experimental"


def test_vitest_parser():
    data = {"testResults": [{"name": "/app/src/a.test.ts", "assertionResults": [
        {"ancestorTitles": ["s"], "title": "ok", "status": "passed"},
        {"ancestorTitles": [], "title": "bad", "status": "failed"},
        {"ancestorTitles": [], "title": "todo", "status": "todo"}]}]}
    out = parse_vitest_json(json.dumps(data))
    assert out == {"/app/src/a.test.ts > s > ok": "passed", "/app/src/a.test.ts > bad": "failed",
                   "/app/src/a.test.ts > todo": "skipped"}


def test_ctest_parser():
    xml = """<testsuite><testcase name="a" status="run"/><testcase name="b" status="fail"><failure/></testcase>
    <testcase name="c" status="notrun"><skipped/></testcase></testsuite>"""
    assert parse_ctest_junit(xml) == {"a": "passed", "b": "failed", "c": "skipped"}
