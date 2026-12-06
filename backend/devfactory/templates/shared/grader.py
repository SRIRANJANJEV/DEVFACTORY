#!/usr/bin/env python3
"""DEVFACTORY shared grader - implements the official reward rule.

1. Every pass-to-pass (P2P) test must have passed; any failed or missing P2P test -> 0.0.
2. Otherwise reward = (# fail-to-pass (F2P) tests that passed) / (# expected F2P tests).
3. A test that was not collected counts as failed.
4. If a runner never produced its results file, the environment crashed: no reward is
   written (Harbor reports a verifier error) and the exit code is 3.

Standard library only; runs inside the task container and natively.
Results files are written by ``df_report.py`` (pytest) or by an adapter-specific converter:
    {"exitstatus": int, "outcomes": {test_id: "passed"|"failed"|"skipped"|...},
     "collect_errors": [..]}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CRASH_EXIT = 3


class EnvironmentCrash(Exception):
    pass


def _load_ids(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise EnvironmentCrash(f"cannot read test id list {path}: {e}") from e
    if not isinstance(data, list) or not data or not all(isinstance(x, str) for x in data):
        raise EnvironmentCrash(f"test id list {path} must be a non-empty list of strings")
    return data


def _load_results(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise EnvironmentCrash(f"runner produced no results file: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise EnvironmentCrash(f"results file {path} is not valid JSON: {e}") from e
    outcomes = data.get("outcomes")
    if not isinstance(outcomes, dict):
        raise EnvironmentCrash(f"results file {path} has no outcomes map")
    return {str(k): str(v) for k, v in outcomes.items()}


def compute_reward(
    p2p_ids: list[str],
    f2p_ids: list[str],
    p2p_outcomes: dict[str, str],
    f2p_outcomes: dict[str, str],
) -> tuple[float, dict]:
    """Pure reward function (unit-tested with synthetic results)."""
    p2p_bad = [t for t in p2p_ids if p2p_outcomes.get(t) != "passed"]
    f2p_passed = [t for t in f2p_ids if f2p_outcomes.get(t) == "passed"]
    detail = {
        "p2p_total": len(p2p_ids),
        "p2p_failed_or_missing": len(p2p_bad),
        "p2p_failed_examples": p2p_bad[:20],
        "f2p_total": len(f2p_ids),
        "f2p_passed": len(f2p_passed),
        "f2p_missing": [t for t in f2p_ids if t not in f2p_outcomes],
    }
    if p2p_bad:
        detail["rule"] = "regression failure -> 0.0"
        return 0.0, detail
    reward = len(f2p_passed) / len(f2p_ids)
    detail["rule"] = "share of feature tests passing"
    return reward, detail


def format_reward(value: float) -> str:
    return f"{round(value, 6):g}" if value not in (0.0, 1.0) else ("1.0" if value else "0.0")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--p2p-ids", required=True, type=Path)
    ap.add_argument("--f2p-ids", required=True, type=Path)
    ap.add_argument("--p2p-results", required=True, type=Path)
    ap.add_argument("--f2p-results", required=True, type=Path)
    ap.add_argument("--reward-file", required=True, type=Path)
    ap.add_argument("--detail-file", type=Path)
    args = ap.parse_args(argv)
    try:
        p2p_ids = _load_ids(args.p2p_ids)
        f2p_ids = _load_ids(args.f2p_ids)
        overlap = set(p2p_ids) & set(f2p_ids)
        if overlap:
            raise EnvironmentCrash(f"P2P and F2P lists overlap: {sorted(overlap)[:5]}")
        p2p = _load_results(args.p2p_results)
        f2p = _load_results(args.f2p_results)
    except EnvironmentCrash as e:
        print(f"[grader] ENVIRONMENT CRASH: {e}", file=sys.stderr)
        if args.detail_file:
            args.detail_file.write_text(json.dumps({"crash": str(e)}, indent=2))
        return CRASH_EXIT
    reward, detail = compute_reward(p2p_ids, f2p_ids, p2p, f2p)
    detail["reward"] = reward
    args.reward_file.parent.mkdir(parents=True, exist_ok=True)
    args.reward_file.write_text(format_reward(reward))
    if args.detail_file:
        args.detail_file.write_text(json.dumps(detail, indent=2))
    print(f"[grader] reward={format_reward(reward)} {json.dumps({k: v for k, v in detail.items() if not isinstance(v, list)})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
