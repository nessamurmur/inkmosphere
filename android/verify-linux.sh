#!/usr/bin/env bash
# Run the Android Activity against host JNI and native Robolectric graphics.
set -eu -o pipefail
umask 077
cd "$(dirname "$0")"
target="$(cd .. && pwd -P)/target"
out="$target/android-check"
deps="${PAPER_HOST_DEPS:-$out/dependencies}"
if [[ -z "${PAPER_HOST_DEPS:-}" ]]; then
  mvn -B -ntp -f verification/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies -DoutputDirectory="$deps"
fi
# Robolectric 4.18 opens the SDK jar using a URL path as a file name.
# A space in the checkout then becomes a literal %20 during ICU startup.
if [[ "$deps" =~ [^a-zA-Z0-9/_.-] ]]; then
  short=$(mktemp -d /tmp/inkmosphere-jars.XXXXXXXX)
  ln -s "$(cd "$deps" && pwd -P)" "$short/deps"
  trap 'unlink "$short/deps"; rmdir "$short"' EXIT
  deps="$short/deps"
fi
api="$deps/android-all-15-robolectric-14663667-2.jar"
test -f "$api"
mkdir -p "$out"
run=$(mktemp -d "$out/run.XXXXXXXX")
mkdir -p "$run/classes/com/android/tools" "$run/home" "$run/evidence" "$run/dex"
(cd .. && blood pkg fetch && blood build android.root --emit cdylib -o "$run/libinkmosphere_android.so")

# Link the real manifest and let Android resolve the private provider itself.
unzip -p "$deps"/aapt2-*-linux.jar aapt2 > "$run/aapt2"
chmod u+x "$run/aapt2"
sed 's/<manifest /<manifest package="dev.inkmosphere" /' src/main/AndroidManifest.xml > "$run/AndroidManifest.xml"
"$run/aapt2" link -I "$api" --min-sdk-version 30 --target-sdk-version 35 --version-code 1 \
  --version-name 0.1 --manifest "$run/AndroidManifest.xml" -o "$run/resources.ap_"
"$run/aapt2" dump badging "$run/resources.ap_" | tee "$run/manifest.txt"
printf 'android_merged_manifest=%s\nandroid_resource_apk=%s\nandroid_custom_package=dev.inkmosphere\n' \
  "$run/AndroidManifest.xml" "$run/resources.ap_" > "$run/classes/com/android/tools/test_config.properties"

compile=(java --module jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options -proc:none -d "$run/classes")
"${compile[@]}" -classpath "$api" src/main/java/dev/inkmosphere/*.java
java -cp "$deps"/r8-*.jar com.android.tools.r8.D8 --min-api 30 --lib "$api" --output "$run/dex" \
  "$run"/classes/dev/inkmosphere/*.class
test -s "$run/dex/classes.dex"
echo "Compiled Android bytecode with D8"

cp="$run/classes"
for file in "$deps"/*.jar; do
  case "${file##*/}" in aapt2-*|r8-*) continue;; esac
  cp="$cp:$file"
done
for file in "$deps"/*.aar; do
  unzip -p "$file" classes.jar > "$run/${file##*/}.jar"
  cp="$cp:$run/${file##*/}.jar"
done
"${compile[@]}" -classpath "$cp" verification/*.java
java -Xcheck:jni -Djava.library.path="$run" -classpath "$cp" \
  org.junit.runner.JUnitCore dev.inkmosphere.NativeTest
for suite in PaperActivityTest PaperRestartTest; do
  java --add-opens=java.base/java.io=ALL-UNNAMED -Djava.library.path="$run" \
    -Dpaper.record="${PAPER_RECORD:-false}" -Dpaper.evidence="$run/evidence" -Duser.home="$run/home" -Drobolectric.offline=true \
    -Drobolectric.usePreinstrumentedJars=false -Drobolectric.dependency.dir="$deps" \
    -classpath "$cp" org.junit.runner.JUnitCore "dev.inkmosphere.$suite"
done
printf 'Android simulation evidence in %s\n' "$run/evidence"
if [[ "${1:-}" == --apk ]]; then bash test-apk.sh "$run" "$deps"; fi
