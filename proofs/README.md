# Verify a share from ink to recovery

Run from the repository root on Linux x64. The normal command builds the
production sheet, runs the suites, and packages the app.
It opens the ZIP in a new sandboxed Chromium profile. It uses
synthetic data and a private loopback port. Close any running Inkmosphere
launcher so the test can bind port 49837.

## Setup

Use the [native build dependencies](../NATIVE.md) and the [portable build
tools](../portable/VERIFY.md). Tested with Rust 1.100.1, Gleam 1.19.2, Erlang
OTP 27.3.4.1, Go 1.27.5, Node 26.4, npm, Python 3.12, Bash, unzip and
Chromium. The separate Go test module needs Go 1.26.12 or later.

Install [Lean 4.36.0 with Lake](https://lean-lang.org/install/), Elixir
1.18.4, and the matching Erlang source headers.
Use an unmodified [Lynx v0.2.0 checkout](https://github.com/josevalim/lynx/tree/4c49ca1100244200c053c6dc5d18309834302a7e).
No GitHub account is needed to obtain the proof tool.

```sh
export LYNX_HOME="$(mktemp -d)"
git -C "$LYNX_HOME" init -q
git -C "$LYNX_HOME" fetch --depth 1 https://github.com/josevalim/lynx.git 4c49ca1100244200c053c6dc5d18309834302a7e
git -C "$LYNX_HOME" checkout --detach FETCH_HEAD
rustup target add wasm32-unknown-unknown
bash proofs/verify.sh
```

The first run fetches locked build and test dependencies and the offline
speech model. `quint/package-lock.json` pins the Quint evaluator.
`proofs/hegel/package-lock.json` pins the JavaScript Hegel
binding and Bombadil, including its Linux runner. The Go test-only module
is selected with a build tag. None of these tools ship in the app.

Use `bash proofs/verify.sh --logic` for the same checks without the Linux
launcher or browser stage. It still builds WebAssembly. To change the
JavaScript generator seed, set `INK_SEED=20261212`. To keep representative
browser frames, set `INK_FRAMES` to a new directory. Set `INK_SECONDS=60`
on slower hosts. A run that never settles or omits required actions fails.
The raw trace can contain the launch address and is discarded.

The standard run requests 500 examples per Hegel property. Seven properties
are in Rust, five are in Go, and seventeen use the JavaScript driver. The
driver also exercises the compiled Gleam actor and the Python worker.
These are generated examples, so different properties can cover the same
input. Bombadil reports its own browser states and action counts.

## What the checks establish

Both verification modes run Hegel against the front-end models. Run
[`bash quint/check.sh`](../quint/README.md) separately for scenarios,
simulations, and exhaustive TLC checks within each model's bounds.

| Boundary | Check | Limit |
|---|---|---|
| Visible prompt | Quint checks that a fresh turn retires the previous reference and that an inactive, expired, unmarked, foreign or tool-less turn receives none. Hegel compares direct plugin requests with the model. | The model assumes fresh markers. A separate offline terminal run checks the OpenCode implementation and the attached image. |
| Project installation | Lynx checks four laws in the link reference. Repeated setup and removal are idempotent. Only an installed, verified prior version can be upgraded. Hegel compares the reference with install, edit, restore, upgrade and unlink sequences in temporary projects. | The model covers ownership of one file. Go tests exercise invalid metadata, changed launchers and interruptions at handoff. Filesystem concurrency, platform permissions and OS trust checks remain outside the proof. |
| Compiled Gleam | Lynx proves seven laws about revision advance, overflow, stale events, exact retries and ID conflicts in `paper.beam`. Known and unknown IDs are checked with arbitrary history. | Reaching `apply_fresh` raises a proof cutoff. The rejection and retry laws must prove they never reach it. Valid projection and file I/O are tested. |
| View and approval | Quint checks that receiving or discarding a proposal preserves ink, stale offers cannot be kept, and one approved motion can be undone. | The review model checks one selected line at a time. Hegel also checks ambiguous lassos through Wasm. |
| Crop | Quint checks the exact in-box interval, bounded local coordinates, half-up rounding, and reversal of the clipped endpoints when the pen changes direction. | Hegel compares both directions to exact rational results and varies excluded ink while comparing PNG bytes. Multi-segment assembly and rasterization are tested empirically. |
| Animated connectors | For a unit direction on one leg, Quint checks forward travel, arrow width, wing span, and that both wings stay behind the moving tip. Hegel compares canvas commands with the model at eight times on each bent route. | The generator uses signed, integer-length legs. Floating-point rendering has a tolerance of 0.0000001 paper units. Recognizing a sketched arrow is tested separately. |
| Input | Hegel varies three-contact timing, lift order, touch exploration, keyboard repeats, lost modifiers and focus changes. It distinguishes Share, Copy and Keep. | These events exercise the actual input handlers in a simulated environment. |
| Review gesture | [Mark.qnt](../quint/Mark.qnt) checks that approval needs a bend, a distinct finish, the same rendered proposal, uninterrupted input, and agreement at release. Hegel compares the DOM recognizer with this model for 500 generated traces. | The model uses integer CSS pixels and abstract proposal identity. Packaged Chromium checks screen input and persistence. Physical touch and stylus handling need device tests. |
| Voice and target | Quint checks that ordinary recording never arms a send. Only a deliberate release can queue a completed voice capture, at most once. Cancelled captures cannot attach later. Retries preserve chat and expiry. | Hegel runs the production JS and Wasm with simulated events, speech completions, transport and clocks. |
| Direct delivery | Lynx proves that a revoked offer discloses nothing, a second claim cannot send again and final receipts stay final. Hegel checks generated Go traces against the 50 transitions of that executable Erlang reference. | This models one share and writable pipes. It proves laws of the reference. Actual client delivery, permissions and operating system failures require separate evidence. |
| Proposed ink | Quint checks that placing a stroke stays within the picture and round-trips its local points. Approval preserves prior ink and cannot commit the same offer twice. | Hegel compares actual WebAssembly preview, Keep, replay, retries and Undo to the model for signed world coordinates. Scope ownership is tested separately. |
| Histories | Hegel drives Rust, Go and real Gleam decisions. Generated torn writes are retried through the supervised actor and the mobile and desktop journals. | The native and mobile tests start cuts after the format header to protect unrelated files. The portable Go checks include partial headers. |
| Project code | Hegel drives the real Python worker against its independent retry model using nanosecond timing and several jobs. | The [worker checks](../examples/worker/README.md) also cover finite-state exploration, Hypothesis and Z3. This is an in-memory, single-owner example. |
| Packaged front end | Bombadil generates drags, viewport changes, zoom, playback, focus interruption and lost modifiers. It checks for controls, unintended submission, off-origin resources, exceptions and HTTP errors. It reconciles a settled request trace with checksummed journal records. The linked run also checks the launcher's pipe for any unexpected offer. | The exploration has no Share or Keep action. The [packaged replays](../portable/VERIFY.md) cover deliberate sharing, actual offline recognition of synthetic voice and review. |

For short replies, Lynx checks the availability and disclosure rules.
Hegel exercises the 40 combinations of the executable reference against
Go's actual poll and listen routes. Quint models interruption, outstanding
playback requests and late starts or stops. Hegel tests the browser player
with delayed promises and fake device voices against the same model.
The Linux package replay captures the bundled voice's actual playback buffer.

For the front-end comparisons, [the adapter](hegel/quint.mjs) evaluates
the Quint functions directly. Hegel compares their results with the Rust
Wasm, the web input path, and the OpenCode adapter. These differential
tests cover only the generated inputs.

## Check the checks

After setup, install Java 21 for TLC. To run the checks independently
of `proofs/verify.sh`, start at the repository root.

```sh
npm ci --prefix quint
npm ci --prefix proofs/hegel --ignore-scripts --no-audit --no-fund
bash proofs/check-revision.sh
bash quint/check.sh
bash portable/build.sh assets
bash proofs/controls.sh
```

Both verification modes run `proofs/controls.sh`. Lynx must catch a wrong
retry revision. Hegel must detect disclosure on an unknown receipt, a reused
ID with a new base, a foreign plugin treated as owned, and a reply released
before confirmation. It also checks disposable copies of the renderer and
recognizer with reversed arrow wings and a shortened approval gesture.

`quint/check.sh` checks each altered model against its named invariant.
These changes include accepting late transcripts, arming ordinary dictation
for chat, letting an older failure cancel a newer retry, and starting
cancelled playback.

A separate intentionally false Bombadil property
must detect a loaded sheet before browser exploration starts. A failed
browser launch cannot satisfy that control.

Live agent conversations, physical microphones and pens, TalkBack, VoiceOver
and native OS launches need separate acceptance on the relevant devices.
The suites never sign in or send a real prompt.
