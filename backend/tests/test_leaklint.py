from devfactory.modules.spec.leaklint import instruction_leaks

PATCH = "+++ b/src/x.py\n+    multiplier = UNITS[suffix.lower()] * base_value\n+x = 1\n"


def test_clean_instruction():
    assert instruction_leaks("Add a ByteSize parameter type that accepts 10KB.", PATCH, {}) == []


def test_solution_line_leak():
    msg = "Implement: multiplier = UNITS[suffix.lower()] * base_value"
    assert any("solution line" in p for p in instruction_leaks(msg, PATCH))


def test_hidden_test_name_and_private_paths():
    probs = instruction_leaks("Make test_ac1_parses_kb pass; see /tests/ and fail_to_pass",
                              "", {"t.py": "def test_ac1_parses_kb():\n    pass\n"})
    assert any("hidden test" in p for p in probs)
    assert any("/tests/" in p for p in probs) and any("fail_to_pass" in p for p in probs)


def test_long_code_block():
    block = "```python\n" + "\n".join(f"line{i} = {i}" for i in range(12)) + "\n```"
    assert any("code block" in p for p in instruction_leaks(block, ""))
