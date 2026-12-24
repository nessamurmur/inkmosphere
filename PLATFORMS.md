# Inkmosphere platform coverage

## Native Linux desktop

The Linux x64 package draws on a GTK 3 canvas and runs the Blood journal
in the app process. The window, draw, Undo, Redo and clipboard checks ran
on X11 and nested Wayland. Eight [X11 clipboard PNGs](tests/blood/clipboard_png.py)
also reached a separate Chromium window with every pixel preserved.
The tests use disposable homes, scripted mouse and keyboard input,
and synthetic English audio decoded with the bundled
Vosk model. The [CPU checks](portable/VERIFY.md#test-the-linux-processor-requirements)
also run both x64 Linux apps under QEMU's Nehalem profile. A physical
pen, microphone and screen reader still need testing.

OpenCode 2.5.1 delivered a private crop to a scripted local provider and
returned an edit for review. The Codex CLI and app-server checks discovered
the tools and exercised a separate line handoff in isolated profiles.
The app-server read a synthetic selection and offered an edit directly
without a model turn. Noninteractive `codex exec` declined tools requiring
approval on the tested client. Both builds kept the drawing unchanged.
The desktop tests also drive the MCP server, expiry and cancellation.
Claude Code 2.1.80 expanded `/paper Planning`, returned a selected image
to a scripted local provider and offered a stroke. Escape, explicit Keep
and Undo ran through the real window. Claude Desktop registration is
covered by configuration tests. A provider account and a live conversation
are outside the automated checks.

## Paper and voice

The [portable editor](paper/browser) runs in a browser, Android WebView
or iOS WKWebView. Its [Blood launcher](paper/host) owns the loopback
service, linked journal and stdio tools. [Paired Android](portable/PROJECT.md#open-linked-paper-on-android)
can use the Linux launcher's paper. Standalone phones share a picture
through the system chooser.

| Build | Exercised | Still needs a device or native OS |
| --- | --- | --- |
| Portable Linux x64 | Extracted package, Chromium, X11, microphone fixtures, clipboard, OpenCode, spoken readback, journal upgrade and restart | Real pen and microphone, browser on Wayland |
| Portable Linux ARM64, ARMv7 and x86 | Ran launchers under QEMU user mode with Chromium on the x64 host | Native hardware and a compatible browser on each target |
| Windows x64, ARM64 and x86 | Ran the executables under Wine, including x64 on an emulated Nehalem CPU and ARM64 on Cortex-A72. Checked the local service, tools, voice and installer | Native Windows, permissions, browser launch, clipboard and audio |
| macOS Apple silicon | Cross-built and inspected the Mach-O application, bundle and property list | Running on macOS, microphone, signing and notarization |
| [Native Android](android/README.md) | Built arm64 and x86-64, exercised JNI, Activity, touch, eraser, private journal and chooser with host tests. Installed x86-64 builds on Android 11, 12L, 13, 14, 15, 16 and 17 emulators. Checked recovery after process death. Android 17 also passed upgrade and downgrade, stylus and multi-touch simulation, and PNG delivery to a test app | Physical pen and multi-touch timing, sharing into a real chat and ARM hardware |
| [Android WebView](portable/android/README.md) | Built the development APK. Replayed 90 modeled transitions against the Android callbacks with Robolectric. Exercised touch, linking and local speech in Chromium. Confirmed the update notice on Android 11 with WebView 83 | WebView on the Android 11, 12L, 13, 14, 15, 16 and 17 software emulators failed to display a standalone HTML control with the newer engines tested. Check rendering on a device, plus microphone, wireless debugging, TalkBack and attachment to the intended chat |
| [iOS 17+](portable/ios/README.md) | Prepared and inspected the Xcode project. Ran bundled resources in Chromium and Linux WebKit 17.4 and 26.5 with simulated platform callbacks. Checked speech, storage, accessibility flag, sharing and recovery | Xcode build, signing, Pencil, VoiceOver and on-device speech and sharing |

Portable mobile accessibility actions separate starting, stopping, canceling
and sharing. Touch exploration or VoiceOver disables finger gestures.
Test those mappings on hardware before relying on them. The desktop browser
edition needs a Chromium-compatible browser with WebAssembly support.
Check browser availability separately, especially on 32-bit platforms.

## Boundaries and reproducibility

- [Shared paper](paper/ink) owns event validation, projections, crop geometry,
  history, contact handling, review, delivery and PNG rendering. Digital
  Paper 1 journals remain readable across the rewrite.
- [Storage](paper/store) handles locking, checksummed frames and recovery.
  [Desktop](paper/app), [Android](paper/mobile) and [portable](paper/portal)
  call the same code for durable changes.
- JavaScript binds browser, speech, worker and OpenCode SDK APIs. Java binds
  Android activities, device input and sharing. Swift binds WebKit, storage,
  accessibility and speech. The [32-bit adapter](portable/abi32/README.md)
  supplies platform calling conventions that the pinned compiler lacks.
- Use the [verification guide](proofs/README.md) for commands, prerequisites
  and limits. [Portable builds](portable/VERIFY.md) list all target names.
