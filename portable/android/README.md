# Android paper

This is a test-signed APK for Android 11 or later and a current Android System
WebView. It has its own package and storage. Use a test device. Keep the old
app installed to keep any drawings in it. A build signed by a different key
cannot update this test build in place. Uninstalling clears local papers.

Open Inkmosphere for blank paper. After the first launch, long-press its
launcher icon and choose **Example diagram** on launchers with app shortcuts.
The example and your own paper have separate local histories. At first use
Android may interrupt recording for its microphone permission dialog. After
granting permission, start again. No account is needed for the paper.

If the opening notice stays on screen, update Android System WebView and
reopen the app. The WebView bundled with some Android 11 images is too old
to start the editor. Keep Inkmosphere installed to preserve saved work.
If **Save failed** appears while drawing, take a private screenshot before
leaving. The last marks may exist only on that screen.

## Link this phone to OpenCode on Linux

With the matching desktop plugin installed and one trusted Android device
authorized in `adb devices -l`, use `/paper phone sample` in the intended
chat. Use `/paper phone` for your regular linked drawing. Wait for
**Linked to OpenCode**. If you opened the launcher icon, you are on
standalone paper instead.

Drag three fingers down, hold to speak, turn right, then lift to send
the local transcript and a PNG. Lifting without the turn keeps the note
private. A separate three-finger swipe up sends the picture and any draft.
Draw a large ✓ with three fingers to keep a teal proposal, or swipe left
with three fingers to dismiss it. Touch exploration offers **Keep proposal**
and **Dismiss proposal** as separate accessibility actions.

Tap with four fingers to hear a waiting reply. Tap again to stop.
With no reply waiting, the gesture reads your private draft on the phone.
If you choose a voice server on Linux, the paired phone receives the
agent's spoken reply over the link. See “Use a local voice server for
replies” in `PROJECT.md`.

The host saves the linked drawing. The standalone app keeps its own
papers. Use Android Back or `/paper stop` to disconnect. After an interruption, check the
original chat before resending. See “Open linked paper on Android” in
`PROJECT.md` in the package or `portable/PROJECT.md` in the checkout.

## Draw on standalone paper

* Draw with one finger or a pen. Use two fingers to pan or pinch.
* Tap with three fingers to play or stop arrows. Trace each shaft, one wing,
  the tip again and the second wing without lifting the pen.
* Swipe three fingers left to undo or right to redo. Two-finger tap arms a
  rectangular region. Drag across opposite corners with one finger. To clear
  a finished selection, tap with two fingers twice before drawing.
* Swipe three fingers down together and hold to talk. Lift to transcribe
  English locally. Wait for the high chime. Tap with four fingers to hear
  your draft. Tap again to stop. The included voice runs on the phone,
  even without a system speech engine. If needed, the app tries installed
  offline English voices in quality order. Speak again to replace it. Drawing,
  undo or changing the region clears the note.
* A separate three-finger upward swipe offers a frozen PNG to the Android
  chooser. Attach it in the **existing project conversation**. If an app
  always starts a new thread, save the PNG privately and attach it from the
  intended thread. Review the caption and destination before submitting.
  Closing the chooser sends nothing from Inkmosphere. A receiver with an
  existing copy can retain it. The private image URI expires in five minutes.

With touch exploration on, the paper ignores finger input and leaves the
multi-finger gestures to the system. On **Inkmosphere paper**, use the platform
accessibility actions **Start recording**, **Stop recording**, **Cancel recording**,
**Read voice note**, **Share with agent** and **Play or stop diagram**. Recording
and transcription cannot launch the chooser. A connected keyboard also works.
The named commands support voice and handoff. They do not make freehand drawing
fully accessible. The physical TalkBack, mic and pen checks are still required.

## Verify on a device

If Android stops the browser process, the app closes the affected paper
and cancels pending microphone permission and readback. Reopen the paper
to check your last stroke. For a linked paper reconnect from the original
chat. An unfinished stroke or a save in progress may be lost.

On a test device already set up for Android development, install the supplied
test APK. These commands neither configure the device nor open a network port.

```sh
adb install -r Inkmosphere-Android.apk
adb shell am start -n dev.inkmosphere.project/dev.inkmosphere.ProjectActivity -a dev.inkmosphere.project.SAMPLE
```

Check the named actions with TalkBack. Start and cancel, then try backgrounding
the app mid-recording. Confirm the system microphone indicator stops and no
chooser opens. Verify the system still handles its own three-finger commands.
Dictate a fresh instruction, stop and read back. Invoke Share with agent
separately, inspect the chosen region and confirm the correct existing thread.
Send only after approval. The receiving coding agent runs in that conversation,
under its own project permissions. The mobile app never executes code.
