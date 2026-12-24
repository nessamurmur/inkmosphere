# Verification of the Blood rewrite

The baseline is `119eba218dac87beb34b1d964ae641c10eba6589` (0.5.1).
The first commit on the rewrite branch, `74e313e`, ported the models to
Blood. The first drawing implementation followed in `e138320`. The checks
below used Blood 0.0.20 on Linux x64. The final renderer landed in
`29c5454`. `809a51d` expanded the image comparison. The
last editor change, `46d4115`, handles startup and write failures.
The [verification guide](README.md) lists the tools and acceptance criteria.

| Check | Result |
| --- | --- |
| `BLOOD_NO_VERDICT_CACHE=1 blood test --engine native --timeout 300` | Passed 148 of 148 tests in a plain shell, with no skips or refusals |
| `bash proofs/verify.sh --recorder-clock` at `a4d177f` | All 148 Blood and 52 Node tests passed in a clean checkout. All 17 Blood and two Hegel tests of deliberately faulty implementations detected the intended faults |
| `BLOOD_NO_VERDICT_CACHE=1 blood test --release --asan --engine native --timeout 900` | All 148 tests passed with AddressSanitizer |
| `python3 -IB proofs/properties.py` | Passed all 148 tests with a fresh seed for each property and 1,226,400 scheduled trials in total |
| `bash quint/check.sh && bash quint/replay.sh` | All twelve shared graphs checked. Detected 27 model mutations and six additional faults |
| `bash proofs/compare.sh --all` at `a4d177f` | Independent builds of both applications exercised on matching fixtures. Open the generated `target/blood/comparison.html` to see the lowest scores and paired screenshots |

Bombadil observed 348 ready states in a linked browser and 424 in
standalone mode. Each run first detected an intentionally false property,
then finished with zero violations. The counts vary with scheduling.

We also ran the GTK application under AddressSanitizer on private X11
displays. The desktop, clipboard, session and long-paper tests passed.
These GUI runs used `G_DEBUG=fatal-criticals` and
`ASAN_OPTIONS=detect_leaks=0:abort_on_error=1`. They did not check for
memory leaks.

A build with Blood's local compiler cache from earlier edits produced
different WebAssembly bytes. A clean checkout and a second build with
`blood --db` pointing at a new store produced identical modules. The
midpoint regression and the browser voice tests passed with both the
cached and fresh builds. Release preparation uses an archive of the
committed tree with a fresh local store.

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

## Linux desktop measurements

We compared optimized Linux x64 packages from `119eba2` and `29c5454`
on the same long journal. Each value is the median of 12 runs per
application. The [driver](../tests/blood/timing.py) alternated launch
order. Each run started a fresh Xvfb display, copy of the journal and app.
The [observations](measurements/29c5454.jsonl) include all 24 launches,
including the slowest ones. The last two records contain the medians.

| Measurement | 0.5.1 | Blood |
| --- | ---: | ---: |
| First frame with visible ink | 637.20 ms | 147.25 ms |
| Pointer motion to visible ink | 116.45 ms | 17.50 ms |
| Copy through first PNG paste | 102.45 ms | 65.95 ms |
| Second paste of the same PNG | 16.65 ms | 5.60 ms |
| Undo to a complete journal line | 3.80 ms | 3.70 ms |
| Redo to a complete journal line | 3.80 ms | 3.85 ms |
| Memory after opening | 148.90 MiB | 42.00 MiB |
| Memory after editing | 144.25 MiB | 58.60 MiB |

Both apps ran on CPUs 0–2. The original used tiny-skia and the Blood
desktop used GTK 3. For drawing, the driver waited until each of 17
mouse moves left visible ink and recorded the median delay. It read the
whole PNG with `xclip` twice and checked for identical bytes. Undo and
Redo each used three samples per run. A complete line can be visible
before it has synced to disk. Polling at roughly 3 ms makes differences
of that size inconclusive. Memory is proportional resident size, including
child processes, at two points in time. These measurements apply to this
machine and fixture. They exclude physical display and stylus latency.

The [preceding 12 pairs](measurements/b8188e4.jsonl) exposed a delay.
Copying and pasting the picture took 123.15 ms in Blood and 115.70 ms
in the reference. We then changed how the wide brush draws straight
sections and computes coverage. The table above shows the new pairs.
The reference also varied between runs, so compare the applications
within each run.

```sh
ICED_TEST_BACKEND=tiny-skia taskset -c 0-2 python3 -B tests/blood/timing.py \
    ORIGINAL/inkmosphere BLOOD/inkmosphere --pairs 12 > runs.jsonl
python3 -IB proofs/measurements/report.py runs.jsonl --html runs.html
```

The [chart tool](measurements/report.py) checks launch order and recomputes
each median. To reproduce the published table, give it
`proofs/measurements/29c5454.jsonl` as input with `--original 119eba2`
and `--blood 29c5454`.

## What the models checked

The [24 Blood models](../paper/models/README.md) explored 70,818 states
in separate graphs. Each test requires exhaustive exploration within its
bounds. The models check 117 named safety conditions and four progress
conditions with explicit fairness assumptions. The 34 calls to
`verify.property` across the workspace use distinct fixed seeds and
schedule 102,200 trials. The [larger run](properties.py) added 1,000,000
to each seed and multiplied each trial count by twelve in a temporary
copy. Both sets of property trials are samples.

- The History implementation agreed with 398,406 operations, including
  declined edits. Tablet input agreed with 432,454. The journal decoder
  was tested at every one of the 9,719 modeled recovery states.
- The [clipboard replay](../tests/blood/clipboard.py) exercised all 30
  transitions on a private display, including selection changes,
  delayed pastes and losing the clipboard to another owner.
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
| Start recording while a drawing is being saved, then refuse the write with HTTP 507 (`7a426c4`, `e95c5fd`) | The browser kept recording. The new editor stops the microphone, keeps the visible ink, explains the failure and ignores further marks. The saved journal stays unchanged (`46d4115`) |
| Paste a picture again after editing (`0d67599`) | The first GTK version decoded the PNG, then compressed it again on each paste. Keeping a single immutable PNG reduced the delay and preserved the selection on repeated pastes (`81499dc`) |
| Cancel a share before the request gets an ID (`260c16a`) | Withdrawal now follows the tab's submission number. Reordered requests and dropped replies no longer leave an active share |
| Finish a mobile read (`f035bf6`) and tap twice on a fallback reader (`466be5b`) | Completion only settles the matching job. A second tap stops the private note, including during preparation |
| Scale a 4,800-segment curve to a hairline (`9d803b2`) | Fractional coverage raised the worst overlap across 150 curves from 69.51% to 96.95%. Border placement brought it to 98.98%. The minimum required overlap remained 98%. The expanded set of 1,950 sampled curves found 15 blank references and the remaining pairs reached at least 98.44% |
| Add the midpoint (764, 756) to a straight stroke at width 4,403 (`6669f0c`) | Rounding the intermediate point changed a pixel. The wide brush now joins straight segments before scaling, keeps corners and reversals, and evaluates four samples together. The test and a deliberate reintroduction of the rounding error distinguish the two versions (`29c5454`, `0dedd4c`) |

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

The 32-bit Windows package ran under Wine on an emulated x86 machine.
Twice the simulated browser did not start within the test's four-second
wait. We extended that wait to 40 seconds. The same executable passed
the conversation and installation checks. The x64 Wine run passed with
the original wait. Neither is a native Windows browser test.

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
render on Android 13, 14, 15 and 16. On Android 11, 12L, 14 and 16
the control and the app stopped at the same point in the
WebView library. Rendering and drawing still need a device check.
