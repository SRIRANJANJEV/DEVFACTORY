"""R15 - the official reward rule, tested with synthetic runner results."""
import json
import subprocess
import sys
from pathlib import Path

import grader
import pytest

GRADER = Path(grader.__file__)
P2P = ["tests/a.py::t1", "tests/a.py::t2"]
F2P = ["tests/f.py::ac1", "tests/f.py::ac2", "tests/f.py::ac3", "tests/f.py::ac4"]
ALL_P2P = dict.fromkeys(P2P, "passed")


def test_all_pass_is_one():
    r, d = grader.compute_reward(P2P, F2P, ALL_P2P, dict.fromkeys(F2P, "passed"))
    assert r == 1.0 and d["f2p_passed"] == 4


def test_single_p2p_failure_is_zero_even_if_all_f2p_pass():
    r, d = grader.compute_reward(P2P, F2P, {**ALL_P2P, P2P[1]: "failed"}, dict.fromkeys(F2P, "passed"))
    assert r == 0.0 and d["p2p_failed_or_missing"] == 1


def test_missing_p2p_counts_as_failure():
    r, _ = grader.compute_reward(P2P, F2P, {P2P[0]: "passed"}, dict.fromkeys(F2P, "passed"))
    assert r == 0.0


@pytest.mark.parametrize("outcome", ["skipped", "error", "xfailed", "xpassed"])
def test_non_passed_p2p_outcomes_fail(outcome):
    r, _ = grader.compute_reward(P2P, F2P, {**ALL_P2P, P2P[0]: outcome}, dict.fromkeys(F2P, "passed"))
    assert r == 0.0


def test_partial_credit():
    f2p = {F2P[0]: "passed", F2P[1]: "failed", F2P[2]: "passed"}  # F2P[3] not collected
    r, d = grader.compute_reward(P2P, F2P, ALL_P2P, f2p)
    assert r == 0.5 and d["f2p_missing"] == [F2P[3]]


def test_nothing_collected_is_zero():
    r, _ = grader.compute_reward(P2P, F2P, ALL_P2P, {})
    assert r == 0.0


def test_format_reward():
    assert grader.format_reward(1.0) == "1.0"
    assert grader.format_reward(0.0) == "0.0"
    assert grader.format_reward(2 / 7) == "0.285714"


def _files(tmp: Path, p2p_results=ALL_P2P, f2p_results=None, p2p_ids=P2P, f2p_ids=F2P):
    (tmp / "p2p.json").write_text(json.dumps(p2p_ids))
    (tmp / "f2p.json").write_text(json.dumps(f2p_ids))
    if p2p_results is not None:
        (tmp / "p2p_res.json").write_text(json.dumps({"exitstatus": 0, "outcomes": p2p_results}))
    if f2p_results is not None:
        (tmp / "f2p_res.json").write_text(json.dumps({"exitstatus": 1, "outcomes": f2p_results}))
    return ["--p2p-ids", str(tmp / "p2p.json"), "--f2p-ids", str(tmp / "f2p.json"),
            "--p2p-results", str(tmp / "p2p_res.json"), "--f2p-results", str(tmp / "f2p_res.json"),
            "--reward-file", str(tmp / "logs" / "reward.txt"), "--detail-file", str(tmp / "detail.json")]


def test_cli_writes_reward(tmp_path):
    args = _files(tmp_path, f2p_results={F2P[0]: "passed"})
    p = subprocess.run([sys.executable, str(GRADER), *args], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "logs" / "reward.txt").read_text() == "0.25"


def test_cli_crash_when_results_missing_writes_no_reward(tmp_path):
    args = _files(tmp_path, f2p_results=None)
    p = subprocess.run([sys.executable, str(GRADER), *args], capture_output=True, text=True)
    assert p.returncode == grader.CRASH_EXIT
    assert not (tmp_path / "logs" / "reward.txt").exists()
    assert "crash" in json.loads((tmp_path / "detail.json").read_text())


def test_cli_crash_on_overlapping_lists(tmp_path):
    args = _files(tmp_path, f2p_results={}, f2p_ids=[P2P[0]])
    assert grader.main(args) == grader.CRASH_EXIT


def test_cli_crash_on_empty_id_list(tmp_path):
    args = _files(tmp_path, f2p_results={}, f2p_ids=[])
    assert grader.main(args) == grader.CRASH_EXIT
