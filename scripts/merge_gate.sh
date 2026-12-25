#!/bin/sh
# Run the merge gate and act on ITS exit status, not on anything downstream of it.
#
# A `python3 scripts/premerge.py ... | tail -5` pipeline reports tail's status, so a failing
# gate looks like a success and a push goes out on a red tree. That happened twice on
# 26 December 2026, the second time with this wrapper already in hand. So the wrapper is also
# the only thing that pushes: `--push` runs the gate and pushes only when the gate passed, and
# there is no separate push command to run by mistake.
#
#   scripts/merge_gate.sh                 exit 0 only when the gate passed
#   scripts/merge_gate.sh --push          the gate, then the push, only on a pass
#   scripts/merge_gate.sh --base <ref>    the gate against another base
set -u

base="origin/master"
do_push=0
while [ $# -gt 0 ]; do
    case "$1" in
        --push) do_push=1; shift ;;
        --base) base="${2:-origin/master}"; shift 2 ;;
        *) echo "merge_gate: unknown argument $1" >&2; exit 2 ;;
    esac
done

gate="${BLACKBOX_GATE:-scripts/premerge.py}"
python3 "$gate" --base "$base"
status=$?

if [ "$status" -ne 0 ]; then
    echo "merge_gate: the gate refused (exit $status); do not push" >&2
    exit "$status"
fi

if [ "$do_push" -eq 1 ]; then
    if [ -z "${GIT_ASKPASS:-}" ]; then
        echo "merge_gate: no GIT_ASKPASS set, so a push cannot authenticate; not pushing" >&2
        exit 2
    fi
    git push origin HEAD || exit $?
fi

exit 0
