#!/usr/bin/env bash
# Cross-compile the same Blood JNI adapter used by verify-linux.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
abi=${1:-arm64-v8a}
case "$abi" in
  arm64-v8a) target=aarch64-linux-android; profile=aarch64-unknown-linux-android30 ;;
  x86_64) target=x86_64-linux-android; profile=linux-x64 ;;
  *) echo "Supported ABIs are arm64-v8a and x86_64" >&2; exit 2 ;;
esac
case "$(uname -s)" in
  Linux) host=linux-x86_64 ;;
  Darwin) host=darwin-x86_64 ;;
  *) echo "Build on Linux or macOS" >&2; exit 2 ;;
esac
export ANDROID_NDK_HOME="${PAPER_NDK:-${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME or PAPER_NDK}}"
export PAPER_ANDROID_CLANG="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/$host/bin/${target}30-clang"
test -x "$PAPER_ANDROID_CLANG" || { echo "Missing NDK compiler $PAPER_ANDROID_CLANG" >&2; exit 1; }
export BLOOD_CC="$PAPER_ANDROID_CLANG"
if [[ "$abi" = x86_64 ]]; then export BLOOD_CC="$PWD/android/ndk-x64.py"; fi
blood pkg fetch
mkdir -p "android/build/native/$abi"
blood build android.root --emit cdylib --target "$profile" \
    -o "android/build/native/$abi/libinkmosphere_android.so"
