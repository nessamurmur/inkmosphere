#!/usr/bin/env bash
# Exercise the published file formats without a server or an Apple device.
# Run from the checkout root or the extracted source directory.
set -euo pipefail
umask 077
src=$(dirname "$(realpath "$0")")
original=$(realpath "${1:?Pass the resources directory from prepare.sh}")
ios=$(realpath "${2:?Pass the unpacked Inkmosphere-iOS-Xcode directory}")
practice=$(realpath "${3:?Pass the standalone 0.6.0 practice HTML}")
source=$(realpath "${4:?Pass the source ZIP embedded in the practice page}")
out=${5:?Pass a new directory for the results}
test -f site/test_practice.py
test -f tests/blood/pixels.py
test -f "$source"
test -f "$practice"
test -f "$original/original.html"
test -f "$ios/generated/index.html"
mkdir -- "$out"
out=$(realpath "$out")
for engine in ${ENGINES:-chromium firefox webkit}; do
    python3 -Bu "$src/practice.py" "$engine" \
        "$original/original.html" "$practice" "$source" "$out/practice-$engine" \
        --chromium "${INK_CHROMIUM:-/usr/bin/chromium}"
    if [[ "$engine" = webkit ]]; then
        python3 -Bu "$src/ios.py" \
            "$original/old/portable/ios/generated" "$ios/generated" "$out/ios-files"
    fi
done
