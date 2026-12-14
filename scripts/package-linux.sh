#!/usr/bin/env bash
# Build a relocatable Linux directory. No system-wide install or Codex settings.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dest=${1:-target/inkmosphere-linux}
python=${PAPER_PYTHON:-python3}
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 || -e "$dest" || -L "$dest" ]]; then
  echo "Run on Linux x64 and choose a new output directory." >&2
  exit 1
fi
otp=$(erl -noshell -eval 'io:put_chars(code:root_dir()),halt().')
erts=$(erl -noshell -eval 'io:put_chars(erlang:system_info(version)),halt().')
export INKMOSPHERE_PORTABLE=1 CARGO_PROFILE_RELEASE_STRIP=symbols
# Keep source checkout and registry paths out of diagnostic strings.
sep=$'\x1f'
flags=${RUSTFLAGS:-}
flags=${CARGO_ENCODED_RUSTFLAGS:-${flags// /$sep}}
export CARGO_ENCODED_RUSTFLAGS="${flags:+$flags$sep}--remap-path-prefix=$PWD=inkmosphere${sep}--remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}=cargo"
cargo build --release --locked -p digital-paper
out=$(cargo metadata --locked --no-deps --format-version=1 | "$python" -IB -c 'import json,sys; print(json.load(sys.stdin)["target_directory"])')
run="$dest/runtime"
mkdir -p "$run"/{bin,erts/bin,lib,sheet}
install -m755 "$out/release/digital-paper" "$dest/inkmosphere"
install -m755 scripts/sheet.sh "$run/sheet.sh"
install -m644 "$otp/bin/start.boot" "$run/bin/"
for f in beam.smp erlexec erl_child_setup inet_gethost; do
  install -m755 "$otp/erts-$erts/bin/$f" "$run/erts/bin/$f"
  if command -v strip >/dev/null; then strip --strip-debug "$run/erts/bin/$f"; fi
done
for lib in "$otp"/lib/{erts,kernel,stdlib}-*; do
  mkdir "$run/lib/$(basename "$lib")"
  cp -RL "$lib/ebin" "$run/lib/$(basename "$lib")/"
done
for lib in sheet/build/erlang-shipment/*/ebin; do
  app=$(basename "$(dirname "$lib")")
  mkdir "$run/sheet/$app"
  cp -RL "$lib" "$run/sheet/$app/"
done
# Leave build-machine paths and compiler debug information out of the shipment.
(cd "$run" && erl -noshell -eval '
  {ok, [_|_]} = beam_lib:strip_files(filelib:wildcard("sheet/*/ebin/*.beam")),
  halt().')
cp LICENSE CONNECT.md scripts/mcporter.json portable/host/version.json site/assets/planet.svg "$dest/"
sed 's/(NATIVE.md)/(README.md)/g' START-HERE.md > "$dest/START-HERE.md"
# The native package has its own entry point. Leave checkout-only links
# to other shells in the source guide.
awk '/^## Build from source$/ {exit} {print}' NATIVE.md > "$dest/README.md"
awk '/^## Paper and voice$/ {exit} {print}' PLATFORMS.md > "$dest/PLATFORMS.md"
install -Dm644 scripts/opencode/index.js "$dest/opencode/index.js"
install -Dm644 scripts/opencode/connected.mjs "$dest/opencode/connected.mjs"
install -Dm644 scripts/paper/SKILL.md "$dest/paper/SKILL.md"
install -Dm644 scripts/paper/agents/openai.yaml "$dest/paper/agents/openai.yaml"
"$python" -IB scripts/package-speech.py "$dest/speech"
"$python" -IB scripts/native_notices.py "$dest"
"$python" -IB - "$dest" <<'PY'
import hashlib
from pathlib import Path
import sys
import zipfile

root = Path(sys.argv[1])
with zipfile.ZipFile(root / "paper.zip", "x") as skill:
    name = "paper/SKILL.md"
    skill.writestr(zipfile.ZipInfo(name), (root / name).read_bytes())
pins = {}
for file in sorted(root.rglob("*")):
    if file.is_file():
        with file.open("rb") as stream:
            pins[str(file.relative_to(root))] = hashlib.file_digest(stream, "sha256").hexdigest()
template = Path("scripts/native_install.py").read_text(encoding="utf-8")
(root / "install.py").write_text(template.replace("PINS = None", "PINS = " + repr(pins)), encoding="utf-8")
PY
printf 'Built Inkmosphere for Linux x64.\n'
