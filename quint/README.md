# Check all Inkmosphere models

From the repository root, use Node 24, Java 21, and stable Rust (1.89 or later).
The `tablet_model` test also requires Erlang/OTP 27 and Gleam 1.19 because the
root crate's `build.rs` compiles `sheet/`. The first run downloads Quint's
evaluator and Apalache, which includes TLC, into `~/.quint` (or `QUINT_HOME`).
`check.sh` installs the evaluator once with [install-evaluator.sh](install-evaluator.sh)
before any parallel `quint test`, and CI caches `~/.quint` per runner OS,
architecture and `package-lock.json`.

```sh
rustup target add wasm32-unknown-unknown
npm ci --prefix quint
npm ci --prefix proofs/hegel --ignore-scripts --no-audit --no-fund
bash quint/check.sh
export PATH="$PWD/quint/node_modules/.bin:$PATH"
cargo test --locked -p inkmosphere-core --test history_model
ICED_TEST_BACKEND=tiny-skia cargo test --locked -p digital-paper --test tablet_model
cargo test --locked -p inkmosphere-mobile --test journal_model -- --test-threads=1
```

For a focused run, use the same command as the corresponding CI job.

| Command | Models |
| --- | --- |
| `bash quint/check.sh history` | History and Tablet |
| `bash quint/check.sh journal` | Journal |
| `bash quint/check.sh delivery` | Delivery |
| `bash quint/check.sh frontend` | Review, Ink, Mark, Voice, Answer, Binding, Crop, and Motion |

The script typechecks each model and its tests, runs the scenarios, then
samples traces with seed 42. Every named observation must occur. TLC checks
the invariants over the finite state space of each model and checks the
temporal (liveness) properties on `Voice`, `Answer`, `Binding`, and `Journal`.
The script also runs deliberately broken steps or edits temporary copies. Each
change must violate its named invariant or temporal property, rejecting both
safety regressions and progress-breaking mutants. A short count or a surviving
mutation fails the run. The Rust history and tablet replays run in the history
job, and the Rust journal replay runs in the journal job.

## Front-end behavior

[Review](Review.qnt), [Ink](Ink.qnt), and [Mark](Mark.qnt) check proposals,
placement, and approval gestures. [Voice](Voice.qnt), [Answer](Answer.qnt),
and [Binding](Binding.qnt) check recording, playback, and chat ownership
when callbacks arrive late. Each simulation samples 1,000 traces of 20 steps.

TLC also checks three callback liveness properties under explicit weak fairness
assumptions, paired with pending-state witnesses and progress-breaking mutants.
Each property is an implication, so it proves progress only on runs where the
fair action is taken whenever it stays enabled, and says nothing about a
callback that never arrives.

- `Voice.pendingCallbackSettles`: stopping or releasing a recording owes one
  result, chosen then and held in `callback`. Any `Complete` for the current
  ticket marks it delivered, whether or not `listen` changes the phase. Under
  weak fairness of `deliverComplete` on `(state, callback)`, any `Decoding` or
  `ForChat` state eventually returns to `Idle`. Witnesses `decoding`, `armed`,
  and `ignoredLate` confirm those pending states are reachable. Mutants that
  ignore every `Complete` in `Decoding`, or only a failed one, must fail.
- `Answer.playbackSettles` assumes weak fairness of `finishActive` on `state`,
  so any active playback (`state.active > 0`) eventually clears to `0`.
  Witnesses `requested` and `sounded` confirm active states are reachable, and
  a mutant that ignores finish or error events before `audible` must fail.
- `Binding.pendingReplySettles`: `replied` records whether the current
  `attempt` has its own reply. A fresh turn clears it, and late replies for
  older attempts leave it alone. Under weak fairness of `settleCurrent` on
  `replied`, an active turn without its reply eventually receives one or clears
  `active`. Witness `awaitingAfterLateReply` shows an active turn still waiting
  for its own reply after a reply for an older attempt arrived.
  `ignoredFailure` shows a late failure for an older attempt leaving the
  current turn's reference offered, and `lateFailureTest` checks that this
  failure does not make an already answered turn pending again. A mutant that
  drops replies for the current `attempt` must fail.

The geometry models generate independent inputs at initialization. Each
of 1,000 traces then reverses the line or picks a new playback time.

