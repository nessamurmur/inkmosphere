#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(cat "$1/current")
deps=$2
if [[ "$deps" =~ [^a-zA-Z0-9/_.-] ]]; then
  short=$(mktemp -d /tmp/inkmosphere-check.XXXXXXXX)
  ln -s "$(cd "$deps" && pwd -P)" "$short/deps"
  trap 'unlink "$short/deps"; rmdir "$short"' EXIT
  deps="$short/deps"
fi
cp="$work/classes"
for file in "$deps"/*.jar; do
  case "${file##*/}" in aapt2-*|r8-*) continue;; esac
  cp="$cp:$file"
done
for file in "$deps"/*.aar; do
  unzip -p "$file" classes.jar > "$work/${file##*/}.jar"
  cp="$cp:$work/${file##*/}.jar"
done
java --module jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options \
    -proc:none -d "$work/classes" -classpath "$cp" ProjectActivityTest.java
(cd ../.. && blood run --dev oracle.main -- --webview) > "$work/lifecycle.json"
java --add-opens=java.base/java.io=ALL-UNNAMED -Duser.home="$work/home" -Drobolectric.offline=true \
    -Dinkmosphere.lifecycle="$work/lifecycle.json" \
    -Drobolectric.usePreinstrumentedJars=false -Drobolectric.dependency.dir="$deps" \
    -classpath "$cp" org.junit.runner.JUnitCore dev.inkmosphere.ProjectActivityTest
