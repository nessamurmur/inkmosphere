# Check undo and redo history

From the repository root, use Node 24, Java 21, and stable Rust (1.89 or later).
The first run downloads Quint's evaluator and Apalache, which includes TLC.

```sh
npm ci --prefix quint
bash quint/check.sh
export PATH="$PWD/quint/node_modules/.bin:$PATH"
cargo test --locked -p inkmosphere-core --test history_model
```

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

## Bounds and evidence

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
