#!/usr/bin/env bash
# Linux build with local Java tools. Accept the model directory and an output directory.
set -euo pipefail
umask 077
speech="$(cd "$1" && pwd -P)"
mkdir -p "$2"
out="$(cd "$2" && pwd -P)"
cd "$(dirname "$0")"
test -s "$speech/model.tar.gz"
test -s ../host/assets/paper.wasm
python3 -IB - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path("..").resolve()))
from embed import checked_assets
checked_assets(Path("../host/assets"))
PY
deps="${PAPER_HOST_DEPS:-$out/dependencies}"
if [[ -z "${PAPER_HOST_DEPS:-}" ]]; then
  mvn -B -ntp -f ../../android/verification/pom.xml \
    org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies -DoutputDirectory="$deps"
fi
api="$deps/android-all-15-robolectric-14663667-2.jar"
r8="$deps/r8-8.7.18.jar"
aapt="$deps/aapt2-8.7.3-12006047-linux.jar"
sig="${PAPER_APKSIG:-$out/apksig.jar}"
if ! test -f "$sig"; then
  curl --fail --location --output "$sig" \
    https://dl.google.com/dl/android/maven2/com/android/tools/build/apksig/8.7.3/apksig-8.7.3.jar
fi
printf '%s  %s\n' \
  34ffc4b2ab328bb255d5e4752a20d50f815a739dbe4340b6819057b2f56cc132 "$api" \
  028916a040b58f34c9c89984e1bc48f8da6581662014f2b66391860def8b9c36 "$aapt" \
  58366f77067207c39a17d469de7b05701d2877212a9c55201bcb0af43e59e903 "$r8" \
  c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89 "$sig" | sha256sum --check --quiet
work="$(mktemp -d "$out/work.XXXXXXXX")"
mkdir -p "$work/classes/com/android/tools" "$work/dex" "$work/home" "$work/speech"
ln "$speech/model.tar.gz" "$work/speech/model.tar.gz" 2>/dev/null || cp "$speech/model.tar.gz" "$work/speech/model.tar.gz"
cp "$(dirname "$speech")/THIRD-PARTY.txt" "$work/speech/THIRD-PARTY.txt"
cp ../../LICENSE ../host/version.json "$work/speech/"
read -r version build < <(python3 -c 'import json; v=json.load(open("../host/version.json")); print(v["version"], v["build"])')
unzip -p "$aapt" aapt2 >"$work/aapt2"
chmod u+x "$work/aapt2"
"$work/aapt2" link -I "$api" --min-sdk-version 30 --target-sdk-version 35 --version-code "$build" \
  --version-name "$version" --manifest AndroidManifest.xml -A ../host/assets -A "$work/speech" -o "$work/app.apk"
compile=(java --module jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options -proc:none -d "$work/classes")
"${compile[@]}" -classpath "$api" ProjectActivity.java LinkedActivity.java ../../android/src/main/java/dev/inkmosphere/SnapshotProvider.java
java -cp "$r8" com.android.tools.r8.D8 --min-api 30 --lib "$api" --output "$work/dex" \
  "$work"/classes/dev/inkmosphere/*.class
python3 - "$work" <<'PY'
import sys, zipfile
from pathlib import Path
folder = Path(sys.argv[1])
with zipfile.ZipFile(folder/"app.apk","a",compression=zipfile.ZIP_DEFLATED) as apk:
    apk.write(folder/"dex/classes.dex", "classes.dex")
    expected = {"classes.dex","assets/voice.js","assets/model.tar.gz","assets/paper.wasm"}
    if not expected.issubset(apk.namelist()):
        raise ValueError("Missing APK assets")
PY
identity="$out/paper-test.p12"
if ! test -f "$identity"; then
  keytool -genkeypair -keystore "$identity" -storetype PKCS12 -alias paper-test \
    -storepass android -keypass android -keyalg RSA -keysize 2048 -validity 3650 \
    -dname "CN=Inkmosphere local test"
fi
"${compile[@]}" -classpath "$sig" SignTestBuild.java
apk="$out/Inkmosphere-Android.apk"
java -cp "$work/classes:$sig" SignTestBuild "$identity" "$work/app.apk" "$apk"
"$work/aapt2" dump badging "$apk" >"$out/manifest.txt"
grep -Fq "versionCode='$build'" "$out/manifest.txt"
grep -Fq "versionName='$version'" "$out/manifest.txt"
grep -E '^(package:|uses-permission|sdkVersion:|minSdkVersion|targetSdkVersion|launchable-activity:)' "$out/manifest.txt"
if grep -q "android.permission.INTERNET" "$out/manifest.txt"; then exit 1; fi
printf 'android_merged_manifest=%s\nandroid_resource_apk=%s\nandroid_custom_package=dev.inkmosphere.project\n' \
  "$PWD/AndroidManifest.xml" "$apk" > "$work/classes/com/android/tools/test_config.properties"
printf '%s\n' "$work" > "$out/current"
bash verify.sh "$out" "$deps"
