# Verify Inkmosphere

Run commands from the checkout root. Start with the [Blood models](../paper/models/README.md)
for the domains and the [verification guide](README.md) for the product checks. Read the
Blood skill for the installed release when changing Blood code.

## Check for drift

The last reviewed implementation is `3783c86`. Inspect committed, staged,
unstaged and untracked changes. A shallow clone may lack the checkpoint.
Use the actual merge base when working on a branch with different ancestry.

```sh
git status --short
git diff 3783c86 -- paper/ scripts/ tests/ portable/ android/ site/ proofs/ quint/ .github/
```

Move the checkpoint only after reviewing the changes against the contracts,
checking both the models and their implementations and recording any
unverified platforms. The historical behavior comparison has a separate
fixed reference in `proofs/compare.sh`. Leave that reference stable.

## Model the change before implementing it

1. Write the smallest interaction that distinguishes correct behavior from
   the failure. Include what a user can see and what must stay private.
   Preserve the failing input and the version on which you observed it.
2. Add the rule to the appropriate model in `paper/models/`. Keep it pure.
   Describe actions, observable state and effects independently of the app.
   Bound IDs, histories, simultaneous inputs and callbacks explicitly.
   Retain actions that should leave state unchanged, including invalid
   requests, duplicates, retries, cancellations and old callbacks.
3. In `verify.Model`, enumerate every enabled action. Check transitions with
   named laws via `law` in `checks.blood`. Carry the necessary part of the
   preceding state or an independent witness into `check`. Add a bad step
   and require `caught` to report that law. For fair progress, identify the
   continuously enabled action and require `stalled` to find a lasso in a
   deliberately stalled variant. See `voice.blood` and `journal.blood`.
4. Explore with deadlock checking and an exact state count. Investigate
   changes in counts, enabled choices and reachability. Update the bound,
   the tests, any shared Quint spec and the coverage record together when
   behavior changes intentionally.
5. Make the concrete implementation fail the same case. Iterate against
   the saved trace, then every reachable model edge where practical, then
   longer generated runs and the relevant packaged process. Keep the
   regression test and check that a faulty implementation still fails it.

## Choose the model and the boundary test

Paths in the middle column are relative to `paper/`. A file ending in
`_tests.blood` next to its subject usually contains the refinement check.
The first twelve names also identify the corresponding files under
`quint/`. The last twelve models are specific to Blood.

| Model | Production boundary | Additional check |
| --- | --- | --- |
| History | `ink/page`, `ink/document`, `ink/event` | `quint/replay.sh`, `tests/blood/engine.mjs` |
| Tablet | `ink/input`, `mobile/touch`, `app/controls` | `tests/blood/tablet.py`, JNI and device runs |
| Journal | `store/journal`, `browser/saves`, `mobile/sheet` | `tests/blood/journal.py`, `tests/blood/android.py` |
| Review | `ink/review`, `ink/selection`, `browser/preview` | `proofs/hegel/review.test.mjs`, `tests/blood/session.py` |
| Ink | `ink/region`, `ink/surface` | `ink/crop_tests`, `proofs/hegel/ink.test.mjs` |
| Mark | `browser/mark`, `browser/contacts` | `proofs/hegel/mark.test.mjs` |
| Voice | `ink/voice`, `protocol/audio`, `app/recorder`, `browser/recording` | `tests/blood/voice.py`, `portable/tests/interruptions.py` |
| Answer | `browser/playback`, `host/speaker` and device callbacks | `proofs/hegel/answers.test.mjs`, `portable/tests/device_playback.test.mjs` |
| Binding | `client/binding`, `client/delivery` | `client/retry_tests`, `proofs/opencode/replay.py` |
| Crop | `ink/region`, `ink/camera` | `proofs/hegel/crop.test.mjs`, `tests/blood/mcp.py` |
| Motion | `browser/motion`, `ink/arrow`, `app/canvas` | `proofs/hegel/motion.test.mjs` |
| Delivery | `ink/delivery`, `app/connection`, `portal/window` | `tests/blood/session.py`, `tests/blood/portable.py`, `tests/blood/codex_client.py`, `tests/blood/claude_client.py` |
| Pairing | `host/pairing`, `host/phone` | `tests/blood/phone.py` |
| Swipe | `mobile/touch` | `mobile/swipe_tests`, `android/verify-linux.sh` |
| Line | `portal/window`, `portal/tools` | `portal/line_tests`, `tests/blood/mcp.py` |
| Practice | `practice/controls` | `site/test_practice.py` |
| Barrel | `ink/input`, `app/gtk`, `app/main`, `app/recorder` | `tests/blood/tablet.py` |
| Pointer | `ink/input`, `app/controls` | `tests/blood/tablet.py`, `tests/blood/wayland.py` |
| Picker | `store/picker`, `app/controls`, `app/gtk` | `tests/blood/titles.py`, `tests/blood/session.py` |
| WebView | `browser/recording`, Android activity callbacks | `tests/blood/oracle` and `portable/android/ProjectActivityTest.java` |
| Transit | `browser/share`, `portal/window` | `tests/blood/transit.py` |
| Coverage | `ink/raster` | `ink/raster_tests`, `tests/blood/engine.mjs`, `tests/blood/pixels.py` |
| Clipboard | `app/sharing`, `app/gtk`, `clip/encode` | `tests/blood/clipboard.py`, `tests/blood/clipboard_png.py`, `tests/blood/session.py` |
| Availability | `browser/board`, `browser/saves`, `browser/editor` | `browser/availability_tests`, `tests/blood/availability.py` |

