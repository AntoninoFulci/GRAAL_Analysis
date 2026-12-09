#!/usr/bin/env bash
# Build/run deterministic hook regressions in a new explicit scratch directory.
set -euo pipefail
if [ "$#" -ne 1 ]; then
    echo "Usage: $0 NEW_CHECK_DIR" >&2
    exit 2
fi
bridge=$(cd "$(dirname "$0")" && pwd)
fluka=$(fluka-config --path)
fc=$(fluka-config --compiler)
mkdir "$1"
cd "$1"
"$fc" -I"$fluka/include" "$bridge/check_stack.f" "$bridge/stupre.f" "$bridge/stuprf.f" -o check_stack
./check_stack
