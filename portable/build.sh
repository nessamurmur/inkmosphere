#!/usr/bin/env bash
# Build portable assets, a launcher, or a release matrix. No account or system changes.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
root=$PWD
out=${PAPER_DIST:-$root/portable/dist}
cache=${PAPER_CACHE:-$out/dependencies}
mkdir -p "$cache" "$out"/{bin,speech}
out=$(cd "$out" && pwd -P)
cache=$(cd "$cache" && pwd -P)
export CARGO_PROFILE_RELEASE_OPT_LEVEL=s CARGO_PROFILE_RELEASE_STRIP=symbols
cargo_home=${CARGO_HOME:-$HOME/.cargo}
flags=("--remap-path-prefix=$root=." "--remap-path-prefix=$cargo_home=registry")
if [[ -n "${PAPER_WASM_SYSROOT:-}" ]]; then flags=("--sysroot=$PAPER_WASM_SYSROOT" "${flags[@]}"); fi
encoded=$(IFS=$'\x1f'; echo "${flags[*]}")
CARGO_ENCODED_RUSTFLAGS="$encoded" cargo build --locked -p inkmosphere-web --release --target wasm32-unknown-unknown
python3 -B portable/assets.py "$cache" "$out/speech"
python3 -B portable/notices.py "$cache" > "$out/THIRD-PARTY.txt"
python3 -B portable/package.py "$out" manifest
if [[ "${1:-}" == assets ]]; then exit 0; fi
(cd portable/host; go vet ./...; go test -count=1 ./...)
if [[ $# == 0 ]]; then set -- "$(go env GOHOSTOS)/$(go env GOHOSTARCH)"; fi
if [[ "$1" == all ]]; then
  set -- linux/amd64 linux/arm64 windows/amd64 windows/arm64 darwin/arm64 linux/386 windows/386 linux/arm
fi
export CGO_ENABLED=0 GOARM=7
for target in "$@"; do
  case "$target" in
    linux/amd64|linux/arm64|windows/amd64|windows/arm64|darwin/arm64|linux/386|windows/386|linux/arm) ;;
    *) echo "Unknown target $target" >&2; exit 1;;
  esac
  os=${target%/*}
  arch=${target#*/}
  ext=""
  if [[ "$os" == windows ]]; then ext=.exe; fi
  file="$out/bin/$os-$arch$ext"
  echo "Building $target"
  (
    cd portable/host
    if [[ "${PAPER_SERIAL_CACHE:-}" == 1 ]]; then
      export GOCACHE
      GOCACHE=$(mktemp -d "$out/gocache.XXXXXXXX")
      trap 'go clean -cache' EXIT
    fi
    GOOS=$os GOARCH=$arch go build -buildvcs=false -trimpath -ldflags='-s -w' -o "$file" .
  )
  python3 -B portable/package.py "$out" "$target"
done