- [Crop](Crop.qnt) models one segment in [Region::clip](../core/src/document.rs).
  TLC checks every ordered pair of points on the grid from −1 to 3 on each
  axis against two boxes. The parameter scale is twice the product of the
  absolute coordinate differences, replacing zero factors with one. Every
  crossing and a point between successive crossings are representable.
  The checks compare interval membership with the original inequalities
  before rounding. [Scenarios](Crop_test.qnt) include corner contact, parallel
  lines, and rounding ties.
- [Motion](Motion.qnt) models [travel](../portable/web/motion.js) on one leg.
  TLC checks two equal legs of length 5, 25, or 50, eight signed directions,
  and nine times. Directions use fifths, so axis-aligned and 3-4-5 legs
  are exact. [Scenarios](Motion_test.qnt) check progress outside the route,
  the incoming direction at a joint, and the width cap.

[Hegel](../proofs/hegel/quint.mjs) evaluates the same pure functions on
larger inputs and compares them with the web handlers, Rust WebAssembly,
and the plugin. It checks both pen directions and eight frames per bent
route. Only the canvas comparison allows a tolerance of 0.0000001 paper
units. Neither the bounded models nor the samples cover arbitrary real
coordinates. Update the models and scenarios when those behaviors change.

## Journal recovery

[Journal](Journal.qnt) checks the mobile and Gleam readers, torn writes,
damage, and the Rust writer lock. TLC explores two writers, two event
values, and up to three frames. The [scenarios](Journal_test.qnt) distinguish
recoverable tails from corrupt frames. The simulation samples 10,000 traces
of 20 steps. File ordering and oversized frames are outside this model.

TLC also checks `Journal.recoveryAlwaysEnds`. Under `opens.weakFair(Set(seen))`,
any non-terminal `seen` value eventually reaches `Opened`, `Busy`, or `Refused`.
Existing witnesses `appended`, `tornHeader`, `tornTail`, and `syncFailed` show
that non-terminal states occur, and a progress-breaking mutant where `open`
returns `Damaged` instead of `Refused` on recovery failure must fail.

[The Rust test](../mobile/tests/journal_model.rs) drives [Journal](../mobile/src/journal.rs)
over 200 simulated traces of 20 operations (`stepRust`, seed 42) and replays
11 of the 12 [scenarios](Journal_test.qnt) with `#[quint_test]`. After each
step it compares the outcome, parsed disk bytes, lock holder, writer flags and
events, and recovered paper against the model. The Erlang and Gleam `Sheet`
reader (`sheet/src/journal.erl` and `sheet/src/paper_sheet.gleam`) stays
model-only in this test; `badEventSheetTest` is not replayed against Rust
because `Sheet` truncates an unfinished tail before JSON decoding fails while
Rust refuses before truncating. It skips locally if Quint is absent and fails
in CI if Quint is missing. Run it with `--test-threads=1`: the tests start
Quint processes, and a process started on another test thread can briefly
inherit an open journal file and keep its lock after the driver closes it.

## Undo and redo history

[History.qnt](History.qnt) models one call to [Paper::apply](../core/src/paper.rs)
per step. A draw's revision identifies its stroke. Erasing a target hides its
motion. Legacy undo can remove a live motion beneath newer ink. Undo and redo
append events. A retry returns the original revision even after an undo.

The request guard accepts motion only on a visible horizontal stroke when
the page is still. `undoRestoresInk` checks the effect of an already validated
Keep for both motion kinds and all visible IDs. Undo must name the live
motion's revision. The page then has its original strokes and no animation,
two revisions after Keep began.

The script runs the [scenarios](History_test.qnt), samples 10,000 traces of
20 requests with `--step sample`, then checks the bounded model with TLC.
Every observation must occur. Three deliberately broken steps must fail their
named checks for retries, stale bases, and clearing redo on a new edit.
To see one counterexample, run this after setting `PATH` above.

```sh
quint run quint/History_test.qnt --step acceptStale --invariants rejectedUnchanged --seed 42 --max-samples 1000
```

### History bounds and evidence

- TLC explores up to five accepted events. At the limit, existing IDs and the
  empty ID remain available. Fresh IDs follow revision order. The generator
  retries earlier events, changes a base or draw shape to cause a conflict,
  and tries stale bases and invalid changes.
