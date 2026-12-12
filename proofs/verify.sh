#!/usr/bin/env bash
# Linux verification from source, no harness account or physical devices.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
case "$*" in
  ""|--logic) ;;
  *) echo 'Usage: bash proofs/verify.sh [--logic]' >&2; exit 2 ;;
esac
: "${LYNX_HOME:?Set LYNX_HOME to a Lynx v0.2.0 checkout}"
export LYNX_HOME="$(cd "$LYNX_HOME" && pwd)"
export PAPER_DIST="${PAPER_DIST:-$PWD/portable/dist}"
export HEGEL_STATISTICS=true HEGEL_TEST_CASES=500 ICED_TEST_BACKEND=tiny-skia
export DO_NOT_TRACK=1 DOTNET_CLI_TELEMETRY_OPTOUT=1 PYTHONDONTWRITEBYTECODE=1
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export INK_DAFNY="$work/frontend-py" INK_EBIN="$work"

bash proofs/check-revision.sh
dafny translate py --verify-included-files --include-runtime --output "$work/frontend" proofs/Frontend.dfy
erlc -Werror -o "$work" proofs/hegel/history_oracle.erl
(cd sheet && gleam format --check src test && gleam test)
cargo fmt --all --check
cargo clippy --locked --workspace --all-targets -- -D warnings
cargo test --locked --workspace -- --nocapture
if [[ $# == 0 ]]; then
  bash portable/build.sh linux/amd64
else
  bash portable/build.sh assets
fi
(
  cd portable/host
  test -z "$(gofmt -l *.go)"
  go vet ./...
  go test -count=1 -tags hegel -mod=readonly -modfile=../../proofs/hegel/host.mod -v .
)
npm --prefix proofs/hegel ci --ignore-scripts --no-audit --no-fund
node --test --test-concurrency=1 tests/opencode.test.mjs tests/connected.test.mjs portable/tests/input.test.mjs proofs/hegel/*.test.mjs
bash proofs/controls.sh
if [[ $# == 0 ]]; then
  unzip -q "$PAPER_DIST/Inkmosphere-Linux-x64.zip" -d "$work"
  options=(--seconds "${INK_SECONDS:-35}")
  if [[ -n "${INK_FRAMES:-}" ]]; then options+=(--frames "$INK_FRAMES"); fi
  python3 proofs/hegel/browser.py "$work/Inkmosphere/inkmosphere" "${options[@]}"
  python3 proofs/hegel/browser.py "$work/Inkmosphere/inkmosphere" --linked --seconds "${INK_SECONDS:-35}"
else
  echo "Logic checks only. Skipped the package and Bombadil."
fi
