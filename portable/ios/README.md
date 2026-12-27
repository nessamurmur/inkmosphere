# iPhone and iPad handoff

The Xcode project targets iOS 17 and newer. The handoff includes the generated
folder with the same Blood WebAssembly paper, gesture logic and drawing example
as the desktop app. Keep that folder beside the project. In a source checkout
run the portable asset build first and use esbuild 0.25.12 to regenerate it.
Another version prints a warning.

```sh
python3 portable/ios/prepare.py
cd portable/ios
xcodebuild -project Inkmosphere.xcodeproj -target Inkmosphere -configuration Debug -sdk iphonesimulator CODE_SIGNING_ALLOWED=NO build
```

For the prepared handoff start in this directory and run the xcodebuild
command only. Use an already configured development team in Xcode to run on
an authorized device. There is no certificate, signed IPA or Apple account in
the handoff. Linux checks parsed the project and Swift syntax and exercised the
bundled JS against a simulated bridge. Xcode compilation and device tests are
open.

If **Save failed** appears, keep the paper open and take a private
screenshot. The editor stops dictation and further edits. The latest
marks may still be visible without having reached storage.

The sheet starts blank. Long-press the app icon for **Example diagram** or
**My paper**. Draw a one-stroke arrow and tap with three fingers to play.
Two fingers pan and pinch. Tap with two, then drag with one to restrict the
next picture. Three fingers down and hold records, release transcribes. A
different upward swipe offers one PNG to the system chooser. Save the image
privately first if the receiving app starts a fresh thread. Attach in the
existing project conversation, check the caption and request the change.

With VoiceOver on, use the custom actions on **Inkmosphere paper**. Try
**Start recording**, then **Cancel recording**. Start again, background the app
and check that capture stops. Return and check **Stop recording**, **Read voice
note** and finally **Share with agent**. Confirm the system keeps its own
multi-finger commands and that a tap, stop or dismissal never sends the drawing.

Readback uses the highest-quality installed English system voice available.
At equal quality it prefers the system choice and your English dialect.
Personal and novelty voices are excluded.

The native speech adapter requests mic and speech access only on a recording
action. Repeat after each permission prompt. VoiceOver reads
**Hold to talk after permission**. It checks for on-device US
English recognition and requires that mode. No cloud fallback. The native
journal stores only drawing events in app support files. Check restart,
permission denial, local voice availability, audio feedback,
Pencil input, iPad chooser presentation and VoiceOver on a real device.

See Apple's documentation for [on-device recognition](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/requiresondevicerecognition),
[custom accessibility actions](https://developer.apple.com/documentation/uikit/uiaccessibilitycustomaction)
and [the WebKit reply channel](https://developer.apple.com/documentation/webkit/wkscriptmessagehandlerwithreply).
