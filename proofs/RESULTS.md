# Verification of the Blood rewrite

The baseline is `119eba218dac87beb34b1d964ae641c10eba6589` (0.5.1).
The first commit on the rewrite branch, `74e313e`, ported the models to
Blood. The first drawing implementation followed in `e138320`. The checks
below used Blood 0.0.20 on Linux x64. The final renderer landed in
`29c5454`. `809a51d` expanded the image comparison. The
last editor change, `46d4115`, handles startup and write failures.
Build `dc4369d` selects a generic CPU for the 64-bit Linux and Windows
binaries. The desktop's indexed clipboard format (`3783c86`) follows
its Blood reference (`96614b8`). We repeated the package and memory
checks on that build.

The [verification guide](README.md) lists the tools and acceptance criteria.

| Check | Result |
| --- | --- |
| `BLOOD_NO_VERDICT_CACHE=1 blood test --engine native --timeout 300` | Passed 153 of 153 tests at `3783c86` in a plain shell, with no skips or refusals |
| `bash proofs/verify.sh --recorder-clock` at `0856f2c` | All 153 Blood and 52 Node tests passed in a clean checkout. All 19 Blood and two Hegel tests of deliberately faulty implementations detected the intended faults |
| `BLOOD_CPU=generic BLOOD_NO_VERDICT_CACHE=1 blood test --release --asan --engine native --timeout 900` | All 153 tests at `3783c86` passed with AddressSanitizer |
| `python3 -IB proofs/properties.py` | Passed all 153 tests at `3783c86` with a fresh seed for each of the 35 properties and 1,236,000 scheduled trials in total |
| `bash quint/check.sh && bash quint/replay.sh` | All twelve shared graphs checked. Detected 27 model mutations and six additional faults |
| `bash proofs/compare.sh --all` at `0856f2c` | Independent builds of both applications exercised on matching fixtures. Open the generated `target/blood/comparison.html` to see the lowest scores and paired screenshots |

At `0856f2c` Bombadil observed 170 ready states in a linked browser and 213 in
standalone mode. Each run first detected an intentionally false property,
then finished with zero violations. The counts vary with scheduling.

We also ran the GTK application under AddressSanitizer on private X11
displays. The desktop, clipboard, session and long-paper tests passed
at `3783c86`. All eight clipboard images also passed the Chromium
paste test with this build. The 16 PNG files from the clipboard and
MCP matched their counterparts from the optimized build byte for byte.
These GUI runs used `G_DEBUG=fatal-criticals` and
`ASAN_OPTIONS=detect_leaks=0:abort_on_error=1`. They did not check for
memory leaks.

A build with Blood's local compiler cache from earlier edits produced
different WebAssembly bytes. A clean checkout and a second build with
`blood --db` pointing at a new store produced identical modules. The
midpoint regression and the browser voice tests passed with both the
cached and fresh builds. Release preparation uses an archive of the
committed tree with a fresh local store.

Build order also affected the Linux x64 portable launcher at `0856f2c`.
Building the portable packages first reproduced the release executable
from the source ZIP. Building after running the tests and other builds
gave the same alternate executable in two directories. The alternate
store emitted 61 LLVM files. Using a new store with `blood --db`
reproduced all 60 files from the release build, even in the checkout
with the earlier tests. Both binaries passed end-to-end checks.

Two new Android builds from separate checkouts of `3783c86` produced
identical ARM64 libraries and identical x86-64 libraries. Both differed
from the earlier test APK used for the Android version changes. The
manifest, Java bytecode, resources and notices matched. We repeated all
12 host tests including the comparison with the 47-path desktop export.

The Linux desktop built with GNU ld 2.44 ran the journal check but
differed from the timed package. In the same checkout, making
`ld.lld-19` available to Blood reproduced the timed executable byte
for byte. A second build from a plain shell matched as well. Both
used Clang 19.1.7.

## Agreement with the original

`bash proofs/compare.sh --all` rebuilds the original from the pinned
commit. The comparison uses the same synthetic data in disposable
profiles. Each application loaded and edited the other's files.

