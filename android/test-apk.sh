#!/usr/bin/env bash
# Optional device build for android/verify-linux.sh. Test identity only.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
run=$(cd "$1" && pwd -P)
out=$(dirname "$run")
api="$2/android-all-15-robolectric-14663667-2.jar"
sig=${PAPER_APKSIG:-$out/apksig.jar}
if [[ ! -f "$sig" ]]; then
  curl --fail --location --output "$sig" \
    https://dl.google.com/dl/android/maven2/com/android/tools/build/apksig/8.7.3/apksig-8.7.3.jar
fi
printf '%s  %s\n' c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89 "$sig" | sha256sum --check --quiet
bash build-native.sh arm64-v8a
bash build-native.sh x86_64
read -r version build < <(python3 -IB -c 'import json; v=json.load(open("../portable/host/version.json")); print(v["version"], v["build"])')
"$run/aapt2" link -I "$api" --debug-mode --min-sdk-version 30 --target-sdk-version 35 \
  --version-code "$build" --version-name "$version" --manifest "$run/AndroidManifest.xml" -o "$run/app.apk"
python3 -IB - "$run" <<'PY'
import sys, zipfile
from pathlib import Path
run = Path(sys.argv[1])
with zipfile.ZipFile(run/"app.apk", "a", compression=zipfile.ZIP_DEFLATED) as app:
    app.write(run/"dex/classes.dex", "classes.dex")
    for name in ("LICENSE", "notices/Blood.txt", "notices/tiny-skia.txt"):
        app.write("../" + name, "assets/" + name)
    for abi in ("arm64-v8a", "x86_64"):
        name = abi + "/libinkmosphere_android.so"
        app.write(Path("build/native")/name, "lib/" + name)
PY
identity="$out/native-test.p12"
if ! test -f "$identity"; then
  keytool -genkeypair -keystore "$identity" -storetype PKCS12 -alias paper-test \
    -storepass android -keypass android -keyalg RSA -keysize 2048 -validity 3650 \
    -dname "CN=Inkmosphere local native test"
fi
java --module jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options \
  -proc:none -d "$run/classes" -classpath "$sig" ../portable/android/SignTestBuild.java
apk="$out/Inkmosphere-Native-Test.apk"
java -cp "$run/classes:$sig" SignTestBuild "$identity" "$run/app.apk" "$apk"
"$run/aapt2" dump badging "$apk" | grep -E '^(package:|sdkVersion:|targetSdkVersion:|launchable-activity:|native-code:|application-debuggable)'
echo "Local device test APK in $apk"
