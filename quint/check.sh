#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
quint=quint/node_modules/.bin/quint
export FORCE_COLOR=0

for file in quint/*.qnt; do
    echo "Typechecking $file"
    "$quint" typecheck "$file"
done

log=$(mktemp)
trap 'rm -f "$log"' EXIT

check_model() {
    local model=$1 tests="quint/${1}_test.qnt" witness
    shift
    "$quint" test "$tests"
    "$quint" run "$tests" --seed 42 --max-samples 10000 --max-steps 20 "$@" | tee "$log"

    # Quint reports counts even when an observation is never reached.
    while read -r witness; do
        if ! grep -Eq "^$witness was observed in [1-9][0-9]* trace" "$log"; then
            echo "Missing witness: $witness" >&2
            exit 1
        fi
    done < <(awk '$1 == "observation" { print $2 }' "$tests")

    "$quint" verify "quint/$model.qnt" --backend tlc < /dev/null
}

check_mutant() {
    local tests="quint/${1}_test.qnt" mutant=$2 invariant=$3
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

check_model History --step sample --hide paper before view
check_mutant History bumpRetry retryUnchanged
check_mutant History acceptStale rejectedUnchanged
check_mutant History keepRedo editClearsRedo

check_model Tablet --hide state before
check_mutant Tablet commitOnCancel cancelCommitsNothing
check_mutant Tablet eraserInks eraserNeverInks