| Test | Observed result |
| --- | --- |
| Public drawing engine | 10,263 comparisons, including 1,360 rejected requests and 2,535 image pairs |
| Visible ink | 2,517 pairs, 99.7061% mean overlap, 98.1196% minimum. Eighteen more reference images were blank and the Blood exports contain continuous lines |
| Gesture and keyboard input | 67,184 matching DOM events across 2,500 generated sequences |
| Speech and captions | 10,004 matching English inputs and four unavailable cases. All 48 captions matched byte for byte |
| Offline practice page | 12 identical snapshots, including timed playback and an exported drawing |
| Long journal | 2,049 strokes, 81,920 points, 99.6238% overlap. Preserved file prefix and successful Undo and Redo across processes |
| Desktop and portable workflows | Drawing, erasing, crop, clipboard, speech, linking, Keep, dismissal, interrupted submissions and restart passed on both builds |
| [Claude Code 2.1.80](../tests/blood/claude_client.py) | On both optimized packages the installed skill opened Planning. Escape returned only text. The next exercise sent one cropped 198 × 200 PNG and showed the proposed stroke. Only Keep changed the journal. Undo reversed it |

The picture score compares colored ink and excludes blank margins.
We tested geometry, event equality and the contents of shared selections
separately. The Android test checked all 47 paths and their checksums
after recovery from an incomplete final record. The Android JNI and
Linux MCP exports were byte-identical with 99.8418% overlap against the
original picture.

We reopened the same desktop journal with both applications, in both
orders. Each kept the complete records and removed the short, unfinished
record left by an interrupted write. One of the [damaged paper
cases](../tests/blood/journal.py) adds a full MiB of bytes without a
newline. On a disposable copy, 0.5.1 discarded those bytes and opened
the remaining 799 bytes. The Blood reader detects the record size limit
and refuses to open the file. All 1,049,375 bytes remained intact.

With four journal tests sharing a single CPU under QEMU we saw black
windows and blank backgrounds before the drawing appeared. Waiting a
fixed time could pass the ink check on a black frame or fail it on an
empty one. The recovery test now waits for the first stroke and the
paper above it in the same frame. It then tests the fourth stroke
independently. All eight captures matched the fully painted reference
frames in the four concurrent runs.

In a comparison with 0.5.1 at `994c6a4`, the X11 driver tried to
read a window title just after the first paper closed. The comparison
stopped before it could test cancellation on the second paper. A
regression test now closes one of two real windows after listing both.
The driver skips the vanished window, finds the surviving one and
reports no match once both close.

Two more timing assumptions failed under load at `97262c7`. In
0.5.1 the X11 clipboard still offered a PNG when the session test
asked for text. A separate selection owner reproduced the failure by
refusing exactly one request. The test now waits up to four seconds
for the requested format. The owner that never offers text still
fails the check. Both desktop builds passed four rounds of copying
text, replacing it with a PNG and copying fresh text.

In the portable launch test two captures 300 ms apart could show the
same frame. The test now looks for the paper and ink, checks for the
teal playback arrow in two distinct positions, then checks that the
arrow disappears when playback stops. Both replays passed while two
image comparisons shared their CPU. The old timing check also passed
twice on that repeat. Only one portable launcher ran at a time because
each one needs the same loopback port.

## Linux desktop measurements

We compared optimized Linux x64 packages from `119eba2` and `3783c86`
on the same long journal. The Blood build used the generic CPU profile.
Each value is the median of 12 runs per application. The
[driver](../tests/blood/timing.py) alternated launch order. Each run
started a fresh Xvfb display, copy of the journal and app.
The [observations](measurements/3783c86.jsonl) include all 24 launches,
including the slowest ones. The last two records contain the medians.

| Measurement | 0.5.1 | Blood at `3783c86` |
| --- | ---: | ---: |
| First frame with visible ink | 714.35 ms | 140.40 ms |
| Pointer motion to visible ink | 115.35 ms | 17.95 ms |
| Copy through first PNG paste | 82.15 ms | 60.00 ms |
| Second paste of the same PNG | 12.30 ms | 4.75 ms |
| Undo to a complete journal line | 3.80 ms | 4.05 ms |
| Redo to a complete journal line | 3.95 ms | 4.05 ms |
| Memory after opening | 148.85 MiB | 42.10 MiB |
| Memory after editing | 144.25 MiB | 55.70 MiB |

Both apps ran on CPUs 0–2. The original used tiny-skia and the Blood
desktop used GTK 3. For drawing, the driver waited until each of 17
mouse moves left visible ink and recorded the median delay. It read the
whole PNG with `xclip` twice and checked for identical bytes. Undo and
Redo each used three samples per run. A complete line can be visible
before it has synced to disk. Polling at roughly 3 ms makes differences
of that size inconclusive. Memory is proportional resident size, including
child processes, at two points in time. These measurements apply to this
machine and fixture. They exclude physical display and stylus latency.