- Draws use an empty stroke, a dot, or two horizontal points. The model
  omits large coordinates, size limits, revision overflow, storage, and input devices.
- [The Rust test](../core/tests/history_model.rs) generates 100 traces of
  12 requests with seed 42. It compares each reply, revision, stroke and its
  points, live animation, and next undo and redo against the model, and
  replays the accepted log after each request. It counts every action
  (`mbt::actionTaken`), request kind (total and accepted), and reply kind
  (`Accepted`, `Retry` for a repeat of an already accepted request that leaves
  the revision unchanged, `IdConflict`, `Stale`, `Invalid`), prints the
  histogram (visible with `-- --nocapture`), and fails if any request kind
  or reply kind falls below its coverage floor (10 requests per kind, 1
  accepted per kind, and 10 replies per kind). It skips locally if Quint is
  absent and fails in CI if Quint is missing.

Only the model gets exhaustive checking within its bounds. When you change
history semantics, update the model and rerun both checks.

## Tablet and pointer input

[Tablet.qnt](Tablet.qnt) checks the inputs that produce a stroke, erase, or
pinch. A commit here means the handler emits a stroke. The model stops before
the paper applies it. Run the tablet checks alone after the setup above.

```sh
quint test quint/Tablet_test.qnt
quint run quint/Tablet_test.qnt --seed 42 --max-samples 10000 --max-steps 20 --hide state before
quint verify quint/Tablet.qnt --backend tlc < /dev/null
```

The simulation must reach every named observation. TLC checks all event orders
in the finite model, including repeated downs, late lifts, and interleaved
tablet and contact events. The full script also checks that `commitOnCancel`
violates `cancelCommitsNothing` and `eraserInks` violates `eraserNeverInks`.

- [TabletState](../src/ui/tablet.rs) commits at most once per accepted tip
  down. A second down can change the reported tool. The drag that started
  the path still owns it. An eraser drag never draws.
- Cancelling a drag discards it and keeps the pen position and proximity.
  Focus loss clears both and cancels contacts. Proximity loss clears pending
  pen state and sends unfinished ink. Wayland surface leave lifts a down tip
  first, so it can also finish an erase. Raw proximity loss drops an erase.
- [Contacts](../core/src/contact.rs) discards a finger path when a second
  finger starts navigation. Lifting either finger leaves navigation active
  until both lift. A stylus can take over and ink while fingers remain down.

### Tablet bounds and evidence

Each step delivers one handler event. Surface leave combines the synthetic
lift and proximity loss. One tablet drag tracks a dot, a moved path, or an
erase. The separate contact handler tracks two finger IDs and one pen ID.
It keeps the source of the first three samples, treating moves and lifts as
distinct points. Positions are in bounds. The model omits coordinates, camera
math, buttons, Shift, frame buffering, and physical device timing.

[The scenarios](Tablet_test.qnt) follow [the Rust interaction tests](../core/tests/interaction.rs)
for stylus takeover, interrupted contacts, and both lift orders after a pinch.
[The Rust test](../tests/tablet_model.rs) drives [TabletState](../src/ui/tablet.rs)
and [Contacts](../core/src/contact.rs) over 200 simulated traces of 20 events
with seed 42 and replays all 12 [scenarios](Tablet_test.qnt) with `#[quint_test]`.
After each step it compares proximity, position, tool, drag state, down contacts,
path ownership, navigation, emitted effects, and commit counts against the model.
It skips locally if Quint is absent and fails in CI if Quint is missing. When
either handler changes, update the model and scenarios and rerun `bash quint/check.sh`
and `cargo test --locked --workspace`.

## Delivery and the Blood models

[Delivery](Delivery.qnt) tracks three fresh offers, a fourth foreign ID,
repeated claims, receipt order and revocation. Each prompt carries a frozen
picture or voice note. The model records its ID only. Neither the offer
nor a revocation contains any picture or words. A timeout is an observed
event. Scheduler latency, pipe backpressure and OS access controls require
implementation tests.

[The independent Blood models](../paper/models/README.md) cover the same
finite domains. Run them with `blood test --engine native paper/models`.
