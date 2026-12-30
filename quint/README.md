# Independent checks with Quint and TLC

Start with the [Blood models](../paper/models/README.md). These twelve
Quint specifications give a second implementation of the shared rules.
The application and its tests in Blood do not import Quint. The twelve
additional Blood models cover phone pairing, Android swipes, granted
line reads, the practice page, barrel-button release, pointer capture,
local paper selection, WebView lifecycle, early withdrawal of a share,
thin-line coverage, clipboard ownership and recovery from storage failures.

## Run from the checkout root

Use Node 24 or newer, npm, Java 21, Bash, Blood 0.0.20, Clang 19 and wasm-ld 19.
First use fetches the pinned Quint 0.35.0 evaluator and the Java tools for
TLC. See [install-evaluator.sh](install-evaluator.sh) and the
[CI matrix](../.github/workflows/quint.yml).

```sh
npm ci --prefix quint --ignore-scripts --no-audit --no-fund
npm ci --prefix proofs/hegel --ignore-scripts --no-audit --no-fund
blood pkg fetch
node --test quint/tar-compat/check.cjs
bash quint/check.sh
bash quint/replay.sh
```

Quint 0.35 passes a stream to the archive extractor. The local
[adapter](tar-compat/index.cjs) passes that stream to tar 8 as its
`input` option. Keep the override until Quint supports this API directly.
The offline test checks both a rejected checksum and a valid archive.

A full check builds the Blood Wasm modules before the front-end tests.
For a history-only run, build them with `bash portable/build.sh wasm`
before replay. On smaller hosts try
`export _JAVA_OPTIONS='-Xmx2000m -XX:ActiveProcessorCount=2'`.
Run the package installers and checks sequentially so the JavaScript
dependencies stay in place throughout a run.

| Argument to `check.sh` | Specifications | Safety | Progress | Scenarios | Required observations | Mutants |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `history` | [History](History.qnt), [Tablet](Tablet.qnt) | 16 | 0 | 18 | 35 | 5 |
| `journal` | [Journal](Journal.qnt) | 7 | 1 | 15 | 20 | 10 |
| `delivery` | [Delivery](Delivery.qnt) | 6 | 0 | 3 | 6 | 2 |
| `frontend` | [Review](Review.qnt), [Ink](Ink.qnt), [Mark](Mark.qnt), [Voice](Voice.qnt), [Answer](Answer.qnt), [Binding](Binding.qnt), [Crop](Crop.qnt), [Motion](Motion.qnt) | 31 | 3 | 26 | 53 | 12 |
| All | 12 specifications | 60 | 4 | 62 | 114 | 29 |

The runner typechecks the spec and its scenarios, checks coverage with
seed 42, exhausts the finite graph with TLC and requires each negative
control to fail for the intended reason. A full pass also catches six
additional controls, including two faults compiled into disposable copies
of the Blood browser code. The 12 distinct-state counts sum to 66,480
across separate abstractions. Each count must match its counterpart
in the [Blood model table](../paper/models/README.md) exactly.
Investigate missing or unexpected transitions before updating a bound.

## How the checks reach the implementation

- [History replay](replay.sh) generates 300 traces of 24 steps with seed
  142. The [driver](../tests/blood/history.mjs) sends the resulting requests
  through the public Wasm interface and checks revisions, errors and ink.
  The [native test](../paper/ink/history_tests.blood) checks all 398,406
  distinct outgoing choices in the Blood graph, including retries after Undo.
- [Tablet](../paper/ink/input_tests.blood) compares all 432,454 edges with
  the actual pen and finger handlers. The bounded model abstracts device
  coordinates and camera geometry. Separate tests use real coordinates.
- [Journal](../paper/store/journal_tests.blood) projects all 12,577 states
  onto bytes for recovery. `Sheet` and `Rust` in the independent spec name
  historical recovery orders. The current writer validates every complete
  frame and its event before removing an incomplete tail. The filesystem
  tests also cover loss of a directory entry on first save and refusal to
  continue after a failed sync. [Replacement tests](../paper/store/replaced_tests.blood)
  drive every order of up to five saves, renames and replacements through
  the writer.
- [Delivery](../paper/ink/delivery_tests.blood) compares the receipt and
  disclosure decisions with real outgoing messages. A private request can
  be claimed once by its intended recipient. A late receipt cannot reactivate
  an expired offer.
- [Hegel](../proofs/hegel) evaluates the front-end Quint functions on
  generated examples and compares them with the Blood Wasm editor and
  OpenCode bindings. Tests include aborted input, old callbacks, proposal
  target and scope, clipping and playback geometry.

The fair-progress checks assume continuous opportunities to complete
recording, finish playback, settle a turn or open a file. A stalled
device or provider can violate that assumption. Neither model checking
nor trace agreement proves arbitrary products of these systems. See
the [verification guide](../proofs/README.md) for end-to-end tests.

## Reproduce a counterexample

```sh
quint/node_modules/.bin/quint run quint/History_test.qnt --step sample --seed 142 --max-steps 24 --verbosity 2
quint/node_modules/.bin/quint verify quint/History.qnt --backend tlc --invariant retryUnchanged </dev/null
quint/node_modules/.bin/quint verify quint/Voice.qnt --backend tlc --temporal pendingCallbackSettles </dev/null
```

Read a safety failure from the initial state to the first bad transition.
For a progress failure, inspect the prefix and repeating cycle. Confirm that
the fair action is enabled throughout the relevant suffix. Preserve the
smallest concrete failing interaction in a regression test.
