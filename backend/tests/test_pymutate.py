from devfactory.modules.proof import pymutate

PATCH = """diff --git a/src/m.py b/src/m.py
--- a/src/m.py
+++ b/src/m.py
@@ -1,2 +1,7 @@
 import os
+
+def clamp(x, lo, hi):
+    \"\"\"Clamp x.\"\"\"
+    if x < lo:
+        return lo
+    return min(x, hi)
"""
SRC = 'import os\n\ndef clamp(x, lo, hi):\n    """Clamp x."""\n    if x < lo:\n        return lo\n    return min(x, hi)\n'


def test_added_lines():
    assert pymutate.added_lines(PATCH) == {"src/m.py": {2, 3, 4, 5, 6, 7}}


def test_changed_symbols():
    assert pymutate.changed_symbols(SRC, {5}, "m") == ["m:clamp"]


def test_sites_only_on_changed_lines_and_skip_docstrings():
    sites = pymutate.enumerate_sites(SRC, {4, 5, 6})
    ops = {s.operator for s in sites}
    assert "cmp:0" in ops and "negate_if" in ops and "return_none" in ops
    assert all(s.line in {4, 5, 6} for s in sites)
    assert not pymutate.enumerate_sites(SRC, {1})


def test_every_mutant_compiles_and_differs():
    for site in pymutate.enumerate_sites(SRC, {3, 4, 5, 6, 7}):
        out = pymutate.apply_site(SRC, site)
        assert out is not None
        compile(out, "m", "exec")
        assert out.replace(" ", "") != SRC.replace(" ", "")


def test_negate_if_mutant_changes_behaviour():
    site = next(s for s in pymutate.enumerate_sites(SRC, {5}) if s.operator == "negate_if")
    orig, mut = {}, {}
    exec(SRC, orig)
    exec(pymutate.apply_site(SRC, site), mut)
    assert orig["clamp"](-5, 0, 10) == 0
    assert mut["clamp"](-5, 0, 10) == -5


def test_stub_transform_raises():
    ns = {}
    exec(pymutate.transform_functions(SRC, {5}, "stub"), ns)
    try:
        ns["clamp"](1, 0, 2)
    except NotImplementedError:
        pass
    else:
        raise AssertionError("stub did not raise")


def test_passthrough_transform_returns_first_arg():
    ns = {}
    exec(pymutate.transform_functions(SRC, {5}, "passthrough"), ns)
    assert ns["clamp"](99, 0, 2) == 99
