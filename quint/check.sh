#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
quint=quint/node_modules/.bin/quint
tests=quint/History_test.qnt
export FORCE_COLOR=0

for file in quint/*.qnt; do
    echo "Typechecking $file"
    "$quint" typecheck "$file"
done
"$quint" test "$tests"

# Quint reports counts even when an observation is never reached.
log=$(mktemp)
trap 'rm -f "$log"' EXIT
"$quint" run "$tests" --step sample --seed 42 --max-samples 10000 --max-steps 20 \
    --hide paper before view | tee "$log"
for witness in drew erased animated animatedArrow undidMotion undidOlderMotion \
    undidInk redid retried idConflict staleBase invalidChange branched; do
    if ! grep -Eq "^$witness was observed in [1-9][0-9]* trace" "$log"; then
        echo "Missing witness: $witness" >&2
        exit 1
    fi
done

"$quint" verify quint/History.qnt --backend tlc < /dev/null

check_mutant() {
    local mutant=$1 invariant=$2
    if "$quint" run "$tests" --step "$mutant" --invariants "$invariant" \
        --seed 42 --max-samples 1000 --max-steps 20 --verbosity 1 >"$log" 2>&1; then
        echo "Mutant survived: $mutant" >&2
        exit 1
    fi
    cat "$log"
    grep -Fq '[violation]' "$log"
    grep -Fq "❌ $invariant" "$log"
    echo "Caught $mutant with $invariant"
}

check_mutant bumpRetry retryUnchanged
check_mutant acceptStale rejectedUnchanged
check_mutant keepRedo editClearsRedo
