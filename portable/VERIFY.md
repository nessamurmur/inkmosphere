# Reproduce the paper and voice checks

For a first run use [START-HERE.md](START-HERE.md). For a live project and
reviewable canvas edits use [PROJECT.md](PROJECT.md). This page is for
rebuilding and checking the results without sending anything to a real chat.

Run the [formal models and generated checks](../proofs/README.md) with
`bash proofs/verify.sh`. It also rebuilds, extracts and drives the Linux
package with Bombadil. The device and speech replays below test additional
paths.

For two problems from Inkmosphere's own code, try the [conversation
exercises](../proofs/opencode/CONVERSATIONS.md). Each starts with an
ambiguous diagram and uses a second, smaller picture to answer a question.

## Build from source

Use the [installer](../INSTALL.md) to set up a project. For the portable
desktop ZIP alone, `python3 -IB portable/build.py` selects the machine's
OS and CPU. The release and test host is x86-64 Linux. Cross-build there
when the target has no supported Blood toolchain.

Use Python 3.12, Bash, [Blood 0.0.20](../NATIVE.md#build-from-source), Clang 19,
wasm-ld, Zig 0.15.2 and esbuild 0.25.12 on PATH. Another esbuild version
prints a warning. The three
[32-bit targets](abi32/README.md) also require the LLVM 19 development
package and a C++17 compiler. The build tests used Node 26.4. Android
needs JDK 21, Maven, unzip, keytool and sha256sum. The first build
fetches dependencies from the package registries, Google Maven, Alpha
Cephei, GitHub and Hugging Face. Each fresh Android output directory
gets a new development signing key. Keep the key private and back up
papers before switching builds.

```sh
blood pkg fetch
bash portable/build.sh all
bash portable/android/build.sh portable/dist/speech portable/dist/android
python3 -B portable/ios/prepare.py
python3 -B portable/mobile_package.py portable/dist android ios
python3 -B portable/tests/packages.py portable/dist/Inkmosphere-*.zip
```

For one desktop platform replace `all` with a target such as `linux/amd64`,
`linux/arm64`, `windows/amd64`, `windows/arm64` or `darwin/arm64`.
`linux/386`, `windows/386` and `linux/arm` (ARMv7) are also available.
Use `assets` for just the shared files. The build verifies Vosk, KittenTTS,
the voice pack, pronunciation data, ONNX Runtime and notices. Set `PAPER_CACHE`
to a populated local download cache for repeat builds. A damaged file in
the cache is downloaded again. Use `wasm` to build
only the Blood editor and OpenCode modules into `target/blood`. Set
`PAPER_JOBS` to limit compiler concurrency. Rebuilds can differ in ZIP
metadata, toolchain or test signing identity. Compare extracted content and the binary headers.

The [Android guide](android/README.md) has installation and physical checks.
The [Apple guide](ios/README.md) has the Xcode command. Compiling Swift
requires an Apple SDK. The desktop packages need a Chromium-compatible
browser for microphone, clipboard and WebAssembly support. Close any other
copy of the portable launcher before running the tests.

## Unit, property, model and restart checks

The [verification guide](../proofs/README.md) lists the native Linux and
browser prerequisites. The Android checks run offline once their Maven
dependencies are available.

```sh
bash proofs/verify.sh
bash quint/check.sh
bash quint/replay.sh
bash android/verify-linux.sh
```

For packaging-only checks, `python3 -IB scripts/test_install.py` simulates
different platforms, inspects real archive extraction and checks that bad
checksums and untrusted links fail. `python3 -IB scripts/test_build.py`
checks damaged downloads, the esbuild warning and the rewrites of compiler
output. `tests/blood/emulated.py` exercises
the other Linux launchers under QEMU. The portable gesture test
feeds 4,374 three-contact combinations through the actual input handler,
checks 60 interruption cases, exercises separate accessibility commands
and checks arrowhead direction at 360 angles, three scales and five times.
This does not simulate a complete screen reader.

### Test the Linux processor requirements

The Linux and Windows 64-bit packages set `BLOOD_CPU=generic` for the
launcher or native app. The default compiler profiles can emit x86-64-v3
or ARM Large System Extensions (LSE) instructions before main starts.
The previous Inkmosphere release also ran on older processors.

Install `qemu-user` and `libc6-arm64-cross` on Ubuntu. Run the full
suite with `PAPER_QEMU_ARM64=/usr/aarch64-linux-gnu` to repeat the
Nehalem and Cortex-A72 checks in CI. To check the extracted programs
from a release instead, set `assets` to its ZIP directory and run

```sh
python3 -IB tests/blood/emulated.py "$assets"/Inkmosphere-v*-Linux-x64.zip \
    --sysroot / --cpu Nehalem
python3 -IB tests/blood/emulated.py "$assets"/Inkmosphere-v*-Linux-x64-Portable.zip \
    --sysroot / --cpu Nehalem
python3 -IB tests/blood/emulated.py "$assets"/Inkmosphere-v*-Linux-ARM64.zip \
    --sysroot /usr/aarch64-linux-gnu --cpu cortex-a72
```

The native check drives GTK on a private X display and tests journal
recovery and MCP. The portable checks exercise the launcher, tools and a
local voice fixture. If you add `--desktop DIR --` and browser arguments,
the browser itself runs on the test host.

When running the Windows package under a slow emulator, use its
embeddable Windows Python to run
`python.exe tests/blood/portable.py --handler-timeout 40 PATH_TO_EXE`.
This allows the synthetic URL handler 40 seconds to start. The default
is four seconds. The conversation and HTTP deadlines are unchanged.

### Example worker

From `examples/worker` use the commands in its [README](../examples/worker/README.md).
The worker in each ZIP is under `example`. Test the implementation and
formal specification together. The fixed-point check uses two job IDs,
three outcomes and one-second ticks. The inductive proof is for one job.
It assumes a monotonic clock, returning work and fair dispatch for progress.
The model neither guarantees exactly-once effects outside this process nor
survival of the in-memory queue after process exit.

With the worker's Python dependencies installed, run
`python3 -B portable/tests/worker_faults.py examples/worker` from the
checkout, or give it the extracted package's `example` directory. The test
inserts five defects one at a time into temporary copies. Each must fail a
unit assertion and exhibit a counterexample in the fixed-point or generated
checks. This is separate from the two negative controls in the solver.

## One offline replay from the packages

On Linux, extract the desktop, Android and source ZIPs side by side.
Run the following commands from the root of the extracted source.
For repeatable microphone input, the fixture script uses FFmpeg with
the flite filter (tested with 7.1.5). It generates eight WAVs for this
replay and the [two code exercises](../proofs/opencode/CONVERSATIONS.md).
For a listening demo, use a natural voice for those lines and capture
the app's actual reply audio. The fixture script only simulates dictation.
Different voice builds can affect the recognized words. The test compares
the actual transcript with each expected request. Install
Xvfb, xauth, xclip, xdg-utils and a sandbox-capable `/usr/bin/chromium`.
Use an ordinary unprivileged account. On the check host the browser was
Chromium 156. Do not disable the sandbox. Prepare the test tools once.

```sh
python3 -B portable/tests/voices.py ../audio
python3 -m venv ../checks
. ../checks/bin/activate
python3 -m pip install playwright==1.62.0 Pillow==13.0.0 python-xlib==0.33
mkdir ../tools
npm install --prefix "$PWD/../tools" --ignore-scripts --no-audit --no-fund --save-exact @opencode/cli-linux-x64@2.5.1 @opencode/sdk@2.5.1 mcporter@0.18.0
```

Try the linked Linux path with the same tools. Choose a new output
directory for every run. Close any other local paper first.

```sh
xvfb-run -a -s '-screen 0 1280x900x24 -nolisten tcp -noreset' \
  python3 -B portable/tests/connected.py ../Inkmosphere ../tools ../audio ../linked-1 --installed
```

With `--installed`, a disposable home gets two setup runs from the extracted
package. The client must discover the generated project plugin. The last
step disconnects and compares the project settings and saved drawing byte
for byte. Omit this option to exercise the manual plugin configuration.
Run `python3 -IB scripts/test_install.py` for the target and ZIP checks.

Repeat the installed run with a fresh output folder and `--switch` to
open two regular sheets alternately. It draws in each with simulated input,
compares the recovered frames and verifies that both conversation histories
are unchanged and the journals are distinct. This mode sends no prompts.

The actual OpenCode SDK receives `/paper sample`, starts the selected
launcher and stores the text and inline PNG in a disposable chat. The
test opens the launch URL in an instrumented browser and supplies an
offline scripted provider and synthetic microphone. It checks the earlier
constraint, a second untouched chat, disconnection, retry, region privacy,
MCP image equality, a correction between read and reply, both proposal
types, no save on preview or discard, explicit Keep, reload and pixel-exact
Undo. No account or live reasoning is involved.

The connected check uses Chromium pointer events and simulated touch on
Linux. It interrupts a check mark, tries a straight drag and leaves one
finger behind. It checks exact pixels and journal bytes, dismisses the
preview, then keeps a fresh proposal with three coordinated contacts.
A two-finger hold arms the lasso. The next spoken turn and the accepted
animation use gestures. The terminal test keeps the keyboard route covered.
These are browser checks, independent of the phone app replays.

For an upgrade, extract two trusted Linux x64 packages in different
directories. Use a fresh output folder. With the same Chromium and
Playwright setup, run

```sh
python3 -B portable/tests/upgrade.py ../older/Inkmosphere ../current/Inkmosphere ../upgrade-check
```

This uses a disposable home. It installs the older package for two projects,
draws on its real offline example and upgrades one link. It checks the
reopened pixels and journal, Undo in the new app, settings, dry run,
local plugin edits, stale unlink, downgrade refusal and the other project.
It never loads your own OpenCode profile.

The linked replay exercises `reply_on_paper` with a scripted question after
the first retry. It offers only an online system voice, checks that the
browser starts the bundled 24 kHz voice instead and saves the actual
playback buffer as `question.wav`. Listen for the question in `question.txt`.
The replay also checks Escape, loss of focus and a change of scope.
The APK replay checks that a second four-finger tap cancels startup or
playback. Neither measures physical speakers or screen-reader output.

To check an [optional local voice](PROJECT.md#use-a-local-voice-server-for-replies),
use a disposable profile and a synthetic question. Press **A**, check the
server received only that question and the configured settings, then stop
playback. Stop the server and press **A** again. The bundled voice should
read the same reply. **T** should read a private draft with no server request.

To exercise the terminal UI too, use an isolated Linux test machine with
`xfce4-terminal`, Xvfb, xdg-open, Tesseract and the same desktop dependencies.
Run from the project root with the tool directory prepared above.

```sh
python3 -Bu portable/tests/terminal.py \
  ../tools/node_modules/@opencode/cli-linux-x64/bin/opencode \
  ../Inkmosphere ../audio ../terminal-1
```

This opens a private X11 display and fresh home. It checks the configured
model list before typing an earlier constraint and `/paper sample` in
OpenCode. Chromium receives a synthetic mic and simulated keys. The
offline fixture provides scripted answers at the model boundary. The
terminal runs the installed plugin and the read and proposal tools.
No automatic tool approval is enabled. Keep the output private.

OpenCode's real read and edit tools fix a disposable worker with four
retries and a one-second delay. The script supplies the answer. The
verifier requires failing tests and a counterexample first. It checks
the corrected code against the reference before running the tests and
finite model again. For generated and solver checks too, install
`examples/worker/requirements.txt` in the active test environment and
append `--properties` to the replay command. Inspect `worker.diff`,
`worker-before.txt`, `worker-tests.txt` and `exchange.json` in the output.
The exchange records just the fixture constraint, scripted replies and
public example images. It excludes session and share identifiers.

For the optional Apple simulation, copy the `generated` directory from the
extracted Xcode project into `portable/ios/` or prepare it from
source first. Then run this with a new output directory.

```sh
bash portable/tests/replay.sh ../Inkmosphere \
  ../Inkmosphere-Android/Inkmosphere-Android.apk ../audio ../tools ../run-1
```

The first check really launches `./inkmosphere --sample` through xdg-open
in a disposable X11 session. Subsequent browser checks open the private
link from the launcher's `--no-open` mode. The suite replays all 491
points on a blank page, animates the arrows, feeds synthetic speech to
the packaged local recognizer and compares a standard MCP client's image
with the app output. It checks a separate image copy, a restricted region,
revocation and a stale proposal. It drops the first successful Keep
response, restarts the launcher and checks Undo and Redo. Test proposals
are deterministic. The interruption check releases a real recognition
result after cancellation and checks a fresh, deliberately scoped retry.
It acquires and stops Chromium microphone tracks, then schedules the
test WAV on the same audio clock as the recorder for the delayed result.
This avoids losing input frames under scheduling pressure. The application
worklet and the offline model must produce the exact expected transcript.
Use `--device-clock` with `portable/tests/interruptions.py` to exercise
Chromium's live timing throughout. The other desktop checks use the
file-backed device directly by default.

On a busy host, pass `--recorder-clock` as the first argument to
`replay.sh` or `dialogue.sh`, or append it to the `connected.py`
command above. The desktop checks still open a live test track and send
the WAV through the worklet and offline recognizer. Each recording gets
its own completion signal. The desktop replay also records a second
note on the same page and checks that only the new words accompany the
selected ink.

The same flag schedules each WAV into a new Web Audio stream for the
simulated Android checks. The app still opens its test microphone.
The test feeds the stream to Chromium's MediaRecorder, so the app still
decodes a compressed clip and runs the same local recognizer. The test
requires the original track to end and the replay context to close.
This covers gestures, named commands, follow-ups and both turns on a
tablet. Without the flag, MediaRecorder uses the file microphone directly.
Run both modes in separate output directories to check for differences
in capture timing. The expected words and images are the same in both.

A separate disposable OpenCode SDK instance has two test conversations
and a scripted provider. It checks image parity, permission denial,
provider outage, isolation between conversations and withdrawal. No model
service or existing user history is involved. The mobile browser run reads
the signed APK's resources with a simulated Android bridge and chooser.
Apple speech, storage and accessibility flags are simulated in Chromium.
These checks exercise the portable engines. They cannot establish physical
microphone quality, screen-reader behavior, native phone delivery or a live
provider's interpretation of a drawing.

## Optional Codex discovery on Linux

With a trusted extracted package and the Codex CLI on PATH, run this
from the source root. Tested with Python 3.12 and Codex 0.172.0-alpha.2.

```sh
python3 -B portable/tests/codex_catalog.py "/path to/Inkmosphere/inkmosphere"
```

This uses disposable empty homes and process-only settings. It checks
`codex mcp get` and the [app server](https://developers.openai.com/codex/app-server/)
`mcpServerStatus/list` response over stdio. A missing launcher must
offer no tools. The extracted launcher must expose the two scoped reads,
both proposal schemas and the short reply schema. The check never opens a coding thread, calls a
tool or submits a prompt. Live delivery still needs the check below.

## Android to an existing OpenCode chat

Install matching packages on a Linux host and one trusted test device.
Follow the [pairing steps](PROJECT.md#open-linked-paper-on-android).
Use synthetic ink and disposable chats. Keep the launcher and phone
unlocked. Leave the system clipboard alone throughout.

1. In one chat say “Keep the worker queue in memory. No new datastore.
   When I send my sketch, connect my final two dots with one upward
   arrow to Worker. Use the last two strokes from read_ink for the exact
   tail and tip. Tell me the storage rule and the handwritten retry
   count and delay. For now just acknowledge.” Leave a second chat
   untouched. Count user messages in both.
2. Run `/paper phone sample`. Mark a dot above “retry”, then a second
   just beneath the Worker box, left of the curved arrow. Drag three
   fingers down, speak and lift without turning. Check that neither
   chat has a new message. After pairing, `adb reverse --list` should
   show no Inkmosphere rule.
3. Drag three fingers down again, say “Show me the way back to the
   worker,” move them right and lift. Expect one new user turn in the
   original chat with the recognized words and one inline PNG, including
   the two dots. No chooser should open. Check the reply against the
   earlier requirement and the drawing. Check the second chat again.
4. Check that the teal arrow connects the dots and points up. Swipe left
   with three fingers to dismiss. The journal and drawing must match
   the state before the preview. Send a fresh request, keep a good
   preview with a three-finger ✓ and check for one new draw event.
5. Run `/paper stop` and `/paper sample` in the same chat. Confirm the
   kept stroke on desktop. Undo it, stop and reopen on Android. Check
   that the original ink remains. No extra user turns should appear.
6. Use Android Back. After the screen closes, reopen with `/paper phone`
   in another chat without running `/paper stop`. Expect that chat's own
   drawing. Stop the link when done.

The Blood launcher tests in `tests/blood/phone.py` use a temporary Unix socket and simulated ADB to check
device selection, rejected tickets, duplicate requests and disconnection
before a claim. They cannot establish WebView microphone access. Test
that on Android with the packaged APK.

## Live acceptance in one existing conversation

1. Use a disposable project already available in the intended agent chat.
   In an earlier turn tell the agent “Keep the worker queue in memory.
   No new datastore.” Do not add that text to the sheet or the spoken note.
2. Draw Client → API → Worker with a handwritten “retry 3x, wait 2s”.
   Play it. Dictate “Please implement the retry policy and run the tests.”
   Stop and review the note. There should be no new conversation message.
3. In `/paper`, press Ctrl+Enter for the draft. Also try Shift+V alone
   in a fresh trial, releasing V before Shift. Expect one user message
   containing the spoken request and one picture. In a standalone window
   share deliberately using the [desktop](START-HERE.md) or
   [phone](android/README.md) instructions. Check the image and target chat
   before submitting. A pasted image is enough. For local desktop MCP,
   paste the copied request instead. If the chat lacks the tool or a provider
   fails, stay in the same chat and retry the same scope after recovery.
4. Require the agent to name the flow, apply the earlier constraint and
   explain the retry count. Inspect the project diff and run its tests.
   For this fixture check four total attempts, independent ready work, a
   two-second minimum delay and no persistent store. Request the generated
   properties, model bounds, assumptions and a failing negative control.
5. From a phone, select only API → Worker plus the retry note. Dictate
   “Show how many seconds each job has to wait.” Submit to the same project
   chat. Verify the new image excludes Client, the countdown rounds up,
   finished jobs have no countdown and querying time leaves the queue alone.
   Try a note with an unreadable delay in a separate trial. The agent should
   ask for that delay before editing. Check the actual files and other chats.
6. In `/paper`, select just API, Worker and the note. Hold Shift+V to ask
   for a return arrow to Worker. Check the image excludes Client and the
   reply is a temporary teal stroke. Discard with Esc, ask again and Keep.
   Reopen and undo it. Correct a stroke before a reply in a separate run.
   A late proposal must leave the corrected drawing alone.
7. Ask “If the worker runs out of retries, what should we decide first?”
   Request a question via `reply_on_paper` and in chat. Listen with **A**.
   Confirm the question matches the reply in the same chat and nothing
   changed on paper. Interrupt it with Esc and listen again. Reply using
   Shift+V. Check that only this last action created a new turn.
