# Inkmosphere on Android

This native edition opens one app-private sheet. Blood handles drawing, gestures, navigation, storage and PNG output. Android provides Activity, MotionEvent, Canvas and chooser bindings. For linked chat and dictation use the [portable Android app](../portable/android/README.md).

## Try the paper

- Write with one finger or a recognized stylus. A circle is ordinary ink. Each completed stroke saves automatically.
- Drag with two fingers to pan. Pinch to zoom. Reopening or resizing fits the saved drawing.
- If Android reports the [eraser end of the pen](https://developer.android.com/reference/android/view/MotionEvent#TOOL_TYPE_ERASER), touch one stroke with it and lift. Only the closest stroke at first contact disappears. A tie picks the most recently drawn stroke.
- Swipe left with three fingers to undo or right to redo. Move at least 80 dp. These gestures work after reopening. New ink or another erasure clears the redo history.
- Place three fingers together near the middle, slide them up at least 80 dp and lift. On the last lift, Android offers **all** the ink, including anything outside the view. With a keyboard use **Ctrl+Enter**. A blank page has nothing to send.
- Choose a trusted destination. To use an existing coding conversation, attach the picture there and ask for the action in that conversation. If the target opens a new chat, cancel and use a private local file destination to attach the image yourself.

These gestures are provisional. All three fingers must arrive within 220 ms, travel in the same direction with at most 44 dp of perpendicular drift and finish within 1.2 s. Start away from the screen edges. Android or accessibility services may reserve these gestures. Pauses, a closed loop, a third finger added during a pan and cancelled swipes leave the sheet private.

The app keeps `drawing.paper` in its no-backup directory. The system chooser gets a read grant to one frozen PNG. The provider refuses new reads after five minutes, another share or process death. A recipient can keep its copy. Cancel the chooser or repeat the gesture to try again. No account, network permission or agent starts here. The journal retains erased strokes for Undo. The shared PNG contains only the current drawing. The mobile app has no region selection, agent edit or Keep yet. For those use the [Linux app](../README.md).

## Replay the Activity on Linux

From the checkout root, use Linux x86-64, Bash, Python 3, unzip, Blood 0.0.20 and Clang 19, a JDK with the Java compiler (tested with 21) and Maven 3.9. The first run retrieves the test dependencies in `verification/pom.xml`. It needs no Android SDK, device, model account or running desktop.

```sh
blood pkg fetch
blood test --engine native paper/mobile --timeout 300
bash android/verify-linux.sh
```

The script checks JNI under the host JVM with strict array and reference checks, Unicode paths and repeated open/close. It links the manifest with [AAPT2](https://developer.android.com/tools/aapt2), compiles app bytecode with D8 and runs the Activity under Android 15 Robolectric with native graphics and the host JNI library. It dispatches synthetic [MotionEvents](https://developer.android.com/develop/ui/views/touch-and-input/gestures/multi) through the Activity. It checks the window pixels, saved file, chooser request and provider bytes. The system chooser UI and receiving apps are outside this simulation.

The first suite tests a simulated inverted pen after pan and zoom. It compares Undo and Redo pixels and checks the corrected PNG against a drawing that never had the erased line. It also removes the chooser from the simulated profile, retries the gesture and checks that later ink cannot change a previously offered picture. A second JVM starts with a copy of the first suite’s saved page. It verifies that an incomplete final append recovers the exact same window and a damaged complete record leaves the file untouched.

While a stroke is in progress, the view replays saved paths from an Android [Picture](https://developer.android.com/reference/android/graphics/Picture). The drawing stays in the journal. A test with 12,000 saved points checks that the two-point stroke crosses the JNI boundary as six floats and cancelling it restores the same window. Check actual drawing latency and memory use on hardware.

The last line gives the output directory. Set `PAPER_RECORD=true` to capture intermediate frames too. The architecture replay draws 47 strokes beyond the original viewport, pans to blank paper and requests a share. Compare `android-share.png` with `reopened.png`. The former is the attachment and the latter is a window capture. The test checks both shares against the digest of the Linux MCP image of the same ink.

Run `python3 tests/blood/android.py target/blood/inkmosphere EVIDENCE` with Pillow and the printed evidence directory. This verifies all 47 checksummed paths, compares the JNI result with a fresh Linux MCP request byte for byte and requires at least 99.8% overlap of the ink with `verification/reference.png`. The reference came from the same replay at commit `119eba2`. White background contributes nothing to the score.

## Build for a disposable Android device

On Linux you can also set `ANDROID_NDK_HOME` to NDK r28c and run `bash android/verify-linux.sh --apk`. This produces `target/android-check/Inkmosphere-Native-Test.apk`, a debuggable build signed with a local test identity. Keep it for disposable profiles only. It includes both ARM64 and x86-64. The latter uses `ndk-x64.py` to target Bionic with Blood's Linux x64 data layout and portable instructions for software emulators.


Use Linux or macOS with Bash, Blood 0.0.20 and Clang 19, JDK 17, Gradle 8.9, Android SDK platform 35, Build Tools 35.0.0, platform tools and NDK 28.2.13676358. Set `ANDROID_HOME` to the SDK and put `adb` on PATH. See [Android Gradle plugin 8.7](https://developer.android.com/build/releases/agp-8-7-0-release-notes) and [NDK Clang target names](https://developer.android.com/ndk/guides/other_build_systems). Gradle calls `build-native.sh` before packaging. For one attached ARM64 test device running Android 11 or newer, run from the checkout root

```sh
gradle -p android --no-daemon assembleDebug
adb install -r android/build/outputs/apk/debug/*-debug.apk
adb shell am start -n dev.inkmosphere/.PaperActivity
```

For an already configured x86-64 emulator, add `-Pabi=x86_64` to the Gradle command. Use a fresh test profile. Uninstalling or clearing app data loses the sheet.

The [Android 17 replay](../proofs/packaged/README.md#native-android)
uses disposable profiles to exercise the system chooser, replace
0.5.1 and 0.6.0 in place, and compare saved ink and gestures.

1. Give an existing authorized coding conversation the constraint “Keep the worker queue in memory. No new datastore.” Use a disposable project.
2. On the blank sheet, pan right twice with two fingers. Draw Client → API → Worker and handwrite a retry note. Pause, pinch and pan back to the blank area. Expect no stray lines or chooser.
3. Swipe up with three fingers. Expect one [system chooser](https://developer.android.com/training/sharing/send) and a complete diagram. Cancel it once. Repeat and attach the PNG to the same chat. Ask the agent to explain the drawing and implement it in the fixture. Check the diff and tests for delayed retry, continued ready work and no datastore. Share alone approves no code changes.
4. After lifting the pen and dismissing the chooser, force-stop and relaunch. Expect the original ink fitted to the screen, without a new share.

```sh
adb shell am force-stop dev.inkmosphere
adb shell am start -n dev.inkmosphere/.PaperActivity
```

If no chooser is available, the drawing stays saved. If saving fails, the app closes the sheet. Preserve its data, check available storage, then reopen. A complete record with a bad checksum blocks opening to protect the original data.
