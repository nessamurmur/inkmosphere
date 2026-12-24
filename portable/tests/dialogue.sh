#!/usr/bin/env bash
# Real package and client, scripted provider, synthetic input and no live chat.
set -euo pipefail
umask 077
clock=()
if [[ ${1:-} == --recorder-clock ]]; then
  clock=(--recorder-clock)
  shift
fi
if [[ $# != 5 ]]; then
  echo "Usage: bash portable/tests/dialogue.sh [--recorder-clock] PACKAGE_DIR APK_FILE AUDIO_DIR TOOLS_DIR NEW_OUTPUT_DIR" >&2
  exit 2
fi
app=$(realpath "$1/inkmosphere")
apk=$(realpath "$2")
audio=$(realpath "$3")
tools=$(realpath "$4")
mkdir "$5"
out=$(realpath "$5")
cd "$(dirname "$0")/../.."
test -x "$app" && test -x "$tools/node_modules/.bin/mcporter" && test -s "$apk" || exit 2
export PYTHONDONTWRITEBYTECODE=1
for name in late undo; do
  voice=(--case "$name" --wav "$audio/dialogue/$name-ask.wav"
         --reply "$audio/dialogue/$name-clarify.wav" --chromium /usr/bin/chromium)
  motion=()
  if [[ "$name" == late ]]; then motion=(--motion "$audio/line.wav"); fi
  xvfb-run -a -s '-screen 0 1280x900x24 -nolisten tcp -noreset' \
    python3 portable/tests/opencode.py "$app" "$tools" "$out/$name" "${voice[@]}" "${motion[@]}" "${clock[@]}"
  python3 portable/tests/phone.py "$apk" "$out/$name-tablet" "${voice[@]}" --compare "$out/$name" "${clock[@]}"
done
