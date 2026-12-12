#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-arm64-v8a}" in
  arm64-v8a) abi=arm64-v8a; target=aarch64-linux-android ;;
  x86_64) abi=x86_64; target=x86_64-linux-android ;;
  *) echo "Supported ABIs are arm64-v8a and x86_64" >&2; exit 2 ;;
esac
case "$(uname -s)" in
  Linux) host=linux-x86_64 ;;
  Darwin) host=darwin-x86_64 ;;
  *) echo "Build on Linux or macOS" >&2; exit 2 ;;
esac
compiler="$PAPER_NDK/toolchains/llvm/prebuilt/$host/bin/${target}30-clang"
test -x "$compiler" || { echo "Missing NDK compiler $compiler" >&2; exit 1; }
linker="CARGO_TARGET_$(echo "$target" | tr '[:lower:]-' '[:upper:]_')_LINKER"
env "$linker=$compiler" cargo build --locked -p inkmosphere-android --target "$target" \
    --release --target-dir build/cargo
mkdir -p "build/native/$abi"
cp "build/cargo/$target/release/libinkmosphere_android.so" "build/native/$abi/"
