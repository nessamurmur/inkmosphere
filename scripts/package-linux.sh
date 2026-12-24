#!/usr/bin/env bash
# Build a relocatable Linux directory. No system-wide install or client changes.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dest=${1:-target/inkmosphere-linux}
python=${PAPER_PYTHON:-python3}
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 || -e "$dest" || -L "$dest" ]]; then
  echo "Run on Linux x64 and choose a new output directory." >&2
  exit 1
fi
mkdir -p "$(dirname "$dest")"
stage=$(mktemp -d "$(dirname "$dest")/.inkmosphere.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
BLOOD_CPU=generic scripts/build.sh "$stage/inkmosphere" "${BLOOD_PROFILE:---release}"
cp LICENSE CONNECT.md scripts/mcporter.json portable/host/version.json site/assets/planet.svg "$stage/"
cat notices/Blood.txt notices/tiny-skia.txt > "$stage/THIRD-PARTY.txt"
printf '%s\n' '{"edition":"native"}' > "$stage/native.json"
sed 's/(NATIVE.md)/(README.md)/g' START-HERE.md > "$stage/START-HERE.md"
awk '/^## Build from source$/ {exit} {print}' NATIVE.md > "$stage/README.md"
awk '/^## Paper and voice$/ {exit} {print}' PLATFORMS.md > "$stage/PLATFORMS.md"
for name in opencode/index.js opencode/connected.mjs opencode/abi.mjs paper/SKILL.md paper/agents/openai.yaml; do
  install -Dm600 "scripts/$name" "$stage/$name"
done
blood build client.root --emit cdylib --target wasm32-unknown-unknown -o "$stage/opencode/client.wasm"
"$python" -IB scripts/package-speech.py "$stage/speech"
"$python" -IB scripts/inventory.py "$stage"
mv -T "$stage" "$dest"
printf 'Built Inkmosphere for Linux x64.\n'
