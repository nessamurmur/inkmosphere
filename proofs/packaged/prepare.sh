#!/usr/bin/env bash
# Run from a Git checkout containing Inkmosphere 0.5.1. Use a new directory.
set -euo pipefail
umask 077
out=${1:?Choose an unused directory for the test resources}
old=119eba218dac87beb34b1d964ae641c10eba6589
git cat-file -e "$old^{commit}"
test "$(esbuild --version)" = 0.25.12
mkdir -- "$out"
out=$(realpath "$out")
mkdir "$out/old"
git archive "$old" | tar -xf - -C "$out/old"
python3 -IB "$out/old/site/build.py" --out "$out/before" --single "$out/original.html"
(
    cd "$out/old"
    export CARGO_TARGET_DIR="$out/cargo"
    # Use the original release compiler flags, including path remapping.
    python3 -IB - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path("portable").resolve()))
from build import compile_paper
compile_paper()
PY
    mkdir -p portable/host/assets
    cp "$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/inkmosphere_web.wasm" portable/host/assets/paper.wasm
    python3 -IB - <<'PY'
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path("portable").resolve()))
from sample import example_events
events = example_events()
assert len(events) == 44
Path("portable/host/assets/sample.json").write_text(json.dumps(events, separators=(",", ":")))
PY
    python3 -IB portable/ios/prepare.py
    sha256sum ../original.html portable/host/assets/paper.wasm portable/ios/generated/*
)
