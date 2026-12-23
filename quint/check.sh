#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
quint=quint/node_modules/.bin/quint
export FORCE_COLOR=0
bash quint/install-evaluator.sh
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
log=$work/check.log
models=0 invariants=0 temporal=0 scenarios=0 witnesses=0 states=0 mutants=0 controls=0

check_model() {
    local model=$1 minimum=$2 samples=$3 steps=$4 spec="quint/$1.qnt" tests="quint/${1}_test.qnt"
    local witness count props
    shift 4
    echo "Checking $model"
    "$quint" typecheck "$spec"
    "$quint" typecheck "$tests"
    "$quint" test "$tests" | tee "$log"
    if [[ $model == Mark ]]; then grep -Fq 'canReviewTheSameMarkTest passed' "$log"; fi
    count=$(grep -c ' passed .*test(s)' "$log")
    [[ $count == "$(grep -c '^  run ' "$tests")" ]]
    ((scenarios += count))

    "$quint" run "$tests" --seed 42 --max-samples "$samples" --max-steps "$steps" "$@" >"$log" || {
        cat "$log" >&2
        exit 1
    }
    sed -n '/^Checked invariants:/,$p' "$log"
    count=$(awk '/^Checked invariants:/ {print NF-2}' "$log")
    [[ $count == "$(grep -c '^  invariant ' "$spec")" ]]
    ((invariants += count))
    while read -r witness; do
        if ! grep -Eq "^$witness was observed in [1-9][0-9]* trace.*out of $samples explored" "$log"; then
            echo "Missing witness: $model.$witness" >&2
            exit 1
        fi
        ((++witnesses))
    done < <(awk '$1 == "observation" { print $2 }' "$tests")

    props=$(awk '/^  temporal / { sub(/:$/, "", $2); print $2 }' "$spec" | paste -sd,)
    if [[ -n $props ]]; then
        "$quint" verify "$spec" --temporal "$props" --backend tlc < /dev/null | tee "$log"
        if ! grep -Fq 'Finished checking temporal properties' "$log"; then
            echo "$model did not finish TLC temporal checks for $props" >&2
            exit 1
        fi
        ((temporal += $(awk '/^  temporal / { n++ } END { print n + 0 }' "$spec")))
    else
        "$quint" verify "$spec" --backend tlc < /dev/null | tee "$log"
    fi
    count=$(awk '/^[0-9]+ states generated, .* distinct states found, 0 states left/ {print $4}' "$log")
    if ((count < minimum)); then
        echo "$model expected at least $minimum distinct TLC states, got ${count:-none}" >&2
        exit 1
    fi
    ((states += count))
    ((++models))
}

# A bad step or an isolated copy of one model must fail for the named reason.
reject() {
    local file=$1 invariant=$2
    shift 2
    if "$quint" run "$file" "$@" --invariants "$invariant" --seed 42 \
        --max-samples 1000 --max-steps 20 --verbosity 1 >"$log" 2>&1 ||
        ! grep -Fq '[violation]' "$log" || ! grep -Fq "❌ $invariant" "$log"; then
        cat "$log" >&2
        echo "Expected ${file##*/} $* to violate $invariant" >&2
        exit 1
    fi
    echo "Caught ${file##*/} ${*:-mutation} with $invariant"
    ((++mutants))
}

mutate() {
    sed "$3" "quint/$1.qnt" >"$work/$1.qnt"
    reject "$work/$1.qnt" "$2"
}

reject_temporal() {
    local file=$1 prop=$2
    shift 2
    if "$quint" verify "$file" "$@" --temporal "$prop" --backend tlc < /dev/null >"$log" 2>&1 ||
        ! grep -Fq 'Error: Temporal property q_temporalProps was violated.' "$log" ||
        ! grep -Fq '[violation]' "$log"; then
        cat "$log" >&2
        echo "Expected ${file##*/} $* to violate $prop" >&2
        exit 1
    fi
    echo "Caught ${file##*/} ${*:-mutation} with $prop"
    ((++mutants))
}

mutate_temporal() {
    sed "$3" "quint/$1.qnt" >"$work/$1.qnt"
    reject_temporal "$work/$1.qnt" "$2"
}

# Model, minimum distinct TLC states, simulation traces, steps per trace.
history() {
    check_model History 28196 10000 20 --step sample --hide paper before view
    reject quint/History_test.qnt retryUnchanged --step bumpRetry
    reject quint/History_test.qnt rejectedUnchanged --step acceptStale
    reject quint/History_test.qnt editClearsRedo --step keepRedo
    check_model Tablet 19657 10000 20 --hide state before
    reject quint/Tablet_test.qnt cancelCommitsNothing --step commitOnCancel
    reject quint/Tablet_test.qnt eraserNeverInks --step eraserInks
}

