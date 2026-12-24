#!/usr/bin/env bash
# Run from the repository root after android/verify-linux.sh --apk.
# Only the instrumentation shares the test signing key with the paper.
set -euo pipefail
umask 077
case ${1:-} in
    receipt) package=receipt ;;
    gestures) package=gestures ;;
    control) package=browser ;;
    *) echo 'Use build.sh receipt|gestures|control NEW_DEST.apk' >&2; exit 2 ;;
esac
dest=${2:?Choose an unused output path for the test APK}
test ! -e "$dest"
src=$(dirname "$(realpath "$0")")/$1
deps=${PAPER_HOST_DEPS:-$PWD/target/android-check/dependencies}
sig=${PAPER_APKSIG:-$PWD/target/android-check/apksig.jar}
api="$deps/android-all-15-robolectric-14663667-2.jar"
test -f "$api"
printf '%s  %s\n' c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89 "$sig" | sha256sum -c --quiet
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
mkdir "$out/dex" "$out/classes"
unzip -p "$deps"/aapt2-*-linux.jar aapt2 > "$out/aapt2"
chmod u+x "$out/aapt2"
"$out/aapt2" link -I "$api" --debug-mode --min-sdk-version 30 --target-sdk-version 35 \
    --version-code 1 --version-name 1 --manifest "$src/AndroidManifest.xml" -o "$out/unsigned.apk"
java --module jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options -proc:none \
    -d "$out/classes" -classpath "$api:$sig" "$src"/*.java portable/android/SignTestBuild.java
java -cp "$deps"/r8-*.jar com.android.tools.r8.D8 --min-api 30 --lib "$api" --output "$out/dex" \
    "$out/classes/test/local/$package/"*.class
python3 -IB - "$out" <<'PY'
from pathlib import Path
import sys, zipfile
out = Path(sys.argv[1])
with zipfile.ZipFile(out / "unsigned.apk", "a", compression=zipfile.ZIP_DEFLATED) as app:
    app.write(out / "dex/classes.dex", "classes.dex")
PY
if [[ $package = gestures ]]; then
    key=target/android-check/native-test.p12
    test -f "$key"
else
    key="$out/local.p12"
    keytool -genkeypair -keystore "$key" -storetype PKCS12 -alias paper-test \
        -storepass android -keypass android -keyalg RSA -keysize 2048 -validity 1 \
        -dname "CN=Inkmosphere offline test $package"
fi
java -cp "$out/classes:$sig" SignTestBuild "$key" "$out/unsigned.apk" "$dest"
"$out/aapt2" dump badging "$dest" > "$out/package.txt"
grep -F "package: name='test.local.$package'" "$out/package.txt"
if grep -q "^uses-permission:" "$out/package.txt"; then echo "Unexpected permissions"; exit 1; fi
echo "PASS built $package without any permissions"