### Undo and Redo on the screen

The [separate study](measurements/0856f2c-frames.jsonl) used the optimized
0.5.1 executable and the Linux desktop from `0856f2c`. The latter matched
the executable in the first study byte for byte. Each run opened the long
paper, added a vertical line and repeated Undo and Redo six times. The
[driver](../tests/blood/edit_frames.py) timed the journal and display
independently from the same key press. It checked that every edit targeted
the new stroke. Both apps ran on CPUs 2–4. We alternated launch order.

| Median across 12 launches per app | 0.5.1 | Blood |
| --- | ---: | ---: |
| Undo to visible change | 133.96 ms | 20.94 ms |
| Redo to visible change | 138.62 ms | 20.94 ms |
| Undo to complete journal line | 2.24 ms | 2.15 ms |
| Redo to complete journal line | 2.41 ms | 3.07 ms |

The visible change arrived sooner in Blood for both actions in every
pair. Journal differences were smaller than the 1 ms polling delay.
This test sampled a strip of the new stroke and an adjacent strip of
paper in Xvfb. It excludes physical display and input latency. The
[summary checker](measurements/check.py) recomputed all 288 observations.
It rejected all 11 changes to the recorded data, including reversed
actions, swapped executables, missing samples and incorrect medians.

### Clipboard performance

We repeated the [clipboard comparison](measurements/3783c86-clipboard.jsonl)
with 48 alternating pairs, each with ten further paste requests per
application. Median time to the first paste was 95.41 ms for
0.5.1 and 55.34 ms for Blood. Blood reached the first paste sooner in
39 pairs. The 95th percentile for an additional paste was
21.03 ms for the original and 9.13 ms for Blood. All 960 repeat
reads returned the original bytes. The journal never changed.

The [reference](../paper/models/palette.blood) specifies an exact
index for each opaque color. [Blood](../paper/clip/encode.blood)
now packs a compact palette on the GTK clipboard. Transparency and
a 257th color select the regular PNG encoder. The 2,049-stroke drawing
went from 180,003 to 107,655 bytes. An [X11 paste test](../tests/blood/clipboard_png.py)
sent eight drawings to Chromium, including a 254-color image, a
268-color image and both one-pixel-thick exports. Pillow and Chromium
matched every RGBA pixel against the Linux MCP picture. The 268-color
PNG also matched the regular encoder byte for byte. On the previous
build the size check for the long drawing failed. Two additional
negative controls caught an implementation that merged pairs of indices
and another that reused the first index for the 257th color.

### Earlier measurements

The [same experiment](measurements/8d249b0.jsonl) with generic CPU
support and the earlier clipboard encoder used the same 12-pair design.

| Measurement | 0.5.1 | Blood at `8d249b0` |
| --- | ---: | ---: |
| First frame with visible ink | 685.55 ms | 149.15 ms |
| Pointer motion to visible ink | 116.15 ms | 17.25 ms |
| Copy through first PNG paste | 100.95 ms | 103.60 ms |
| Second paste of the same PNG | 13.85 ms | 6.30 ms |
| Undo to a complete journal line | 3.80 ms | 3.80 ms |
| Redo to a complete journal line | 3.90 ms | 3.90 ms |
| Memory after opening | 148.30 MiB | 42.10 MiB |
| Memory after editing | 144.25 MiB | 58.60 MiB |

This build's first paste took 2.65 ms longer at the median in
this sample. One repeat took 176.2 ms. We kept those observations and
[requested the same PNG](measurements/8d249b0-pastes.jsonl) 100 more
times per launch in four new pairs. Both versions took over 100 ms
twice in 400 requests. Median repeat times were 9.63 ms on 0.5.1 and
4.42 ms on Blood. Every repeated PNG matched its initial copy exactly.
The original journals remained untouched.

We then [isolated the clipboard](../tests/blood/repeated_paste.py)
in [48 more pairs](measurements/8d249b0-clipboard.jsonl). Median times
to the first paste were 93.79 ms on 0.5.1 and 90.98 ms on Blood. Blood
was faster in 28 pairs. The ordering changed between runs, so there
was little evidence of a consistent difference. All 960 further pastes
returned the correct bytes. Median times for those repeats were
12.25 ms on 0.5.1 and 4.53 ms on Blood.