`models/brush.blood` checks exact sample masks and stroke subdivision
against `ink/brush_tests.blood`. `models/palette.blood` checks the
first occurrence of each color and the exact fallback boundary against
`clip/encode_tests.blood`. `models/protocols.blood` separately
checks revision overflow, link ownership,
dispatch and answer visibility. Follow each policy through
`setup/ownership_tests.blood`, `portal/policy_tests.blood` or the matching
editor test. Do not count those finite tables as state graphs.

## Run the gates

Use Blood 0.0.20, Clang 19 and wasm-ld 19. Keep the pinned packages
in `package.lock`. Run the model tests first and inspect the executed
count on every filtered run.

```sh
export BLOOD_NO_VERDICT_CACHE=1
blood pkg fetch
blood test --engine native paper/models --timeout 300
blood test --engine native paper/ink --timeout 300 -k 'Page refines'
blood check
blood lint
blood test --engine native --timeout 300
```

Run one `blood test` at a time per checkout. A second native run can
supersede the first and refuse unfinished tests. A refused run is
incomplete. Use separate workspaces for concurrent campaigns.

For an implementation check, start from the shortest path to a reachable
state or construct a corresponding real state. Apply each action to both
sides and compare the reply, persisted state, and any disclosed data. See
`ink/history_tests.blood` for a reconstruction and `portal/line_tests.blood`
for path replay. Count comparisons. Add seeded `verify.property` cases
for geometry, long sequences, byte cuts and timing outside the small
domain. Preserve both accepted and refused examples.

| Command | Required result |
| --- | --- |
| `bash proofs/verify.sh --blood` | Native Blood tests, oracle, Wasm, and named implementation mutations |
| `bash proofs/verify.sh --logic` | Also Node, Hegel, generated examples, installer and offline package checks |
| `bash proofs/verify.sh` | Also Linux packages, X11, a private Wayland tablet, journals, offline speech, browser and link tests |
| `bash proofs/verify.sh --recorder-clock` | Same full checks with the microphone fixture timed on the recorder clock for busy CI machines |
| `python3 -IB proofs/properties.py` | All native tests with a new seed for each property and twelve times the usual trials in a temporary workspace |
| `bash proofs/compare.sh --all` | Build the pinned original in scratch space and compare both products on the same scenarios |

Use the tool and data prerequisites in `proofs/README.md`. Run the full
gates sequentially. Portable packages use the same loopback port. Give
each run its own home and output directory. Use the local test provider,
synthetic voice and disposable devices. No real chat account is needed.

## Independent checks

Install Node 24 or newer and Java 21. Use the pinned evaluator and TLC
with the commands below. On small hosts limit JVM resources with
`_JAVA_OPTIONS='-Xmx1536m -XX:ActiveProcessorCount=2'`.

```sh
npm ci --prefix quint --ignore-scripts --no-audit --no-fund
npm ci --prefix proofs/hegel --ignore-scripts --no-audit --no-fund
bash quint/check.sh
bash quint/replay.sh
```

The CI matrix uses `history`, `journal`, `delivery` and `frontend` as
individual arguments to `quint/check.sh`. A focused history replay needs
`bash portable/build.sh wasm` first. Compare the distinct states in
`quint/README.md` and `paper/models/README.md`. History has overlapping
Quint branches. Read the branch accounting in `models/history.blood`
before comparing generated transition counts.

## Diagnose failures and retain the evidence

- Run a single Blood test with `-k`, `--trace` and `--show-output`.
  Save the test name, seed, first failing transition and minimized case.
  Use `--replay TOKEN` when the runner gives a replay token. Keep a
  deterministic regression alongside the generative check.
- For safety, follow the initial state to the first failed predicate. For
  progress, check the prefix, cycle and fairness assumption. For Quint
  use the counterexample commands in `quint/README.md` with the relevant
  invariant or temporal property. A timeout, tool failure or missing
  witness leaves the property unresolved.
- Compare the minimized trace with the public protocol and original
  behavior. A model error calls for a corrected contract, a new witness
  and a documented reason. For product failures, fix the implementation
  and replay the smallest example first. Preserve exact comparisons for
  revisions, geometry, journal contents, privacy and consent.
- Put implementation mutations in `proofs/controls.sh` or
  `proofs/hegel/controls.sh`. Mutate only a disposable copy. Require the
  intended check to execute and fail for the intended reason. Confirm
  that the unmodified tree passes the same check.
- Report the tested revision, domains, measurements, actual platforms,
  emulators and untested cases. A graph count establishes coverage of its
  finite abstraction. A device simulation cannot establish behavior on
  every physical device. Keep comparisons to released binaries separate
  from tests of an old source checkout. Keep the offline report at
  `target/blood/comparison.html` after a full comparison. Measure timing on
  optimized builds with `tests/blood/timing.py` on a quiet host.
