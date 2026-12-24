#!/usr/bin/env bash
# Build the original native Android app with the same test identity as Blood.
# Run from the Blood checkout after android/verify-linux.sh --apk and prepare.sh.
set -euo pipefail
umask 077
tree=$(realpath "${1:?Pass the original source tree from prepare.sh}")
dest=${2:?Choose an unused location for the comparison APK}
deps=${PAPER_HOST_DEPS:-$PWD/target/android-check/dependencies}
api="$deps/android-all-15-robolectric-14663667-2.jar"
sig=${PAPER_APKSIG:-$PWD/target/android-check/apksig.jar}
key=target/android-check/native-test.p12
export PAPER_NDK=${PAPER_NDK:-${ANDROID_NDK_HOME:?Set the Android NDK path}}
test ! -e "$dest"
test -f "$api"
test -f "$key"
printf '%s  %s\n' c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89 "$sig" | sha256sum -c --quiet
test "$(python3 -IB -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$tree/portable/host/version.json")" = 0.5.1
bash "$tree/android/build-native.sh" x86_64
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
mkdir "$out/dex" "$out/classes"
unzip -p "$deps"/aapt2-*-linux.jar aapt2 > "$out/aapt2"
chmod u+x "$out/aapt2"
sed 's/<manifest /<manifest package="dev.inkmosphere" /' "$tree/android/src/main/AndroidManifest.xml" > "$out/AndroidManifest.xml"
"$out/aapt2" link -I "$api" --debug-mode --min-sdk-version 30 --target-sdk-version 35 \
    --version-code 12 --version-name 0.5.1 --manifest "$out/AndroidManifest.xml" -o "$out/unsigned.apk"
java --module jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options -proc:none \
    -d "$out/classes" -classpath "$api:$sig" "$tree"/android/src/main/java/dev/inkmosphere/*.java portable/android/SignTestBuild.java
java -cp "$deps"/r8-*.jar com.android.tools.r8.D8 --min-api 30 --lib "$api" --output "$out/dex" \
    "$out"/classes/dev/inkmosphere/*.class
python3 -IB - "$out" "$tree" <<'PY'
from pathlib import Path
import sys
import zipfile

out, tree = map(Path, sys.argv[1:])
with zipfile.ZipFile(out / "unsigned.apk", "a", compression=zipfile.ZIP_DEFLATED) as app:
    app.write(out / "dex/classes.dex", "classes.dex")
    app.write(tree / "LICENSE", "assets/LICENSE")
    name = "x86_64/libinkmosphere_android.so"
    app.write(tree / "android/build/native" / name, "lib/" + name)
PY
java -cp "$out/classes:$sig" SignTestBuild "$key" "$out/unsigned.apk" "$dest"
"$out/aapt2" dump badging "$dest" > "$out/package.txt"
grep -E '^(package:|native-code:|application-debuggable|launchable-activity:)' "$out/package.txt"
sha256sum "$dest"