journal() {
    check_model Journal 4704 10000 20 --hide state before
    reject quint/Journal_test.qnt recoveredIsCommitted --step truncatePastFrame
    reject quint/Journal_test.qnt reopenSame --step cutOneSymbol
    reject quint/Journal_test.qnt damageNeverDropped --step refusalCutsFrame
    reject quint/Journal_test.qnt damageNeverDropped --step acceptBadChecksum
    reject quint/Journal_test.qnt writerSeesCommitted --step ignoreLock
    reject quint/Journal_test.qnt failsOnlyOnDamage --step headerByPaper
    reject quint/Journal_test.qnt failsOnlyOnDamage --step writeAfterFailure
    mutate_temporal Journal recoveryAlwaysEnds 's/else if (not(r.ok)) { seen: Refused,/else if (not(r.ok)) { seen: Damaged,/'
}

delivery() {
    check_model Delivery 773 1000 30
    mutate Delivery claimBeforeDisclosure 's/s.id == 0 or s.id != e.id/s.id == 0/'
    mutate Delivery neverTwice 's/e.kind == "claim" and s.phase == "offered"/e.kind == "claim" and Set("offered", "sending").contains(s.phase)/'
}

frontend() {
    local target_dir
    check_model Review 159 1000 20
    check_model Ink 160 1000 20
    check_model Mark 169 1000 20
    check_model Voice 2957 1000 20
    check_model Answer 335 1000 20
    check_model Binding 31 1000 20
    check_model Crop 1250 1000 1
    check_model Motion 216 1000 1

    mutate Review stalePreviewCannotCommit 's/approve and eligible(s, o)/approve/'
    mutate Ink oneApprovedStroke 's/keep and s.revision == p.revision and showInk/keep and showInk/'
    mutate Mark onlyABendArmsTheCheck 's/152 <= x/110 <= x/'
    mutate Voice completedTalkIsSingleUse 's/note: if (r.success) r.job else 0/note: 0/'
    mutate Answer onlyTheActiveAnswer 's/event == 2 and not(p.audible)/event == 2/'
    mutate Binding referenceNeedsMatchingTurn 's/ and readTool$//'
    mutate Crop integerRound 's/(2\*n + d) \/ (2\*d)/n \/ d/'
    mutate Motion headFacesForward 's/advance(tip, u, -w)/advance(tip, u, w)/'
    mutate_temporal Voice pendingCallbackSettles 's/(s.phase == Decoding or s.phase == ForChat) and s.ticket == r.job/s.phase == ForChat and s.ticket == r.job/'
    mutate_temporal Voice pendingCallbackSettles 's/(s.phase == Decoding or s.phase == ForChat) and s.ticket == r.job/((s.phase == Decoding and r.success) or s.phase == ForChat) and s.ticket == r.job/'
    mutate_temporal Answer playbackSettles 's/else if (event == 3) silence(p)/else if (event == 3 and p.audible) silence(p)/'
    mutate_temporal Binding pendingReplySettles 's/action reply(id: int, ok: bool): bool = all {/action reply(id: int, ok: bool): bool = all { id != state.attempt,/'

    # Count the four callback regressions separately from per-model mutations.
    local before=$mutants
    mutate Voice oldResultIgnored 's/ and s.ticket == r.job//'
    mutate Voice onlyDeliberateReleaseCanArm 's/phase: Decoding/phase: ForChat/'
    mutate Binding earlierFailureCannotRevokeRetry 's/ and r.attempt == b.attempt//'
    mutate Answer stopStaysSilent 's/ or p.active != job//'
    controls=$((mutants - before))
    mutants=$before

    cargo build --locked -p inkmosphere-web --release --target wasm32-unknown-unknown
    target_dir=$(cargo metadata --locked --no-deps --format-version=1 | node -p 'JSON.parse(require("node:fs").readFileSync(0, "utf8")).target_directory')
    export INK_QUINT=1 INK_WASM="$target_dir/wasm32-unknown-unknown/release/inkmosphere_web.wasm"
    node --test --test-concurrency=1 --test-reporter=tap --test-name-pattern=Quint \
        proofs/hegel/{review,ink,mark,voice,linked,answers,binding,crop,motion}.test.mjs | tee "$log"
    grep -Fxq '# pass 10' "$log"
    bash proofs/hegel/controls.sh | tee "$log"
    ((controls += $(grep -c '^Hegel caught ' "$log")))
}

totals() {
    echo "$models models, $invariants invariants, $temporal temporal, $scenarios scenarios, $witnesses witnesses"
    echo "$states distinct TLC states, $mutants mutants caught, $controls controls caught"
    if ((models != $1 || invariants < $2 || temporal < $3 || scenarios < $4 || witnesses < $5 || mutants < $6 || controls < $7)); then
        echo "Incomplete Quint checks" >&2
        exit 1
    fi
}

case "$*" in
    history) history; totals 2 16 0 18 35 5 0 ;;
    journal) journal; totals 1 5 1 12 16 8 0 ;;
    delivery) delivery; totals 1 6 0 3 6 2 0 ;;
    frontend) frontend; totals 8 31 3 26 53 12 6 ;;
    "") history; journal; delivery; frontend; totals 12 58 4 59 110 27 6 ;;
    *) echo "Usage: bash quint/check.sh [history|journal|delivery|frontend]" >&2; exit 2 ;;
esac
