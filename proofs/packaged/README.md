# Compare the packaged applications

The [main checks](../README.md) exercise Blood, GTK, Chromium and the
conversation protocols. These extra tests use release files, a second
browser engine and disposable Android devices. All pictures and voice
notes are test data. The scripts never require a chat account.

## Prepare 0.5.1 once

Run from a Git checkout containing
`119eba218dac87beb34b1d964ae641c10eba6589`. Use a fresh working folder
on Linux x64. In addition to [the normal prerequisites](../README.md),
install Rust with the `wasm32-unknown-unknown` target and esbuild 0.25.12.
The preparation script builds the historical files with their original
release flags and captures their checksums. The remaining steps also work
from a 0.6.0 source archive once you have these resources.

```sh
work=$(mktemp -d)
bash proofs/packaged/prepare.sh "$work/baseline"
```

## Practice and iOS editor

Use Python 3.12 with Pillow, Playwright, Firefox and WebKit. These tests
ran with Playwright 1.62.0 and system Chromium. Set `INK_CHROMIUM` if your
Chromium is outside `/usr/bin/chromium`. Set `assets` to the absolute path
of the release ZIP directory. For an additional run on WebKit 17.4 we used
`ENGINES=webkit` in a separate Playwright 1.42.0 environment.

```sh
source_zip="$assets/Inkmosphere-v0.6.0-source.zip"
unzip -q "$assets/Inkmosphere-v0.6.0-iOS-Xcode.zip" -d "$work"
python3 -IB site/build.py --out "$work/site" --single "$work/practice.html" --source "$source_zip"
bash proofs/packaged/replay.sh "$work/baseline" "$work/Inkmosphere-iOS-Xcode" \
    "$work/practice.html" "$source_zip" "$work/results"
```

[The practice test](practice.py) checks the input events at the canvas,
captures the timed review, draws an arrow and compares PNGs within each
engine. It checks the actual downloaded source ZIP. [The WebKit test](ios.py)
loads both iOS editor packages from disk. It compares canvas frames, opens
each version's saved ink in the other, checks the PNG offered to the user
and exercises a storage failure while recording. The test simulates the
device callbacks. Building Swift and testing a Pencil still require Apple
hardware.

## Native Android

Use the [Android tools](../../android/README.md) and NDK r28c. Set
`ANDROID_NDK_HOME` and install the `x86_64-linux-android` Rust target for
the reference APK. Keep the local test key from `android/verify-linux.sh`
throughout. The earlier Linux tools need the build dependencies listed
in `$work/baseline/old/NATIVE.md`.

```sh
a=proofs/packaged/android
(cd "$work/baseline/old" && bash scripts/package-linux.sh "$work/old-linux")
old="$work/old-linux/inkmosphere"
unzip -q "$assets/Inkmosphere-v0.6.0-Linux-x64.zip" -d "$work"
blood="$work/Inkmosphere/inkmosphere"
PAPER_RECORD=true bash android/verify-linux.sh --apk | tee "$work/android.log"
evidence=$(sed -n 's/^Android simulation evidence in //p' "$work/android.log")
native="$PWD/target/android-check/Inkmosphere-Native-Test.apk"
bash "$a/original.sh" "$work/baseline/old" "$work/old.apk"
bash "$a/build.sh" receipt "$work/receipt.apk"
bash "$a/build.sh" gestures "$work/gestures.apk"
```

Create two **fresh test emulators** using English x86-64 AOSP images with
540 × 960 displays, density 200 dpi and a keyboard. Keep them free of
accounts, personal data and other apps. Use `Paper37` with API 37.0 and
`Paper372` with API 37.2. Set `first` and `second` to their respective
`emulator-NNNN` serials from `adb devices`. Wait for Android to unlock
the new profile on each device. The scripts leave the test apps and
fixtures in those profiles.

```sh
bash "$a/seed.sh" "$first" "$evidence" "$blood" "$old"
python3 -Bu "$a/receipt/test.py" "$first" Paper37 "$work/receipt.apk" \
    "$old" "$blood" "$work/diagram" --paths 47 --timeout 720
python3 -Bu "$a/upgrade.py" "$first" "$evidence" "$work/old.apk" \
    "$native" "$work/versions"

python3 -Bu tests/blood/device.py "$second" native "$native" "$work/swipe" --timeout 1800
python3 -Bu "$a/receipt/test.py" "$second" Paper372 "$work/receipt.apk" \
    "$old" "$blood" "$work/line" --timeout 720
python3 -Bu "$a/gestures/test.py" "$second" "$native" \
    "$work/gestures.apk" "$work/gestures"
```

- [Seed](android/seed.sh) checks the 47-path fixture against both Linux
  builds. It requires a new installation on the named emulator.
- [Share](android/receipt/test.py) opens the chooser with Ctrl+Enter,
  cancels, and then selects **Ink Receipt**. The [receiver](android/receipt/Receipt.java)
  has no requested permissions. It checks for one read-only PNG stream
  without accompanying text. The driver compares its bytes with the
  Linux MCP output and verifies that sharing preserved the journal.
- [Change versions](android/upgrade.py) checks each installed APK and
  journal. It replaces the two local debug builds in place, adds strokes
  in both directions, compares screens and restores the Blood version.
- [Input](android/gestures/Gestures.java) sends constructed Android
  MotionEvents through the installed Activity. It checks canceled ink,
  palm rejection, a pinch with changing pointer order, diagonal input,
  eraser lift and three-finger Undo and Redo. The [host driver](android/gestures/test.py)
  checks the complete bitmaps, saved stroke and edit IDs and checksums.

If a system timeout dialog appears on a software emulator, choose **Wait**.
Acknowledge the full-screen help before continuing. If it intercepted
the tap on the receiver, choose **Ink Receipt** again once the chooser
is visible. Stop if the indicated local receiver is missing.

## Android WebView control

The portable Android APK uses WebView. To check the system engine by itself
on an empty test emulator, build and open [a local HTML page](android/control/Probe.java).

```sh
bash "$a/build.sh" control "$work/control.apk"
adb -s "$first" install -t "$work/control.apk"
adb -s "$first" shell am start -W -n test.local.browser/.Probe
adb -s "$first" logcat -d -s LocalProbe:I WebViewFactory:I
```

A working control has a lime background and displays the JavaScript type
of WebAssembly. Check for the page message and `finished` in the log.
An Activity start alone does not mean the rendering process succeeded.
On a working device, follow the [portable checks](../../portable/android/README.md).
