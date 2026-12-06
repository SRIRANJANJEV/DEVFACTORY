#!/usr/bin/env bash
# DEVFACTORY reference solution (generated). Applies the oracle patch to the clean base checkout.
set -euo pipefail
APP_DIR="${DF_APP_DIR:-/app}"
SOLUTION_DIR="${DF_SOLUTION_DIR:-/solution}"
cd "$APP_DIR"
git apply --whitespace=nowarn "$SOLUTION_DIR/solution.patch"
echo "[solve.sh] applied solution.patch"
