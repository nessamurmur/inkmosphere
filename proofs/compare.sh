#!/usr/bin/env bash
# Rebuild a fixed, independent oracle from Git, never from the working tree.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
case "$*" in
    ""|--all) ;;
    *) echo "Usage: bash proofs/compare.sh [--all]" >&2; exit 2 ;;
esac
base=119eba218dac87beb34b1d964ae641c10eba6589
git cat-file -e "$base^{commit}" || {
    echo "A full checkout with $base is required for historical comparisons." >&2
    exit 1
}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
old=$work/before
mkdir "$old"
git archive "$base" | tar -xf - -C "$old"
export PAPER_CACHE="${PAPER_CACHE:-$PWD/target/dependencies}"
export CARGO_TARGET_DIR="$work/cargo" ICED_TEST_BACKEND=tiny-skia
export DO_NOT_TRACK=1 PYTHONDONTWRITEBYTECODE=1
export INK_WASM="$PWD/target/blood/paper.wasm"
browser=${INK_CHROMIUM:-chromium}
if [[ $* == --all ]]; then
    (cd "$old" && PAPER_DIST="$work/old-release" python3 -IB portable/build.py linux/amd64)
    PAPER_DIST="$work/release" bash portable/build.sh linux/amd64
else
    (cd "$old" && cargo build --locked --release -p inkmosphere-web --target wasm32-unknown-unknown)
    PAPER_DIST="$work/release" bash portable/build.sh assets
fi
wasm=$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/inkmosphere_web.wasm
node tests/blood/engine.mjs "$wasm" "$INK_WASM" | python3 -B tests/blood/pixels.py --report "$work/ink.json"
node tests/blood/gestures.mjs "$old"
node tests/blood/english.mjs "$old" "$PAPER_CACHE"
python3 -B tests/blood/captions.py "$old" --chromium "$browser"
python3 -B "$old/site/build.py" --out "$work/page-before" --single "$work/before.html"
python3 -B site/build.py --out "$work/page-after" --single "$work/after.html"
python3 -B site/test_practice.py "$work/after.html" --reference "$work/before.html" --chromium "$browser"
if [[ $* != --all ]]; then exit 0; fi

(cd "$old" && cargo build --locked -p digital-paper)
bash scripts/package-linux.sh "$work/native"
native=$work/native/inkmosphere
blood build oracle.main -o "$work/oracle"
reference=$CARGO_TARGET_DIR/debug/digital-paper
ln -s "$work/native/speech" "$CARGO_TARGET_DIR/debug/speech"
for exe in "$reference" "$native"; do
    side=release
    if [[ "$exe" == "$reference" ]]; then side=old-release; fi
    for suite in desktop session standalone voice; do
        python3 -B "tests/blood/$suite.py" "$exe" --frames "$work/$side-frames/$suite"
    done
    python3 -B tests/blood/clipboard.py "$exe" "$work/oracle"
done
python3 -B tests/blood/mcp.py "$native" --reference "$reference"
python3 -B tests/blood/journal.py "$native" --reference "$reference"
python3 -B tests/blood/volume.py "$native" --reference "$reference"
python3 -B tests/blood/android.py "$native" --reference "$reference"

for dir in old-release release; do
    unzip -q "$work/$dir/Inkmosphere-Linux-x64.zip" -d "$work/$dir"
done
prior=$work/old-release/Inkmosphere
package=$work/release/Inkmosphere
python3 -B tests/blood/portable.py "$prior/inkmosphere" "$package/inkmosphere"
python3 -B tests/blood/phone.py "$prior/inkmosphere" "$package/inkmosphere" --timeout
python3 -B tests/blood/portable_install.py "$package" "$prior"
python3 -B portable/tests/voices.py "$work/audio"
for dir in old-release release; do
    exe=$work/$dir/Inkmosphere/inkmosphere
    python3 -B portable/tests/desktop.py "$exe" "$work/$dir-web" --chromium "$browser" \
        --recorder-clock --wav "$work/audio/voice.wav" --line-wav "$work/audio/line.wav"
    python3 -B portable/tests/interruptions.py "$exe" "$work/$dir-voice" --chromium "$browser" \
        --wav "$work/audio/voice.wav"
done
python3 -IB proofs/comparison.py "$work" "$base" target/blood/comparison.html
