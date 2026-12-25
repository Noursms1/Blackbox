#!/bin/sh
# Run the merge gate and act on ITS exit status, not on anything downstream of it.
#
# A `python3 scripts/premerge.py ... | tail -5` pipeline reports tail's status, so a failing
# gate looks like a success and a push goes out on a red tree. That happened once here, on
# 26 December 2026, and this script exists so it cannot happen again: the gate's own status
# is captured, printed, and returned.
#
#   scripts/merge_gate.sh [--base <ref>]     exit 0 only when the gate passed
set -u

base="origin/master"
if [ "${1:-}" = "--base" ] && [ -n "${2:-}" ]; then
    base="$2"
fi

gate="${BLACKBOX_GATE:-scripts/premerge.py}"
python3 "$gate" --base "$base"
status=$?

if [ "$status" -ne 0 ]; then
    echo "merge_gate: the gate refused (exit $status); do not push" >&2
fi
exit "$status"
