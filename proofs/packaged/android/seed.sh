#!/usr/bin/env bash
# Install one new native app and load the host verification drawing.
# For a fresh, locally created emulator named Paper37 only.
set -euo pipefail
umask 077
serial=${1:?Use a new emulator serial}
fixture=${2:?Pass the Android host evidence directory}
linux=${3:?Pass the extracted Linux 0.6.0 app executable}
prior=${4:?Pass the original Linux app executable}
[[ "$serial" =~ ^emulator-[0-9]+$ ]]
export ANDROID_SERIAL="$serial"
test "$(adb emu avd name | sed -n '1p' | tr -d '\r')" = Paper37
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
test "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" = 37
test "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1
test "$(adb shell am get-started-user-state 0 | tr -d '\r')" = RUNNING_UNLOCKED
packages=$(adb shell pm list packages | tr -d '\r')
grep -Fxq package:android <<<"$packages"
if grep -E '^package:(dev\.inkmosphere|test\.local\.receipt)$' <<<"$packages";then
    echo "Use a fresh test emulator with no Inkmosphere or Ink Receipt installation." >&2
    exit 1
fi
python3 -B tests/blood/android.py "$linux" "$fixture" --reference "$prior"
adb install -t target/android-check/Inkmosphere-Native-Test.apk
adb shell 'run-as dev.inkmosphere mkdir -p no_backup'
adb shell 'run-as dev.inkmosphere sh -c "test ! -e no_backup/drawing.paper"'
adb shell -T 'run-as dev.inkmosphere sh -c "set -C; cat > no_backup/drawing.paper"' < "$fixture/android.paper"
adb exec-out run-as dev.inkmosphere cat no_backup/drawing.paper | cmp "$fixture/android.paper" -
echo "PASS fresh native profile and exact 47-path host fixture"
