#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
quint=quint/node_modules/.bin/quint
export FORCE_COLOR=0
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
log=$work/check.log
invariants=0 scenarios=0 observations=0 caught=0

for model in Review Ink Mark Voice Answer Binding; do
    spec="quint/$model.qnt"
    tests="quint/${model}_test.qnt"
    echo "Checking $model"
    "$quint" typecheck "$spec"
    "$quint" typecheck "$tests"
    "$quint" test "$tests" | tee "$log"
    if [[ $model == Mark ]]; then grep -Fq 'canReviewTheSameMarkTest passed' "$log"; fi
    scenarios=$((scenarios + $(grep -c ' passed .*test(s)' "$log")))

    "$quint" run "$tests" --seed 42 --max-samples 1000 --max-steps 20 >"$log" || {
        cat "$log" >&2
        exit 1
    }
    sed -n '/^Checked invariants:/,$p' "$log"
    invariants=$((invariants + $(awk '/^Checked invariants:/ {print NF-2}' "$log")))
    while read -r witness; do
        if ! grep -Eq "^$witness was observed in [1-9][0-9]* trace" "$log"; then
            echo "Missing witness: $model.$witness" >&2
            exit 1
        fi
        ((++observations))
    done < <(awk '$1 == "observation" {print $2}' "$tests")
    "$quint" verify "$spec" --backend tlc < /dev/null
done

# Run a single altered spec with only the expected property enabled.
reject() {
    local model=$1 invariant=$2 edit=$3
    sed "$edit" "quint/$model.qnt" >"$work/$model.qnt"
    if "$quint" run "$work/$model.qnt" --invariants "$invariant" --seed 42 \
        --max-samples 1000 --max-steps 20 --verbosity 1 >"$log" 2>&1 ||
        ! grep -Fq '[violation]' "$log" || ! grep -Fq "❌ $invariant" "$log"; then
        cat "$log" >&2
        echo "Expected $model.$invariant to reject $edit" >&2
        exit 1
    fi
    echo "Caught $model mutation with $invariant"
    ((++caught))
}

reject Review stalePreviewCannotCommit 's/approve and eligible(s, o)/approve/'
reject Ink oneApprovedStroke 's/keep and s.revision == p.revision and showInk/keep and showInk/'
reject Mark onlyABendArmsTheCheck 's/152 <= x/110 <= x/'
reject Voice completedTalkIsSingleUse 's/note: if (r.success) r.job else 0/note: 0/'
reject Answer onlyTheActiveAnswer 's/event == 2 and not(p.audible)/event == 2/'
reject Binding referenceNeedsMatchingTurn 's/ and readTool$//'

# The four model controls in proofs/controls.sh.
mutants=$caught
reject Voice oldResultIgnored 's/ and s.ticket == r.job//'
reject Voice onlyDeliberateReleaseCanArm 's/phase: Decoding/phase: ForChat/'
reject Binding earlierFailureCannotRevokeRetry 's/ and r.attempt == b.attempt//'
reject Answer stopStaysSilent 's/ or p.active != job//'
controls=$((caught - mutants))

# Compare the same generated cases to Quint and the production JS and Wasm.
cargo build --locked -p inkmosphere-web --release --target wasm32-unknown-unknown
target_dir=$(cargo metadata --locked --no-deps --format-version=1 | node -p 'JSON.parse(require("node:fs").readFileSync(0, "utf8")).target_directory')
export INK_QUINT=1 INK_WASM="$target_dir/wasm32-unknown-unknown/release/inkmosphere_web.wasm"
node --test --test-concurrency=1 --test-reporter=tap --test-name-pattern=Quint \
    proofs/hegel/{review,ink,mark,voice,linked,answers,binding}.test.mjs | tee "$log"
grep -Fxq '# pass 8' "$log"

mkdir -p "$work"/{portable/web,portable/tests,proofs/hegel}
cp portable/web/{input,motion,review}.js "$work/portable/web/"
cp portable/tests/surface.mjs "$work/portable/tests/"
cp proofs/hegel/{driver,quint,mark.test}.mjs "$work/proofs/hegel/"
ln -s "$PWD/proofs/hegel/node_modules" "$work/proofs/hegel/"
ln -s "$PWD/quint" "$work/quint"
sed -i 's/x>=152/x>=110/' "$work/portable/web/review.js"
if node --test --test-reporter=tap "$work/proofs/hegel/mark.test.mjs" >"$log" 2>&1 ||
    ! grep -Fq 'Mark disagrees with Quint' "$log"; then
    cat "$log" >&2
    exit 1
fi
echo "Hegel caught a shortened gesture accepting a proposal"
((++controls))

echo "$((invariants + 1)) properties checked ($invariants invariants and canReviewTheSameMarkTest)"
echo "$scenarios scenarios, $observations witnesses, $mutants mutants caught, $controls controls caught"
((invariants == 23 && scenarios >= 18 && observations >= 40 && mutants == 6 && controls == 5))
