# Verifying the Blood implementation

Start with [the executable specifications](../paper/models/README.md).
Their package imports no app code. The 24 bounded graphs cover 73,676
distinct states in total, with 119 safety checks and four fair-progress
properties. The counts add separate graphs. They do not describe every
possible combined state of an operating system, device and application.
See the [verification results](RESULTS.md) for the tested revisions,
measured differences and defects that changed the implementation.

## Run the checks

Use Linux x64, Bash, [Blood 0.0.20](../NATIVE.md#build-from-source),
Clang 19, wasm-ld 19 and Python 3.12. Run these commands from the checkout root.
Choose a row according to what changed. Each longer run includes the
earlier checks.

| Command | What runs |
| --- | --- |
| `blood pkg fetch` then `BLOOD_NO_VERDICT_CACHE=1 blood test --engine native paper/models --timeout 300` | Model exploration, progress, generated cases and named negative controls |
| `bash proofs/verify.sh --blood` | Check, lint, native tests, oracle and Wasm builds, faulty implementations in scratch copies |
| `bash proofs/verify.sh --logic` | Adds Node, Hegel, two more Wasm controls, example exercises, installer, offline delivery and site build tests |
| `bash proofs/verify.sh` | Adds the standalone site, extracted Linux desktop and portable apps, subprocesses, forced restarts, GUI, local speech, Chromium with simulated Android and Apple bridges, and Bombadil |
| `bash proofs/verify.sh --recorder-clock` | Same full suite with clocked WAV playback for busy CI machines |

The first fetch verifies the seven pinned packages in [package.lock](../package.lock).
The logic tests use Node 24 or newer and npm. They install locked test
dependencies in `quint` and `proofs/hegel` with lifecycle scripts disabled.
Avoid concurrent installers in the same checkout. The full run also needs
the [native](../NATIVE.md#build-from-source) and [portable](../portable/VERIFY.md)
build tools, GTK 3, Xvfb, xauth, xkbcomp, xclip, unzip, FFmpeg with flite and a
sandbox-capable Chromium as an ordinary user. The build downloads speech
assets and verifies their hashes. Use a virtual environment for the drivers.

```sh
python3 -m venv ../paper-tests
source ../paper-tests/bin/activate
python3 -m pip install playwright==1.62.0 Pillow==13.0.0 python-xlib==0.33
export INK_CHROMIUM=/usr/bin/chromium
bash proofs/verify.sh
bash quint/check.sh
bash quint/replay.sh
python3 -IB scripts/check.py
```

The [independent Quint suite](../quint/README.md) also needs Java 21.
Set `PAPER_CACHE` to a writable dependency cache and `PAPER_DIST` to a
dedicated output folder if needed. Close any portable launcher first.
Only one launcher can bind the loopback port. The test drivers use
temporary homes, synthetic drawings and simulated microphones. The
OpenCode, Codex and Claude Code command-line checks below are separate.

## What connects a specification to the product

| User-visible contract | Evidence |
| --- | --- |
| Retries return the original revision. A rejected edit leaves the sheet unchanged. Undo restores the drawing and an edit clears Redo. | [All 398,406 History edges](../paper/ink/history_tests.blood), longer generated histories, a native model oracle and [7,200 Quint transitions through Wasm](../quint/replay.sh) |
| A pen owns its stroke. A second finger navigates. Cancellation and erasing cannot add ink. | [All 432,454 Tablet and 520 Pointer edges](../paper/ink/input_tests.blood), [Android swipes](../paper/mobile/swipe_tests.blood), X11, Wayland and JNI tests |
| Typing a new name clears any highlighted row. Saving a copy requires a name and keeps the original file intact. | [All 513 Picker transitions](../paper/store/picker_tests.blood), [Unicode clipboard, editing and rapid submit in GTK](../tests/blood/titles.py) |
| Repeated pastes keep the exact selection until the clipboard changes owners or a new copy succeeds. | [All 30 Clipboard transitions](../tests/blood/clipboard.py) replayed on X11, [a delayed request after editing](../tests/blood/session.py), [successive reads of a long drawing](../tests/blood/repeated_paste.py) and [a Wayland paste](../tests/blood/wayland.py) |
| Every pasted pixel matches the same drawing requested through MCP. Transparency or more than 256 colors uses the regular encoder. | [Palette model](../paper/models/palette.blood), [4,096 small drawings, generated cases and overflow checks](../paper/clip/encode_tests.blood) and [eight real X11 pastes into Chromium](../tests/blood/clipboard_png.py) |
| Acknowledged edits survive loss of the writer. A failed write stops accepting new edits. A corrupt record cannot silently disappear. Once another file has the name of an open paper, the next stroke is refused. A replacement during a write can still lose that one stroke. | [12,577 Journal states](../paper/store/journal_tests.blood), [a paper moved, deleted or replaced while open](../paper/store/replaced_tests.blood), every final byte cut and single-bit corruption in a test frame, generated power loss, [real process kills and file locks](../tests/blood/journal.py) |
| Loading errors stay visible. A failed save keeps the existing ink visible and stops pending recording. | [175 Availability transitions](../paper/browser/availability_tests.blood) and [four startup or storage failures in Chromium](../tests/blood/availability.py) |
| A crop shares only in-bounds ink. The world origin stays private. An offer needs the right picture, target, revision and a deliberate Keep. | [Exact crop comparisons](../paper/ink/crop_tests.blood), [review gate](../paper/ink/review_tests.blood), [12,348 line transitions through MCP](../paper/portal/line_tests.blood), [desktop clipboard and chat](../tests/blood/session.py) |
| Expiry, disconnect, cancellation and a newer request invalidate old work. A private claim delivers once. | [Delivery frames](../paper/ink/delivery_tests.blood), [chat binding](../paper/client/binding_tests.blood), [receipt and readback policy](../paper/portal/policy_tests.blood), [the characters a reply may use](../paper/ink/reply_tests.blood), [ADB transport and tunnel checks](../tests/blood/phone.py) |
| Dictation cannot submit itself. Delayed callbacks and interrupted playback stay silent. | [Recording](../paper/ink/voice_tests.blood), [playback](../paper/browser/playback_tests.blood), [local Vosk decoding](../tests/blood/voice.py), [browser interruptions](../portable/tests/interruptions.py), [refused and retried recordings](../portable/tests/refusals.test.mjs), [a failed recorder download](../portable/tests/recovery.py) |
| Repeated setup preserves user files and existing client settings. | [All eight ownership decisions](../paper/setup/ownership_tests.blood), [the text and folders of release 0.5.1](../paper/setup/released_tests.blood), [refused packages and folders](../paper/setup/guards_tests.blood), [native package](../tests/blood/installation.py), [portable package](../tests/blood/portable_install.py) and [upgrade replay](../portable/tests/upgrade.py) |
| Practice approval, playback, draft privacy and eviction work offline. | [45,900 transitions](../paper/practice/practice_tests.blood), 100 real Undo slots and [Chromium checks](../site/test_practice.py) with external requests blocked |

Blood properties use fixed seeds, tapes and shrinking. The CI gates fail
on refused cases, missing witnesses or unexpected graph sizes. The
[negative controls](controls.sh) plant one fault at a time in every package
the app is built from and require the intended test to run and fail. The
models carry their own. A compiler error cannot stand in for a detected defect.
[Hegel](hegel) runs 500 generated cases per property in the verification
script. [Bombadil](hegel/browser.py) tries a deliberately false property
before driving the packaged browser in linked and unlinked modes. It
checks the resulting journal, playback, cancellation and disclosure
boundaries. Its action counts can differ across runs.

For a larger sample, run `python3 -IB proofs/properties.py`. The
[driver](properties.py) copies only the Blood workspace, adds 1,000,000
to the starting seed of each property and multiplies each trial count by
12. It runs the release build of the full native test suite. Specify
`--offset` and `--scale` to repeat another campaign. Blood reports the
seed and minimized tape on failure. The model bounds, property bodies
and application sources stay the same. Avoid overlapping `blood test`
commands within one checkout because the second can supersede the first.

## Compare with the previous implementation

Use a full Git checkout containing `119eba218dac87beb34b1d964ae641c10eba6589`.
The runner builds an independent reference from a temporary Git archive.
The legacy tools are needed only for this comparison. The reference
build used Rust 1.100.1 with the wasm32-unknown-unknown target, Go
1.26.12, Gleam 1.19.2 and Erlang/OTP 27. The port uses none of these
runtimes to open or save paper.

```sh
bash proofs/compare.sh
bash proofs/compare.sh --all
```

The short form compares the public engine, gestures, speech preparation,
captions and offline practice. Gestures may differ from 0.5.1 only when
the system cancels a touch. The [comparison](../tests/blood/gestures.mjs)
names each allowed difference and counts it. The full form adds both desktop packages,
cross-version file access, linked sharing, speech, restart and setup.
A successful full run writes a self-contained visual comparison to
`target/blood/comparison.html`. Open it offline to inspect the two lowest
scores by test set, a recovered hairline and paired application frames.
The percentages are computed from the original exports. The desktop and
browser screenshots show the tested workflows and have no effect on scoring.

For matching dictation inputs, the comparison schedules each WAV on the
recorder's Web Audio clock. Both builds still open a Chromium microphone
and run the worklet and offline recognizer. This keeps a busy test host
from dropping intervals of the fixture between two audio clocks. The
desktop run in `proofs/verify.sh` uses Chromium's file microphone directly.
The [Blood CI job](../.github/workflows/blood.yml) uses `--recorder-clock`
to match the comparison. Both require the full expected transcript.
The clocked run records a follow-up without reloading the page, checks
the new words and compares the selected paths. The [OpenCode and package
replays](../portable/VERIFY.md) also accept this option for desktop turns.
Run one at a time. Use disposable data. For separate native package
upgrades, pass a trusted earlier package to
`python3 -B tests/blood/installation.py NEW --previous OLD`.

To measure desktop responsiveness, use two **release** executables on a
quiet Linux x64 host. Do this separately from the source comparison, which
uses an unoptimized reference for some of its checks.

```sh
ICED_TEST_BACKEND=tiny-skia python3 -B tests/blood/timing.py OLD/inkmosphere NEW/inkmosphere --pairs 6 > runs.jsonl
python3 -IB proofs/measurements/report.py runs.jsonl --html runs.html
```

The [timing driver](../tests/blood/timing.py) alternates run order. It uses
the [2,049-stroke paper](../tests/blood/volume.py), a fresh home and a new
X server each time. It times startup to visible ink, Ctrl+Shift+C through
reading a PNG with xclip, a second paste, and three Undo/Redo pairs through
observation of each new journal line. Seeing a line does not measure the
time to sync it. It then draws 17 segments, waiting for visible ink four
pixels behind each new pointer location before moving to the next. These
are mouse events on Xvfb. They exclude physical input and display latency.
Where Linux exposes the data, the driver also samples proportional memory
for the app and its children after opening and after editing. These local
observations vary with the host and do not decide whether a build passes.
The [chart tool](measurements/report.py) reads the JSON lines, checks the
pairing and recomputes every median before writing a new file. Use a
fresh output path for each report. To recompute all stored summaries,
including repeat requests and their 95th percentiles, run
`python3 -B proofs/measurements/check.py`. The [guide and example
check](../scripts/check.py) also runs it.

The [edit timing test](../tests/blood/edit_frames.py) measures when the
change becomes visible. It draws a vertical stroke between two columns
on the long paper. Each key press has two timings, one for a complete
journal line and one for the stroke disappearing or reappearing. The
test also requires the neighboring strip to show unmarked paper in
the same frame. It checks the journal prefix, the checksum of each
record and the target of every edit. There are six Undo/Redo pairs per
launch. Each application summary uses the median of its launch medians.

```sh
ICED_TEST_BACKEND=tiny-skia python3 -B tests/blood/edit_frames.py OLD/inkmosphere NEW/inkmosphere --pairs 12 > edits.jsonl
```

The [PNG paste check](../tests/blood/clipboard_png.py) needs Xvfb and
xclip. It uses Pillow to compare the entire clipboard picture with a fresh
MCP export. Passing `--chromium` also opens a browser on each private X11
display and pastes into an offline tab. The recipient must get exactly
one picture, no text and the same pixels. Use a new output directory.

```sh
python3 -B tests/blood/clipboard_png.py PACKAGE/inkmosphere --chromium chromium --save pngs
```

The [repeated paste test](../tests/blood/repeated_paste.py) isolates the
clipboard portion. For each launch it times Ctrl+Shift+C through the first
paste and verifies that each subsequent request yields the identical PNG.
It closes the app and checks that copying left the journal intact. Use
`--count` for additional reads per launch and `--pairs` for new launches.
It reports milliseconds and the nearest-rank 95th percentile of repeat reads.

```sh
ICED_TEST_BACKEND=tiny-skia python3 -B tests/blood/repeated_paste.py \
    OLD/inkmosphere NEW/inkmosphere --pairs 48 --count 10 > pastes.jsonl
```

[Structured comparisons](../tests/blood/engine.mjs) compare results and
ink geometry exactly. Invalid wire shapes must be rejected by both builds.
The Blood decoder also rejects unexpected fields on Undo and Redo.
[Pixel comparisons](../tests/blood/pixels.py) require the same dimensions,
opaque pixels, at least 99.5% mean and 98% worst overlap. The score sums
per-channel minima divided by maxima after subtracting from white. A
large empty margin cannot improve it. Eighteen reference images had no
visible ink. The test requires those specific paths to produce a blank
reference and a continuous nonwhite line in Blood, and counts them
separately. Both the original image group and each of the 13 sampled
curve groups must individually reach 99.5% mean overlap.

The [long paper replay](../tests/blood/volume.py) opens a 2,049-stroke
journal with 81,920 points, including one 16,384-point stroke that
spans several decoder buffers. It exports the whole sheet on X11,
undoes and redoes the last stroke, then repeats after restart. Each run
checks the original byte prefix, checksums, revision numbers and edit IDs.
Two Blood runs must produce identical ink. The previous desktop and the
Blood build must agree on dimensions and have at least 98% ink overlap.

## Failures that changed the implementation

- Simulated loss of power dropped a newly created file even after its
  data had synced. The writer now syncs the parent directory before
  acknowledging the first edit and rechecks uncertain retries.
- Generated gestures exposed pen takeover and modifier errors. The
  integration checks also caught a missing preview notice and an
  OpenCode switch that raced the previous window's exit.
- Esc could arrive before the launcher issued a share ID. The browser
  then had no way to cancel an in-flight request if its reply never
  arrived. The launcher now remembers withdrawn ticket numbers for
  that tab. [Transit](../paper/portal/transit_tests.blood) checks all
  819 arrivals in both linked and clipboard windows. A [Chromium replay](../tests/blood/transit.py)
  delays submissions and drops responses across the real HTTP connection.
- A synthetic barrel release in the same Wayland frame as proximity
  loss offered a recording to chat. The pen now waits for queued events
  to drain. [All 200 Barrel transitions](../paper/ink/input_tests.blood)
  and a [tablet-v2 replay](../tests/blood/tablet.py) cover the fix.
- A parallel mouse stream ended a pen stroke early. Input now stays
  with the device that started the gesture until it finishes or cancels.
- A burst containing Ctrl+O, a title and Return could reach the canvas
  before the title field had focus. GTK now processes changes of focus
  before dispatching more keys. Keyboard navigation also keeps the
  highlighted row visible when only one row fits.
- The first renderer treated a one-pixel diagonal like a wide brush.
  The worst overlap in the original image corpus rose from 67.18% to
  94.21% with a hairline path and to 98.12% with finer alpha coverage.
  Adding 150 densely and sparsely sampled curves exposed overpainting
  on short segments. The worst curve rose from 69.51% to 96.95% after
  compositing fractional coverage, then 98.98% after matching edge
  placement. [Raster tests](../paper/ink/raster_tests.blood) exercise
  59,920 sample updates in both directions along both axes and 800 full
  color renders. The expanded comparison checks 2,517 visible pairs and
  18 recovered lines. Among 1,950 sampled curves, 15 revealed blank
  exports in the reference. The rest matched at 98.44% or better.
- Adding an intermediate point to a straight stroke changed a pixel at
  width 4,403. [Brush tests](../paper/ink/brush_tests.blood) compare
  78,732 masks against an independent integer specification. The renderer
  now joins straight sections of a wide stroke before scaling it, while
  retaining turns, reversals and fractional hairline samples. The original
  points stay in the journal and in the geometry shared with a chat.
- A disabled practice Undo or Reset stopped playback. The implementation
  now ignores those actions with no change to the animation clock.
- When a browser save failed during recording, the microphone stayed
  active. The editor now stops that job, discards partial input and
  refuses new edits and shares. It displays both the saved stroke and
  the pending one. A second test checks that startup failures leave a
  visible explanation even when the script cannot load.
- A device could finish speaking while the player still thought it was
  active. The first finish in the [Answer replay](../portable/tests/device_playback.test.mjs)
  reproduced this on both mobile bridges. Android now reports a matching
  utterance ID and iOS settles the pending WebKit reply when that utterance
  ends. Each simulated device exercises 3,361 transitions through real Wasm.
- Tapping a second time could restart a private draft on a fallback voice.
  A [Blood property](../paper/browser/playback_tests.blood) shrank this to
  two taps with an immediate reader. The same toggle now stops preparation,
  a bundled voice or a device voice. The Apple and Android replays also
  check the second tap and callbacks that arrive after it.

## Additional end-to-end runs

For the native OpenCode replay use an extracted native `PACKAGE` and a
fresh output directory per run. Use Node 26.4, Xvfb, xauth, xclip and the
Python drivers above. The SDK talks to a scripted provider on loopback.
The three modes cover the normal flow, a race and a distant private crop.

```sh
npm install --prefix ../tools --ignore-scripts --no-audit --no-fund --save-exact @opencode/sdk@2.5.1 mcporter@0.18.0
python3 -B proofs/opencode/replay.py PACKAGE ../tools ../standard
python3 -B proofs/opencode/replay.py PACKAGE ../tools ../race --race
python3 -B proofs/opencode/replay.py PACKAGE ../tools ../distant --distant
```

Set `INK_MCPORTER` to the absolute path of the installed mcporter binary
to add the independent stdio client to `proofs/verify.sh`. The default
suite sends tablet-v2, pointer, touch and keyboard events through GTK
over a private Wayland socket. To also check rendered output and clipboard
integration, install Weston with its X11 backend and kiosk shell, plus wl-clipboard.
Run `python3 -B tests/blood/wayland.py PACKAGE/inkmosphere` on Linux.
The compositor and clipboard are private to the test.

With a Codex CLI that supports the app-server `mcpServer/tool/call`
method, run `python3 -B tests/blood/codex_client.py PACKAGE/inkmosphere`.
This [handoff test](../tests/blood/codex_client.py) drives the native
window from Xvfb. A disposable Codex profile and ephemeral thread call
the selection tools directly. It checks refusal before a read and for
a different stroke, the PNG and revision, a preview that leaves the
journal unchanged, explicit Keep and Undo. It starts no model turn.
The separate [standalone test](../tests/blood/standalone.py) exercises
the app's `codex exec` arguments using a test double, including a clean
exit with no proposal and a deliberate retry.

The [Claude Code replay](../tests/blood/claude_client.py) uses the
installed skill, a local Messages endpoint and a fresh home for each
run. The client has no built-in tools enabled. The fixture calls only
`open_paper` and `propose_ink`. It checks that Escape returns no
picture, then opens a second paper, crops one of two strokes and checks
the PNG, visible preview, unchanged journal before Keep and exact Undo.
The local replies are scripted. No provider login is needed.

```sh
npm install --prefix ../tools --ignore-scripts --omit=optional --no-audit --no-fund --save-exact @anthropic-ai/claude-code@2.1.80
PATH="$PWD/../tools/node_modules/.bin:$PATH" python3 -B tests/blood/claude_client.py PACKAGE/inkmosphere
```

For [Android](../android/README.md) run `bash android/verify-linux.sh --apk`
with NDK r28c. For a fresh, disposable emulator and either APK, run
`python3 -B tests/blood/device.py emulator-NNNN native APK OUTPUT` or use
`web` for the [portable APK](../portable/android/README.md). The test
refuses an existing installation. Set `--timeout` and `--start-delay`
in seconds for slow devices. On Android 11 the test uses the virtual
touchscreen because the older shell swipe command can send an untyped
pointer. The driver checks a blank page, a visible stroke and a
centered copy after force-stop. It checks which app has focus before
drawing and before accepting either image of the stroke. A blank
WebView can appear before the editor has loaded. If the Activity
closes during that wait, the test stops before the swipe. The debug
native build also allows a direct journal comparison.

The [Android WebView host checks](../portable/android/ProjectActivityTest.java)
run against the compiled Activity and packaged resources in Robolectric.
The build replays [90 Blood transitions](../paper/models/webview.blood)
including late permission results, background actions, local and linked
chooser behavior and renderer loss. A separate test delivers microphone
and speech callbacks after the old WebView is detached. Other tests cover
speech failure, completion and a late callback with a reused job number.
These host tests use the SDK interfaces and do not run Chromium's Android
renderer. The [Apple bridge test](../portable/tests/apple_bridge.py)
checks the bundled editor with simulated WebKit messages in Chromium,
including the notice after a first permission prompt and after a refusal.

The [packaged comparisons](packaged/README.md) include Chromium,
Firefox and WebKit practice exports, both iOS editor versions in
WebKit and two Android 17 test profiles. They exercise the actual
Android chooser with a local PNG receiver, add strokes on both sides
of an in-place upgrade and dispatch gestures through the installed
native Activity. Run the [older CPU checks](../portable/VERIFY.md#test-the-linux-processor-requirements)
when changing compiler profiles or packaging.

See [portable verification](../portable/VERIFY.md) for the terminal,
spoken dialogue, upgrade and phone checks, [project exercises](opencode/CONVERSATIONS.md)
for scripted coding tasks and [platform coverage](../PLATFORMS.md) for
the remaining hardware, Apple toolchain and live-provider boundaries.
