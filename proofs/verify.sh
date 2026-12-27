#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
case "$*" in
  ""|--blood|--logic|--recorder-clock) ;;
  *) echo 'Usage: bash proofs/verify.sh [--blood|--logic|--recorder-clock]' >&2; exit 2 ;;
esac
export BLOOD_NO_VERDICT_CACHE=1 DO_NOT_TRACK=1 PYTHONDONTWRITEBYTECODE=1
export HEGEL_STATISTICS=true
export PAPER_DIST="${PAPER_DIST:-$PWD/portable/dist}"
export PAPER_CACHE="${PAPER_CACHE:-$PWD/target/dependencies}"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p target/blood

blood pkg fetch
blood check
blood lint
blood lint --dead paper >"$work/unused" 2>&1 || true
diff <(printf '%s\n' android.root client.root practice.root store.Journal.failed web.root) \
    <(awk '/^only tests use it/ {tests=1}
           $2 ~ "^paper/" && !(tests && $2 ~ "^paper/models/") {print $1}' "$work/unused" | sort) || {
    echo 'Nothing in the app calls the functions marked ">". Names marked "<" are missing from the lint report.' >&2
    exit 1
}
blood test --engine native --timeout 300 --slowest 8
blood build oracle.main -o target/blood/oracle
bash portable/build.sh wasm
if [[ $* == --blood ]]; then
    bash proofs/controls.sh --native
    exit 0
fi

npm ci --prefix quint --ignore-scripts --no-audit --no-fund
npm ci --prefix proofs/hegel --ignore-scripts --no-audit --no-fund
export INK_WASM="$PWD/target/blood/paper.wasm" INK_HISTORY="$PWD/target/blood/oracle"
node --test --test-concurrency=1 tests/*.test.mjs portable/tests/*.test.mjs proofs/hegel/*.test.mjs examples/search/*.test.mjs
bash proofs/controls.sh
python3 -B proofs/opencode/practice.py --verify
python3 -B tests/blood/sheet.py
python3 -IB scripts/test_install.py
python3 -IB scripts/test_offline.py
python3 -B site/test_build.py
if [[ $* == --logic ]]; then exit 0; fi

python3 -B site/build.py --out "$work/site" --single "$work/practice.html"
python3 -B site/test_practice.py "$work/practice.html" --chromium "${INK_CHROMIUM:-chromium}"
bash scripts/package-linux.sh "$work/native"
native=$work/native/inkmosphere
"$native" --check
python3 -B tests/blood/installation.py "$work/native"
for suite in mcp desktop journal volume session titles standalone voice tablet android; do
    python3 -B "tests/blood/$suite.py" "$native"
done
python3 -B tests/blood/clipboard.py "$native" "$INK_HISTORY"
python3 -B tests/blood/clipboard_png.py "$native" --chromium "${INK_CHROMIUM:-chromium}"

targets=(linux/amd64)
if [[ -n ${PAPER_QEMU_ARM64:-} ]]; then
    targets+=(linux/arm64)
fi
bash portable/build.sh "${targets[@]}"
unzip -q "$PAPER_DIST/Inkmosphere-Linux-x64.zip" -d "$work"
portable=$work/Inkmosphere/inkmosphere
if [[ -n ${PAPER_QEMU_ARM64:-} ]]; then
    qemu-x86_64 -cpu Nehalem "$native" --check
    python3 -IB tests/blood/emulated.py "$PAPER_DIST/Inkmosphere-Linux-x64.zip" \
        --sysroot / --cpu Nehalem
    python3 -IB tests/blood/emulated.py "$PAPER_DIST/Inkmosphere-Linux-ARM64.zip" \
        --sysroot "$PAPER_QEMU_ARM64" --cpu cortex-a72
fi
python3 -B tests/blood/portable.py "$portable"
python3 -B tests/blood/portable_install.py "$work/Inkmosphere"
python3 -B tests/blood/phone.py "$portable" --timeout
python3 -B portable/tests/linux_launch.py "$work/Inkmosphere" "$work/first"
python3 -B portable/tests/voices.py "$work/audio"
browser=${INK_CHROMIUM:-chromium}
python3 -B tests/blood/transit.py "$portable" --chromium "$browser"
python3 -B tests/blood/availability.py "$portable" --chromium "$browser"
python3 -B portable/tests/recovery.py --chromium "$browser"
python3 -B portable/tests/android_page.py --chromium "$browser"
python3 -B portable/ios/prepare.py
python3 -B portable/tests/apple_bridge.py "$work/apple" --chromium "$browser"
opts=(--chromium "$browser" --wav "$work/audio/voice.wav")
python3 -B portable/tests/interruptions.py "$portable" "$work/interruptions" "${opts[@]}"
if [[ -n ${INK_MCPORTER:-} ]]; then opts+=(--mcporter "$INK_MCPORTER"); fi
if [[ $* == --recorder-clock ]]; then opts+=(--recorder-clock); fi
python3 -B portable/tests/desktop.py "$portable" "$work/web" "${opts[@]}" --line-wav "$work/audio/line.wav"

opts=(--chromium "$browser" --seconds "${INK_SECONDS:-45}")
python3 -B proofs/hegel/browser.py "$portable" "${opts[@]}" --linked
if [[ -n ${INK_FRAMES:-} ]]; then opts+=(--frames "$INK_FRAMES"); fi
python3 -B proofs/hegel/browser.py "$portable" "${opts[@]}"
