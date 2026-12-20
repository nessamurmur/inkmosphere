#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
quint=quint/node_modules/.bin/quint
model=quint/Journal.qnt
tests=quint/Journal_test.qnt
export FORCE_COLOR=0

for file in "$model" "$tests"; do
    echo "Typechecking $file"
    "$quint" typecheck "$file"
done

log=$(mktemp)
trap 'rm -f "$log"' EXIT

"$quint" test "$tests"
"$quint" run "$tests" --seed 42 --max-samples 10000 --max-steps 20 --hide state before | tee "$log"

# Quint reports counts even when an observation is never reached.
while read -r witness; do
    if ! grep -Eq "^$witness was observed in [1-9][0-9]* trace" "$log"; then
        echo "Missing witness: $witness" >&2
        exit 1
    fi
done < <(awk '$1 == "observation" { print $2 }' "$tests")

"$quint" verify "$model" --backend tlc < /dev/null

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

check_mutant truncatePastFrame recoveredIsCommitted
check_mutant cutOneSymbol reopenSame
check_mutant refusalCutsFrame damageNeverDropped
check_mutant acceptBadChecksum damageNeverDropped
check_mutant ignoreLock writerSeesCommitted
check_mutant headerByPaper failsOnlyOnDamage
check_mutant writeAfterFailure failsOnlyOnDamage