The [first 12 pairs](measurements/b8188e4.jsonl) exposed a delay.
Copying and pasting the picture took 123.15 ms in Blood and 115.70 ms
in the reference. We then changed how the wide brush draws straight
sections and computes coverage.
The [next 12 pairs](measurements/29c5454.jsonl) are below.
The reference also varied between runs, so compare the applications
within each run.

| Measurement | 0.5.1 | Blood at `29c5454` |
| --- | ---: | ---: |
| First frame with visible ink | 637.20 ms | 147.25 ms |
| Pointer motion to visible ink | 116.45 ms | 17.50 ms |
| Copy through first PNG paste | 102.45 ms | 65.95 ms |
| Second paste of the same PNG | 16.65 ms | 5.60 ms |
| Undo to a complete journal line | 3.80 ms | 3.70 ms |
| Redo to a complete journal line | 3.80 ms | 3.85 ms |
| Memory after opening | 148.90 MiB | 42.00 MiB |
| Memory after editing | 144.25 MiB | 58.60 MiB |

```sh
ICED_TEST_BACKEND=tiny-skia taskset -c 0-2 python3 -B tests/blood/timing.py \
    ORIGINAL/inkmosphere BLOOD/inkmosphere --pairs 12 > runs.jsonl
python3 -IB proofs/measurements/report.py runs.jsonl --html runs.html
```

The [chart tool](measurements/report.py) checks launch order and recomputes
each median. To reproduce the first table, give it
`proofs/measurements/3783c86.jsonl` as input with `--original 119eba2`
and `--blood 3783c86`.

## What the models checked

The [24 Blood models](../paper/models/README.md) explored 70,818 states
in separate graphs. Each test requires exhaustive exploration within its
bounds. The models check 117 named safety conditions and four progress
conditions with explicit fairness assumptions. The 35 calls to
`verify.property` across the workspace use distinct fixed seeds and
schedule 103,000 trials. The [larger run](properties.py) added 1,000,000
to each seed and multiplied each trial count by twelve in a temporary
copy. Both sets of property trials are samples.

- The History implementation agreed with 398,406 operations, including
  declined edits. Tablet input agreed with 432,454. The journal decoder
  was tested at every one of the 9,719 modeled recovery states.
- The [clipboard replay](../tests/blood/clipboard.py) exercised all 30
  transitions on a private display, including selection changes,
  delayed pastes and losing the clipboard to another owner.
  The [palette tests](../paper/clip/encode_tests.blood) also enumerated
  4,096 small drawings, checked the exact 255, 256 and 257 color
  boundaries and sampled 800 drawings with repeated runs of color.
- The line handoff matched 12,348 transitions. Each of the linked and
  clipboard launchers matched all 819 Transit transitions. Each
  simulated mobile voice bridge matched 3,361 Answer transitions.
- The editor matched 175 Availability transitions, including an unfinished
  stroke, a microphone in use and a rejected save. Chromium separately
  checked a failed write, an invalid journal and two missing or broken
  application resources.
- The practice page matched 45,900 transitions. The one-pixel renderer
  matched 59,920 updates in each of four orientations. The wide brush
  matched 78,732 masks computed with exact integer geometry. Each mask
  specifies the 16 samples covered in a single pixel.
- The independent Quint suite checked the twelve shared models, 63,622
  distinct TLC states, 58 invariants, four temporal properties, 59
  scenarios and 110 witnesses.
  Its 300 generated History traces replayed 7,200 operations through
  the Blood WebAssembly editor.

## Examples of failures that guided the port

