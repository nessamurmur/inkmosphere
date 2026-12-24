#!/usr/bin/env bash
# Project evaluator-generated traces onto the public Wasm API.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bash quint/install-evaluator.sh
quint/node_modules/.bin/quint run quint/History_test.qnt --step sample --seed 142 \
    --max-steps 24 --max-samples 300 --n-traces 300 --out-itf "$work/History-{seq}.itf.json"
node tests/blood/history.mjs "${1:-target/blood/paper.wasm}" "$work"
