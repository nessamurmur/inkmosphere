#!/usr/bin/env bash
# Drive only synthetic fixtures in a new directory.
set -euo pipefail
umask 077
clock=()
if [[ ${1:-} == --recorder-clock ]]; then
  clock=(--recorder-clock)
  shift
fi
if [[ $# != 5 ]]; then
  echo 'Usage: bash portable/tests/replay.sh [--recorder-clock] PACKAGE_DIR APK_FILE AUDIO_DIR TOOLS_DIR NEW_OUTPUT_DIR' >&2
  exit 2
fi
pkg=$(realpath "$1")
apk=$(realpath "$2")
audio=$(realpath "$3")
tools=$(realpath "$4")
mkdir "$5"
out=$(realpath "$5")
cd "$(dirname "$0")/../.."
client="$tools/node_modules/.bin/mcporter"
app="$pkg/inkmosphere"
test -x "$app" && test -x "$client" && test -s "$apk" || exit 2
for name in voice line follow; do test -s "$audio/$name.wav"; done
browser=(--chromium /usr/bin/chromium)
talk=(--wav "$audio/voice.wav")
export PYTHONDONTWRITEBYTECODE=1
python3 portable/tests/linux_launch.py "$pkg" "$out/first"
python3 portable/tests/desktop.py "$app" "$out/desktop" "${browser[@]}" "${talk[@]}" \
    --mcporter "$client" --line-wav "$audio/line.wav" "${clock[@]}"
python3 portable/tests/interruptions.py "$app" "$out/interrupted" "${browser[@]}" "${talk[@]}"
python3 portable/tests/draw.py "$app" "$apk" "$out/desktop/example" "$out/blank" \
    "${browser[@]}" "${talk[@]}" --mcporter "$client" "${clock[@]}"
xvfb-run -a -s '-screen 0 1280x900x24 -nolisten tcp -noreset' \
    python3 portable/tests/opencode.py "$app" "$tools" "$out/transport" "${browser[@]}" "${talk[@]}" "${clock[@]}"
python3 portable/tests/phone.py "$apk" "$out/touch" "${browser[@]}" "${talk[@]}" "${clock[@]}"
python3 portable/tests/phone.py "$apk" "$out/follow" "${browser[@]}" \
    --wav "$audio/follow.wav" --follow-up "${clock[@]}"
python3 - "$out" <<'PY'
from pathlib import Path
import sys
from PIL import Image
out = Path(sys.argv[1])
def pixels(name):
    with Image.open(out/name) as picture:
        return picture.size, picture.convert("RGB").tobytes()
assert pixels("desktop/example/attachment.png") == pixels("touch/whole.png")
note = (out/"follow/dictation.txt").read_text()
assert note == "show how many seconds each job has to wait", f"Unexpected synthetic follow-up: {note!r}"
print("PASS desktop and simulated Android captions and ink match pixel for pixel")
PY
if [[ -f portable/ios/generated/index.html ]]; then
  python3 portable/tests/apple_bridge.py "$out/apple" "${browser[@]}"
else
  echo "SKIP simulated Apple bridge. Prepare the iOS assets to run it."
fi
