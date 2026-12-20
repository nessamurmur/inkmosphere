# Check history and tablet input

From the repository root, use Node 24, Java 21, and stable Rust (1.89 or later).
The first run downloads Quint's evaluator and Apalache, which includes TLC.

```sh
npm ci --prefix quint
bash quint/check.sh
export PATH="$PWD/quint/node_modules/.bin:$PATH"
cargo test --locked -p inkmosphere-core --test history_model
```

## Undo and redo history

[History.qnt](History.qnt) models one call to [Paper::apply](../core/src/paper.rs)
per step. A draw's revision identifies its stroke. Erasing a target hides its
motion. Legacy undo can remove a live motion beneath newer ink. Undo and redo
append events. A retry returns the original revision even after an undo.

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
  points, live animation, and next undo and redo against the model. It also
  replays the accepted log after each request. It skips locally if Quint is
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
The scenarios check intent and path ownership. They do not replay Quint
traces against Rust. When either handler changes, update the model and scenarios
and rerun `bash quint/check.sh` and `cargo test --locked --workspace`.