| Reproduction | Change and result |
| --- | --- |
| Launch both Linux x64 apps on Nehalem and the portable ARM64 build on Cortex-A72 | Build `e166874` stopped with an unsupported CPU instruction. Blood's generic CPU profile restored startup. The [CPU tests](../portable/VERIFY.md#test-the-linux-processor-requirements) exercise the older processors in CI (`dc4369d`) |
| Copy a 2,049-stroke picture (`8d249b0`) | It used a full RGB PNG on the clipboard. The [regression](../tests/blood/clipboard_png.py) detected the larger payload. The new encoder reduces it by 40% with identical pixels. Separate faulty versions alias two colors or wrap the 257th index |
| Start recording while a drawing is being saved, then refuse the write with HTTP 507 (`7a426c4`, `e95c5fd`) | The browser kept recording. The new editor stops the microphone, keeps the visible ink, explains the failure and ignores further marks. The saved journal stays unchanged (`46d4115`) |
| Paste a picture again after editing (`0d67599`) | The first GTK version decoded the PNG, then compressed it again on each paste. Keeping a single immutable PNG reduced the delay and preserved the selection on repeated pastes (`81499dc`) |
| Cancel a share before the request gets an ID (`260c16a`) | Withdrawal now follows the tab's submission number. Reordered requests and dropped replies no longer leave an active share |
| Finish a mobile read (`f035bf6`) and tap twice on a fallback reader (`466be5b`) | Completion only settles the matching job. A second tap stops the private note, including during preparation |
| Scale a 4,800-segment curve to a hairline (`9d803b2`) | Fractional coverage raised the worst overlap across 150 curves from 69.51% to 96.95%. Border placement brought it to 98.98%. The minimum required overlap remained 98%. The expanded set of 1,950 sampled curves found 15 blank references and the remaining pairs reached at least 98.44% |
| Add the midpoint (764, 756) to a straight stroke at width 4,403 (`6669f0c`) | Rounding the intermediate point changed a pixel. The wide brush now joins straight segments before scaling, keeps corners and reversals, and evaluates four samples together. The test and a deliberate reintroduction of the rounding error distinguish the two versions (`29c5454`, `0dedd4c`) |

## Tests of packaged files

The [extra checks](packaged/README.md) use the 0.5.1 resources and
0.6.0 app files. We ran the standalone practice page in Chromium 156,
Firefox 153 and WebKit 26.5 and 17.4. Within each engine the two pages
received the same 14 arrow inputs and produced 12 identical PNG files.
A separate Firefox profile changed the `deBG` metadata. Its exported
pixels and remaining PNG chunks were identical.

We also checked the first painted practice frame in fresh WebKit
contexts. For each engine we opened 12 pairs of release builds and
then another 100 pairs. All 224 Blood pages opened. On WebKit 17.4
one 0.5.1 page in the first 12 pairs reported an unreachable instruction
at startup. The other 223 opened. Within each engine the first frames
of all successful opens matched. With a separate Cargo build of 0.5.1,
12 additional pairs per engine all opened. These repeats followed a
similar failure with that Cargo build in an earlier practice session.

We ran both iOS editor packages in WebKit 17.4 and 26.5 on Linux with
simulated platform callbacks. Four canvas frames per engine matched
pixel for pixel, including a file with 46 events exchanged between
versions. The saved PNG had 99.8397% ink overlap with 0.5.1. Refusing
the next write stopped recording, left the unsaved drawing visible
and blocked further editing and sharing. On reload only the 46 durable
edits returned. Physical iOS behavior remains to be tested.

Two Android 17 emulators ran the native paper on 540 × 960 displays.
One received the same checksummed 47-path diagram as the desktop.
We installed both versions in turn using one local test identity. We
added a stroke in 0.5.1 and another in Blood. Both versions opened
all 49 events. Every edit preserved the preceding bytes. Screenshots
matched byte for byte at 47, 48 and 49 paths, including after the last
switch back to Blood.

On the second emulator one stroke with eight points survived a forced
stop and reopen. In both profiles we canceled the system share once
and then chose a test receiver. Cancellation delivered nothing. The
two received PNG files, 35,356 and 2,923 bytes, matched the Linux MCP
exports exactly. Their ink overlapped the original by 99.8418% and
99.8743%. The Android preview of the large diagram cropped its edges.
The attachment contained the complete 1,600 × 669 diagram. The system
UI timed out several times in software emulation. We chose Wait, dismissed
the full-screen tip and repeated a chooser selection when necessary.

The installed Activity also handled constructed pen and multi-touch
events. A canceled stroke and a rejected palm left no ink. After a 2×
pinch, the eraser removed only the first stroke it touched, on lift.
A diagonal gesture left the journal unchanged. Three-finger Undo and
Redo each restored the expected bitmap. The driver verified all six
checksums and the stroke and edit identifiers.

