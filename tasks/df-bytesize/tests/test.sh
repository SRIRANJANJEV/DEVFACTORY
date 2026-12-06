#!/usr/bin/env bash
# DEVFACTORY verifier for Python/pytest repositories (generated - do not edit by hand).
#
# 1. Restore the existing test suite to the base commit (agent edits to tests cannot game P2P).
# 2. Run the regression (P2P) suite in one pytest invocation.
# 3. Copy in the hidden feature tests and run them (F2P) in a separate invocation,
#    so an import failure in a feature test cannot crash the P2P run.
# 4. Grade with the shared grader -> /logs/verifier/reward.txt.
# If a runner crashes without producing results, no reward is written (environment crash).
#
# Path overrides (DF_*) exist only so DEVFACTORY can execute this same script natively.
set -uo pipefail

APP_DIR="${DF_APP_DIR:-/app}"
TESTS_DIR="${DF_TESTS_DIR:-/tests}"
LOG_DIR="${DF_LOG_DIR:-/logs/verifier}"
PYTHON="${DF_PYTHON:-python}"

mkdir -p "$LOG_DIR"
rm -f "$LOG_DIR/reward.txt" "$LOG_DIR/p2p.json" "$LOG_DIR/f2p.json"
BASE_COMMIT="$(tr -d '[:space:]' < "$TESTS_DIR/base_commit")"
FEATURE_GLOB="$(tr -d '[:space:]' < "$TESTS_DIR/feature_glob")"

cd "$APP_DIR" || { echo "[test.sh] missing app dir $APP_DIR" >&2; exit 3; }

git checkout -q "$BASE_COMMIT" -- tests >>"$LOG_DIR/verifier.log" 2>&1 \
  || echo "[test.sh] warning: could not restore tests/ from $BASE_COMMIT" >>"$LOG_DIR/verifier.log"
rm -f tests/$FEATURE_GLOB

SEP="${DF_PATHSEP:-:}"
export PYTHONPATH="$TESTS_DIR${PYTHONPATH:+$SEP$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0

echo "[test.sh] P2P run" >>"$LOG_DIR/verifier.log"
"$PYTHON" -m pytest tests -p df_report -p no:cacheprovider -q --tb=short \
  --df-report "$LOG_DIR/p2p.json" >>"$LOG_DIR/p2p.log" 2>&1
echo "[test.sh] P2P pytest exit=$?" >>"$LOG_DIR/verifier.log"

cp "$TESTS_DIR"/feature/$FEATURE_GLOB tests/
echo "[test.sh] F2P run" >>"$LOG_DIR/verifier.log"
"$PYTHON" -m pytest tests/$FEATURE_GLOB -p df_report -p no:cacheprovider -q --tb=short \
  --df-report "$LOG_DIR/f2p.json" >>"$LOG_DIR/f2p.log" 2>&1
echo "[test.sh] F2P pytest exit=$?" >>"$LOG_DIR/verifier.log"
rm -f tests/$FEATURE_GLOB

"$PYTHON" "$TESTS_DIR/grader.py" \
  --p2p-ids "$TESTS_DIR/pass_to_pass.json" \
  --f2p-ids "$TESTS_DIR/fail_to_pass.json" \
  --p2p-results "$LOG_DIR/p2p.json" \
  --f2p-results "$LOG_DIR/f2p.json" \
  --reward-file "$LOG_DIR/reward.txt" \
  --detail-file "$LOG_DIR/grader_detail.json" 2>&1 | tee -a "$LOG_DIR/verifier.log"
exit "${PIPESTATUS[0]}"