We repeated the native Android tests on a third fresh emulator, API
37.2, with a build from `3783c86`. A six-point stroke survived process
death with identical centered masks of 1,391 pixels. The receiver's
504 × 328 PNG matched the Linux export byte for byte, with 99.9162%
ink overlap against 0.5.1. The pen, palm, pinch, eraser, Undo and Redo
checks passed again. We chose Wait on two system dialogs, resumed
after UI Automator failed to connect and repeated one receiver tap
when the chooser stayed open and no PNG arrived.

## Where the evidence stops

The [platform matrix](../PLATFORMS.md) distinguishes native runs,
emulation, SDK simulations and cross-builds. A bounded graph checks
the stated domain. Device timing, live providers, permission dialogs
and physical input still require integration checks. The microphone
comparison fed the same WAV to each recorder on its Web Audio clock.
No live conversation or personal drawing was used.

During package checks, Chromium's file microphone produced “rich right”
for “retry” and “just one it's” for “just once” on separate runs. Both
passed on repeats with the same recordings and transcript checks. The
timed replay had a separate problem when we extended it to a second
recording on the same page. The test intercepted its own earlier input
handler. It now restores the browser's method after one use and waits
for the completion of that specific clip. Both 0.5.1 and Blood sent
the second voice note with the selected nine paths and left the journal
unchanged. The direct microphone path remains available.

We inspected the samples the portable editor delivered to its local
recognizer. Under load, one pair of file microphone runs delivered
54,912 samples in 0.5.1 and 59,648 in Blood at 16 kHz. The phrase
ended with “run the tests”. The first transcript ended at “the”, the
second at “test”. With replay synchronized to the recorder clock, all
four runs received the same 69,632 samples and recognized every word.
In each case, the words in the request and in the MCP response matched
what the worker returned.

The [mobile replay](../portable/tests/phone.py) used to wait a fixed
time for speech even when the desktop test used the recorder clock.
A named command failed its transcript check. A separate desktop run
heard “in” for “when”. The replay scripts now forward the clock option
to the simulated phone too. It keeps the live test track, MediaRecorder,
compressed audio decoding and local recognizer. Both modes check the
same words and the same pixels.

All three Windows executables ran under Wine. Each answered 13 stdio
requests, exposed the same five tools and passed portable voice, consent
and reversible installation checks. QEMU ran the x64 and ARM64 builds
with Nehalem and Cortex-A72 processor profiles. The x64 package passed
on the host with the standard four-second wait. We allowed 40 seconds
for a test URL handler under full emulation after ARM64 and x86 runs
exceeded four seconds. That setting changes only the test harness.
We still need to exercise a Windows browser on real hardware.

We tested native Android on disposable x86-64 emulators. On Android 11,
a stroke from the virtual touchscreen wrote one record with 19 points.
The journal bytes matched after a forced stop and reopen. Each capture
contained 1,331 dark pixels. On Android 12L the system UI stalled at
startup. We dismissed the system dialog and woke the emulator before
the captures. A 40-point stroke survived process death with 1,282 dark
pixels before and after restart. On Android 14 a system dialog intercepted
the first gesture. We checked that the journal was empty, returned
focus to the paper and repeated the swipe. One record with 20 points
survived process death. Each capture contained 1,387 dark pixels.
Earlier builds recovered a stroke on Android 13, 15 and 16.

The portable Android package uses WebView. On Android 11, WebView 83
refused WebAssembly. The editor explained how to update it. With
WebView 113 on the same emulator, the browser renderer stopped on a
simple standalone HTML page and on the app. Android returned to the
launcher while Inkmosphere's process stayed alive. WebView 95 on
Android 12L behaved the same way. The control page also failed to
render on Android 13, 14, 15, 16 and 17. On Android 17 we tested
WebView 145 and 149 using a local HTML control without Inkmosphere code.
On Android 11, 12L, 14 and 16 the control and the app stopped at the
same point in the WebView library.

On the third Android 17 emulator (API 37.2), WebView
149.0.7827.5 stopped at the same location in its library for the
0.6.0 portable app, a build of 0.5.1 and the local HTML control.
We changed only the Android project identifier of 0.5.1 to install it
alongside the new app. Both apps painted the paper background. No ink
appeared after the swipe in 0.5.1. Its host process also crashed.
Blood closed the failed editor and left its host process alive.
We stopped the swipe driver when another
Activity took focus. The new driver checks the foreground Activity
before drawing and again before scoring either frame. These results
leave WebView drawing unverified on a working Android device.
