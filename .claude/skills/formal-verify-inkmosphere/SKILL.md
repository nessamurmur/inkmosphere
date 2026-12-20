---
name: formal-verify-inkmosphere
description: "Keep Inkmosphere's 11 Quint models and 18 Lynx laws in step with the Rust core, native tablet UI, mobile and Gleam journals, web front end, OpenCode plugin, and Go host. Use when editing core/src/{paper,document,proposal,contact}.rs, src/ui/{tablet,canvas,desktop}.rs, mobile/src/journal.rs, sheet/src/{paper.gleam,paper_sheet.gleam,journal.erl}, portable/engine/src/lib.rs, portable/web/{paper,input,review,voice,answers,motion}.js, scripts/opencode/{index.js,connected.mjs}, portable/host/{conversation,link,upgrade,answer,main}.go, quint/*.qnt, proofs/*.erl, or when the Quint, Quint journal, or Quint front-end CI jobs fail."
---

# Formal verification for Inkmosphere

Inkmosphere uses two formal verification layers.

- **Quint** (`quint/*.qnt`, `quint/*_test.qnt`, `quint/check.sh`) models and exhaustively checks 11 bounded state machines and geometry specs with TLC (both invariants and temporal liveness properties), simulates traces with required observations, rejects deliberately broken mutants, and compares the models against real code through `core/tests/history_model.rs`, `tests/tablet_model.rs`, `mobile/tests/journal_model.rs`, and `proofs/hegel/*.test.mjs`.
- **Lynx** (`proofs/*.erl`, `proofs/check-revision.sh`) proves 18 laws in Lean over compiled Gleam bytecode (`sheet/src/paper.gleam` compiled to `paper.beam`) and executable Erlang reference models that Go Hegel tests compare against `portable/host/*.go`.

## Sync commit and drift check

Last confirmed in sync with the code at commit `d8935ae` on `main`.

Before trusting a passing run after changes to covered files, check whether covered code changed since the sync commit:

```sh
git log --oneline d8935ae..HEAD -- core/src/ src/ui/ mobile/src/journal.rs sheet/src/ portable/engine/src/lib.rs portable/web/ scripts/opencode/ portable/host/
```

Move the sync commit forward only after you inspect every change in covered code, update the affected models, laws, and coverage record below to match the code, and confirm the full suite passes.

## Setup and tool versions

Run all commands from the repository root. On hosts with limited memory, cap Java heap and cores for Quint and TLC, and run checks sequentially rather than in parallel:

```sh
export _JAVA_OPTIONS='-Xmx1536m -XX:ActiveProcessorCount=2'
```

### Quint setup

Install Node 24, Java 21, stable Rust 1.89 or later with `wasm32-unknown-unknown`, and `@informalsystems/quint` 0.35.0 (pinned in `quint/package-lock.json`). The first run downloads Quint's Rust evaluator and Apalache, which bundles TLC.

```sh
rustup target add wasm32-unknown-unknown
npm ci --prefix quint
npm ci --prefix proofs/hegel --ignore-scripts --no-audit --no-fund
```

### Lynx setup

Install Gleam 1.19.2, Erlang OTP 27.3.4.1 with matching Erlang source headers, Elixir 1.18.4, Lean 4.36.0 with Lake, and an unmodified Lynx v0.2.0 checkout at commit `4c49ca1100244200c053c6dc5d18309834302a7e`.

```sh
export LYNX_HOME="$(mktemp -d)"
git -C "$LYNX_HOME" init -q
git -C "$LYNX_HOME" fetch --depth 1 https://github.com/josevalim/lynx.git 4c49ca1100244200c053c6dc5d18309834302a7e
git -C "$LYNX_HOME" checkout --detach FETCH_HEAD
```

## Running the checks

### Quint suites and CI jobs

Run the complete Quint check (all 11 models, TLC, mutants, Wasm build, Hegel comparisons, and front-end controls):

```sh
bash quint/check.sh
```

Run a focused suite matching the GitHub Actions workflows:

| Command | Models | Matching CI workflow and job |
| --- | --- | --- |
| `bash quint/check.sh history` | `History`, `Tablet` | `.github/workflows/quint.yml` (`history`) |
| `bash quint/check.sh journal` | `Journal` | `.github/workflows/quint-journal.yml` (`journal`) |
| `bash quint/check.sh frontend` | `Review`, `Ink`, `Mark`, `Voice`, `Answer`, `Binding`, `Crop`, `Motion` | `.github/workflows/quint-frontend.yml` (`frontend`) |

The `history` CI job also replays `History.qnt` traces against Rust `Paper::apply` and `Paper::replay`, and replays `Tablet.qnt` traces and `Tablet_test.qnt` scenarios against Rust `TabletState` and `Contacts`. The `journal` CI job replays `Journal_test.qnt` traces and scenarios against Rust `Journal`:

```sh
export PATH="$PWD/quint/node_modules/.bin:$PATH"
cargo test --locked -p inkmosphere-core --test history_model
ICED_TEST_BACKEND=tiny-skia cargo test --locked -p digital-paper --test tablet_model
cargo test --locked -p inkmosphere-mobile --test journal_model -- --test-threads=1
```

Note that `history_model`, `tablet_model`, and `journal_model` skip locally when `quint` is absent from `PATH` and `quint/node_modules/.bin`, and fail when `CI` is set.

### Lynx proofs and mutation controls

Run all 18 Lynx laws against compiled `paper.beam` and the three Erlang references:

```sh
LYNX_HOME=<Lynx v0.2.0 checkout> bash proofs/check-revision.sh
```

Run the mutation controls for Lynx and the Go and JS Hegel suites (mutates disposable copies only):

```sh
LYNX_HOME=<Lynx v0.2.0 checkout> bash proofs/controls.sh
```

## What passing looks like

`bash quint/check.sh` prints two summary lines at the end and fails if any minimum count is missed or any mutant survives:

- **Full run.** `11 models, 52 invariants, 4 temporal, 56 scenarios, 104 witnesses` and `25 mutants caught, 6 controls caught`.
- **`history` suite.** `2 models, 16 invariants, 0 temporal, 18 scenarios, 35 witnesses`, `5 mutants caught, 0 controls caught`.
- **`journal` suite.** `1 models, 5 invariants, 1 temporal, 12 scenarios, 16 witnesses`, `8 mutants caught, 0 controls caught`.
- **`frontend` suite.** `8 models, 31 invariants, 3 temporal, 26 scenarios, 53 witnesses`, `12 mutants caught, 6 controls caught`, plus `# pass 10` from the Node Hegel test runner.
- **Minimum distinct TLC states enforced by `quint/check.sh`.** `History` 28196, `Tablet` 19657, `Journal` 4704, `Review` 159, `Ink` 160, `Mark` 169, `Voice` 2957, `Answer` 335, `Binding` 31, `Crop` 1250, `Motion` 216.

`cargo test --locked -p inkmosphere-core --test history_model` passes `paper_matches_history`, replays 100 traces with 1,200 requests, asserts replay coverage floors across every `Change` request kind (at least 10 total and 1 accepted per kind) and every reply kind (`Accepted`, `Retry`, `IdConflict`, `Stale`, `Invalid`, at least 10 per kind), and prints the action, request, and reply histogram (visible with `-- --nocapture`).
`ICED_TEST_BACKEND=tiny-skia cargo test --locked -p digital-paper --test tablet_model` passes `handlers_match_tablet_model` (200 traces x 20 steps, 4,000 events) and all 12 `#[quint_test]` scenario replays from `Tablet_test.qnt`.
`cargo test --locked -p inkmosphere-mobile --test journal_model -- --test-threads=1` passes `journal_matches_model` (200 traces x 20 steps, 4,000 operations) and 11 of 12 `#[quint_test]` scenario replays from `Journal_test.qnt` (`badEventSheetTest` stays model-only for the Gleam `Sheet` reader).

`bash proofs/check-revision.sh` finishes with:

```text
Lynx verified the compiled paper, dispatch, answer and installation references, no cache or diagnostics
```

followed by 18 `Verified <name/arity>` lines: `answer_available/0`, `answer_pending/1`, `answer_private/2`, `answer_revoked/3`, `claim_once/0`, `foreign_link/1`, `fresh_exhausted/7`, `fresh_stale/9`, `id_conflict/11`, `inactive_offer/2`, `increments/1`, `link_retry/0`, `link_roundtrip/0`, `link_upgrade/0`, `overflow/0`, `reject_stale/2`, `retry_same/9`, `terminal_receipt/1`.

## Coverage record

### Quint models

#### 1. `quint/History.qnt` and `quint/History_test.qnt`

- **Covered source.** `core/src/paper.rs` and `core/tests/history_model.rs`.
- **Actions and pure helpers.**
  - `apply`, `accept`, `valid`, `project`, `submit`, `sample`, `step` map to `Paper::apply`, `Paper::project`, `valid_stroke`, and `has_width` in `core/src/paper.rs`.
  - `observe`, `live`, `top`, `edit` map to `Paper::revision`, `Paper::strokes`, `Paper::animation`, `Paper::undo`, and `Paper::redo` in `core/src/paper.rs`.
- **Key invariants (9).** `revisionMatches`, `retryUnchanged`, `rejectedUnchanged`, `editClearsRedo`, `undoRedoRestoresInk`, `replayMatches` (maps to `Paper::replay`), `oneAnimation`, `undoRestoresInk`, `keepAndUndo`.
- **Code link.** `core/tests/history_model.rs` (`paper_matches_history`) drives `Paper::apply` and `Paper::replay` from 100 `History.qnt` traces using `quint-connect`, prints the action, request-kind, and reply-kind histogram, and checks every request and reply kind defined by the driver's exhaustive `Change` and `Rejection` enums against fixed coverage floors (`10` requests per kind, `1` accepted per kind, and `10` replies per kind).

#### 2. `quint/Tablet.qnt` and `quint/Tablet_test.qnt`

- **Covered source.** `src/ui/tablet.rs`, `src/ui/desktop.rs`, `core/src/contact.rs`, `src/ui/canvas.rs`, and `core/tests/interaction.rs`.
- **Actions and pure helpers.**
  - `apply` (`ProximityIn`, `Hover`, `TipDown`, `TipMove`, `TipUp`, `ProximityOut`), `lift`, `leave` map to `TabletState::apply` in `src/ui/tablet.rs`.
  - `CancelDrag` maps to `TabletState::cancel_drag` in `src/ui/tablet.rs` (invoked from `Input::Paper(Message::Cancel | Message::CancelContact)` in `src/ui/desktop.rs`).
  - `FocusLost` maps to `TabletState::cancel` in `src/ui/tablet.rs` (`Input::WindowUnfocused` in `src/ui/desktop.rs`) and `Event::Window(window::Event::Unfocused)` resetting `Pen` in `src/ui/canvas.rs`.
  - `SurfaceLeave` maps to `wayland::PendingTool::leave_surface` in `src/ui/tablet.rs` (synthesizes `TipUp` when `tip_down` is true, then emits `ProximityOut`).
  - `begin` (`Begin`, `BeginPen`), `moved` (`Move`), `finish` (`End`), `CancelContacts` map to `Contacts::begin`, `Contacts::moved`, `Contacts::end`, and `Contacts::cancel` in `core/src/contact.rs` (called from `src/ui/canvas.rs`).
- **Key invariants (7).** `oneStroke`, `onlyOnRelease`, `stylusOwnsPath`, `cancelCommitsNothing`, `eraserNeverInks`, `leaveClearsPending`, `secondFingerNavigates`.
- **Code link.** `tests/tablet_model.rs` drives `TabletState` (`src/ui/tablet.rs`) and `Contacts` (`core/src/contact.rs`) from 200 simulated `Tablet.qnt` traces (20 steps each) and replays all 12 `Tablet_test.qnt` runs with `#[quint_test]` via `quint-connect`.

#### 3. `quint/Journal.qnt` and `quint/Journal_test.qnt`

- **Covered source.** `mobile/src/journal.rs`, `sheet/src/journal.erl`, and `sheet/src/paper_sheet.gleam`.
- **Actions and pure helpers.**
  - `openFile` with `Rust` reader, `open`, `recover` map to `Journal::open` (including `file.try_lock()`, header check, CRC32 check, JSON decode, and `file.set_len` tail truncation) in `mobile/src/journal.rs`.
  - `openFile` with `Sheet` reader, `recover` map to `journal:load/1`, `journal:checked/1`, and `journal:truncate_tail/2` in `sheet/src/journal.erl` followed by `recover/1` (`wire.parse` and `paper.decide`) in `sheet/src/paper_sheet.gleam`. The sheet truncates an unfinished tail before decoding JSON; Rust validates complete frames before truncating.
  - `commit`, `tear`, `write`, `bytes`, `canWrite` map to `Journal::commit` in `mobile/src/journal.rs` (sets `self.failed = true` across `write_all` and `sync_all`) and `journal:append/2` in `sheet/src/journal.erl` called from `handle/3` in `sheet/src/paper_sheet.gleam` (which stops the actor via `actor.stop_abnormal` on failure so recovery reruns).
  - `close` and `corrupt` model lock release and between-session disk faults (`BadHeader`, `BadChecksum`, `BadData`, `BadEvent`, `NoTab`).
- **Key invariants (5).** `recoveredIsCommitted`, `damageNeverDropped`, `reopenSame`, `failsOnlyOnDamage`, `writerSeesCommitted`.
- **Temporal property (1).** `recoveryAlwaysEnds`. Under `opens.weakFair(Set(seen))`, any non-terminal `seen` value eventually reaches `Opened`, `Busy`, or `Refused`. Its mutant returns `Damaged` instead of `Refused` in `open` on recovery failure.
- **Code link.** `mobile/tests/journal_model.rs` drives `Journal` (`mobile/src/journal.rs`) from 200 simulated `Journal_test.qnt` (`stepRust`) traces (20 steps each) and replays 11 of 12 `Journal_test.qnt` runs with `#[quint_test]` via `quint-connect`. The Gleam/Erlang `Sheet` reader (`sheet/src/journal.erl`, `sheet/src/paper_sheet.gleam`) and `badEventSheetTest` remain model-only.

#### 4. `quint/Review.qnt` and `quint/Review_test.qnt`

- **Covered source.** `core/src/proposal.rs`, `portable/engine/src/lib.rs`, and `portable/web/paper.js`.
- **Actions and pure helpers.**
  - `allowed`, `eligible`, `receive` map to `Proposal::check` and `Action::motion` in `core/src/proposal.rs`, `Request::Keep` in `portable/engine/src/lib.rs`, and `poll` setting `preview` in `portable/web/paper.js`.
  - `decide` maps to `paper.keep` (submitting `preview.change` via `Request::Apply`) and `paper.escape` (clearing `preview`) in `portable/web/paper.js`.
  - `undo` and `edit` map to `Request::Undo` and `commit` in `portable/engine/src/lib.rs` and `portable/web/paper.js`.
- **Key invariants (3).** `noProposalWrites`, `stalePreviewCannotCommit`, `oneKeptMotion`.
- **Code link.** `proofs/hegel/review.test.mjs` evaluates `receive`, `decide`, and `undo` through `proofs/hegel/quint.mjs` (`review`) against Wasm `engine()`.

#### 5. `quint/Ink.qnt` and `quint/Ink_test.qnt`

- **Covered source.** `core/src/document.rs`, `portable/engine/src/lib.rs`, and `portable/web/paper.js`.
- **Actions and pure helpers.**
  - `world`, `inPicture`, `showInk`, `translateInk` map to `Document::preview_ink` and `Document::capture_with_origin` in `core/src/document.rs` (exposed as `Request::PreviewInk` in `portable/engine/src/lib.rs`).
  - `reviewInk` and `review` map to `poll` (`p.action === "draw"`), `paper.keep`, and `paper.escape` in `portable/web/paper.js` plus `Request::Apply` in `portable/engine/src/lib.rs`.
- **Key invariants (2).** `staysInPicture`, `oneApprovedStroke`.
- **Code link.** `proofs/hegel/ink.test.mjs` evaluates `showInk` and `translateInk` through `proofs/hegel/quint.mjs` (`preview_ink`) against Wasm `engine()`.

#### 6. `quint/Mark.qnt` and `quint/Mark_test.qnt`

- **Covered source.** `portable/web/review.js` and `portable/web/input.js`.
- **Actions and pure helpers.**
  - `beginCheck`, `traceCheck` (with `bend`), `endCheck` map directly to `mark`, `trace`, and `verdict` in `portable/web/review.js`.
  - `reviewMark` maps to the review chord guards in `bind` (`down`, `move`, `up`, `cancel`) in `portable/web/input.js`: same `shown()` object, uninterrupted input, elapsed `< 1800` ms, 1 or 3 contacts, and unanimous decisions on release.
- **Key invariants (2).** `onlyABendArmsTheCheck`, `noAccidentalApproval`.
- **Code link.** `proofs/hegel/mark.test.mjs` evaluates `beginCheck`, `traceCheck`, `endCheck`, and `reviewMark` through `proofs/hegel/quint.mjs` (`mark`) against the DOM event binding in `portable/web/input.js`.

#### 7. `quint/Voice.qnt` and `quint/Voice_test.qnt`

- **Covered source.** `portable/web/voice.js`, `portable/web/paper.js`, and `portable/web/input.js`.
- **Actions and pure helpers.**
  - `listen` (`Start`, `Stop`, `ReleaseToChat`, `Cancel`, `Blur`, `ChangeScope`, `Share`, `Complete`) maps to `start`, `stop`, and `cancel` in `portable/web/voice.js`, `paper.startVoice`, `paper.stopVoice(send)`, `cancelVoice`, `changeScope`, and `share` (guarded by `voiceRevision`) in `portable/web/paper.js`, and the `blur`, `cancel`, `Shift+V`, and gesture handlers in `portable/web/input.js`.
- **Key invariants (6).** `preservesVoice`, `noImplicitSharing`, `onlyDeliberateReleaseCanArm`, `completedTalkIsSingleUse`, `oldResultIgnored`, `cancellationInvalidatesCapture`.
- **Temporal property (1).** `pendingCallbackSettles`. Under `deliverComplete.weakFair((state, callback))`, any `Decoding` or `ForChat` state eventually returns to `Idle`. `callback` holds the one result a stopped or released capture owes and records its delivery even when `listen` ignores it. Its mutants ignore every `Complete` in `Decoding`, or only a failed one.
- **Code link.** `proofs/hegel/voice.test.mjs` and `proofs/hegel/linked.test.mjs` evaluate `listen` through `proofs/hegel/quint.mjs` (`voice`) against `proofs/hegel/voice-surface.mjs`.

#### 8. `quint/Answer.qnt` and `quint/Answer_test.qnt`

- **Covered source.** `portable/web/answers.js`.
- **Actions and pure helpers.**
  - `hearStep` event `0` maps to `play(id)` toggling `stop(true)` or starting `speak(id)` in `player` (`portable/web/answers.js`).
  - `hearStep` event `1` and `silence` map to `stop(announce)` in `portable/web/answers.js`.
  - `hearStep` event `2` maps to `speak` resolving `api("listen", ...)` and starting playback when `ready()` (`active === run && !document.hidden`) holds.
  - `hearStep` event `3` maps to `finish`, `onend`, `onended`, and the error catch gated by `active === run`.
- **Key invariants (5).** `playbackValid`, `onlyTheActiveAnswer`, `stopStaysSilent`, `listenAgainStops`, `oldPlaybackCannotInterrupt`.
- **Temporal property (1).** `playbackSettles`. Under `finishActive.weakFair(Set(state))`, any active playback with `state.active > 0` eventually clears to `0`. Its mutant ignores finish or error events when `not(p.audible)`.
- **Code link.** `proofs/hegel/answers.test.mjs` evaluates `hearStep` through `proofs/hegel/quint.mjs` (`playback`) against `player` in `portable/web/answers.js`.

#### 9. `quint/Binding.qnt` and `quint/Binding_test.qnt`

- **Covered source.** `scripts/opencode/index.js` and `scripts/opencode/connected.mjs`.
- **Actions and pure helpers.**
  - `mayUse` maps to `binding(id)` (300,000 ms expiry pruning) and the `execute.before` tool hook in `scripts/opencode/index.js`.
  - `submit` and `settle` (`turn`, `reply`) map to the `/ink` command `execute` handler in `scripts/opencode/index.js` (`entry.submission = attempt`, clearing only when `entry.submission === attempt` in `catch`) and `receive` in `scripts/opencode/connected.mjs`.
  - `offerReference` maps to the `context` session hook in `scripts/opencode/connected.mjs` (checks `active`, `entry.direct`, `entry.submission`, `sessionID`, `expires`, `inkmosphereTurn` marker on the last user message, and `tools.inkmosphere_read_sheet`).
- **Key invariants (5).** `referenceNeedsMatchingTurn`, `freshTurnRetiresReference`, `sameChatAndExpiry`, `latestAttemptOwnsTools`, `earlierFailureCannotRevokeRetry`.
- **Temporal property (1).** `pendingReplySettles`. Under `settleCurrent.weakFair(Set(replied))`, an active turn without its own reply eventually receives one or clears `active`. `replied` is cleared by `turn`, set only by a reply for the current `attempt`, and kept on late replies, so `lateFailureTest` shows a late failure after the current attempt succeeded is not pending. Witness `awaitingAfterLateReply` shows a turn still pending after a late reply. Its mutant drops replies where `id == state.attempt`.
- **Code link.** `proofs/hegel/binding.test.mjs` evaluates `submit`, `settle`, `mayUse`, and `offerReference` through `proofs/hegel/quint.mjs` (`binding`, `reference`) against `scripts/opencode/index.js` and `scripts/opencode/connected.mjs`.

#### 10. `quint/Crop.qnt` and `quint/Crop_test.qnt`

- **Covered source.** `core/src/document.rs` and `portable/engine/src/lib.rs`.
- **Actions and pure helpers.**
  - `axis`, `both`, `visibleRange`, `clip` map to `Region::clip` and `Fraction::before` in `core/src/document.rs` (invoked by `Region::collect` during `Document::capture` and `Request::Capture` in `portable/engine/src/lib.rs`).
  - `scaled`, `roundHalfUp`, `localPoint` map to `Fraction::local` in `core/src/document.rs`.
- **Key invariants (6).** `axisExact`, `exactRange`, `privateCrop`, `integerRound`, `reversePoint`, `reverseCrop`.
- **Code link.** `proofs/hegel/crop.test.mjs` evaluates `clip` through `proofs/hegel/quint.mjs` (`crop`) against Wasm `engine()`.

#### 11. `quint/Motion.qnt` and `quint/Motion_test.qnt`

- **Covered source.** `portable/web/motion.js`.
- **Actions and pure helpers.**
  - `travelled`, `legAt`, `width`, `arrowhead`, `advance`, `normal` map to `travel` in `portable/web/motion.js`.
- **Key invariants (2).** `travelAlongLeg`, `headFacesForward`.
- **Code link.** `proofs/hegel/motion.test.mjs` evaluates `travelled`, `legAt`, and `arrowhead` through `proofs/hegel/quint.mjs` (`motion`) against `travel` in `portable/web/motion.js`.

### Lynx laws

`proofs/check-revision.sh` compiles `sheet/` with `gleam export erlang-shipment` and verifies all 18 laws with `cache: false` and `cutoffs: [{:paper, :apply_fresh, 3}]`.

#### Compiled Gleam (`sheet/src/paper.gleam` compiled to `paper.beam`)

| Law file | Law name | Compiled functions checked | Gleam source in `sheet/src/paper.gleam` |
| --- | --- | --- | --- |
| `proofs/revision_law.erl` | `reject_stale/2` | `paper:next_revision/2` | `next_revision` (returns `Error(Nil)` when `base != current`) |
| `proofs/backend_laws.erl` | `retry_same/9` | `paper:decide/2` | `decide` (`Ok(old) if old == event -> Retry(old.base + 1)`) |
| `proofs/backend_laws.erl` | `id_conflict/11` | `paper:decide/2` | `decide` (`Ok(_) -> Reject("id_conflict")`) |
| `proofs/backend_laws.erl` | `overflow/0` | `paper:next_revision/2` | `next_revision` (rejects at `4_294_967_295`) |
| `proofs/backend_laws.erl` | `increments/1` | `paper:next_revision/2` | `next_revision` (`Ok(current + 1)` for `0 <= base < 4_294_967_295`) |
| `proofs/fresh_laws.erl` | `fresh_stale/9` | `paper:decide/2`, `paper:fresh/2`, `paper:next_revision/2` | `decide`, `fresh`, and `next_revision` (proves a stale unseen event never hits cutoff `apply_fresh/3`) |
| `proofs/fresh_laws.erl` | `fresh_exhausted/7` | `paper:decide/2`, `paper:fresh/2`, `paper:next_revision/2` | `decide`, `fresh`, and `next_revision` (proves revision `4_294_967_295` never hits cutoff `apply_fresh/3`) |

#### Executable Erlang references (checked against Go host via Hegel)

| Law file | Laws | Reference function checked by Lynx | Go code and Hegel test exercising the table |
| --- | --- | --- | --- |
| `proofs/dispatch_laws.erl` | `inactive_offer/2`, `claim_once/0`, `terminal_receipt/1` | `dispatch_laws:step/3` | `portable/host/conversation.go` (`(*server).receipt`) via `portable/host/dispatch_hegel_test.go` (`TestHegelOnePrivateClaim`, 50 transitions) |
| `proofs/link_laws.erl` | `foreign_link/1`, `link_retry/0`, `link_roundtrip/0`, `link_upgrade/0` | `link_laws:step/2` | `portable/host/link.go` (`checkProject`, `unlinkProject`) and `portable/host/upgrade.go` (`planProject`, `projectPlan.apply`) via `portable/host/link_hegel_test.go` (`TestHegelInstallOwnership`, 8 transitions) |
| `proofs/answer_laws.erl` | `answer_revoked/3`, `answer_private/2`, `answer_pending/1`, `answer_available/0` | `answer_laws:view/4` | `portable/host/answer.go` (`(*server).canListen`, `(*server).listen`) and `portable/host/main.go` (`listen` and `poll` cases) via `portable/host/answer_hegel_test.go` (`TestHegelReplyNeverLeavesTheWrongSheet`, 40 states) |

## Reading failures

### Counterexamples from `quint run`

`quint run` prints states `[State 0]` through `[State N]`, then `[violation] Found an issue`, `❌ <invariantName>`, and a reproduction line with `--seed=... --backend=rust`.

To inspect every variable in a failing trace, rerun the model with `--verbosity 2` (or `3` for full action traces) and omit any `--hide` flags:

```sh
quint/node_modules/.bin/quint run quint/<Model>_test.qnt --seed 42 --max-samples 1000 --max-steps 20 --verbosity 2
```

For `History`, include `--step sample`.

### Counterexamples from TLC (`quint verify --backend tlc`)

When TLC finds a violation, it prints `Error: Invariant q_inv is violated.` followed by `State 1: <Initial predicate>`, `State 2: <step ...>`, and the variable assignments in TLA+ notation (`[field |-> value]`). Because Quint combines all invariants into `q_inv` for TLC, isolate which invariant broke by naming it:

```sh
quint/node_modules/.bin/quint verify quint/<Model>.qnt --backend tlc --invariant <invariantName> < /dev/null
```

Or run `quint run quint/<Model>_test.qnt --seed 42 --verbosity 2`, which names each failed invariant with `❌ <invariantName>`.

For specs that declare `temporal` properties, `quint/check.sh` runs TLC with `--temporal`:

```sh
quint/node_modules/.bin/quint verify quint/<Model>.qnt --temporal <props> --backend tlc < /dev/null
```

Each property is an implication from weak fairness, so it proves progress only on runs where the fair action is taken whenever it stays enabled, and says nothing about a callback that never arrives.

When a temporal property fails, TLC prints `Error: Temporal property q_temporalProps was violated.` followed by prefix states leading into either a repeating lasso (`Back to state N`) or a `Stuttering` suffix. Inspect the loop or stuttering state to separate a missing fairness assumption from a genuine progress bug. If the fair action is enabled throughout the suffix and never taken, the fairness assumption is missing or too narrow. If the pending state stays stuck while the fairness assumption holds (the fair action runs or is blocked by a bad guard without settling the state), you have a genuine progress bug.

### Translating a counterexample and separating bugs from modelling errors

1. Walk the failing trace from `[State 0]` (or `State 1` in TLC) to the final state.
2. Rewrite each transition in the code's words using the Coverage record above (for example, "`Paper::apply` received a `Draw` with `base: 1` while `paper.revision() == 0` and returned `Ok(1)` instead of `Err(Rejection::Stale)`").
3. Open the mapped source functions and check whether every transition in the trace can actually happen in the code.
   - If every transition is possible in the real code, you found a real bug. Report the step-by-step sequence in code terms and state the user harm in one sentence. Do not weaken the invariant or the model to make it pass.
   - If a step cannot happen in the real code (for example, an action guard or state shape in the `.qnt` file drifted from the implementation), it is a modelling error. Update the model from the code, not from the failure output, then reverify.
   - If a Hegel differential test (`proofs/hegel/*.test.mjs`) or a `quint-connect` model test (`history_model`, `tablet_model`, `journal_model`) fails, the implementation and the Quint model disagree on a concrete generated trace. Inspect the printed trace and check which side diverged from the intended contract.

### Reading a Lynx failure

`proofs/check-revision.sh` prints the Elixir `reports` list and exits 1 when any module fails, emits diagnostics, uses a cached result, or misses one of the 18 expected theorems.

- Look for `declaration: "<law_name/arity>"` and `unsolved goals` in the Lean output. The remaining goal shows the exact symbolic case where the compiled function failed to simplify to `true`.
- If the error mentions a cutoff on `paper:apply_fresh/3`, a retry, conflict, stale, or exhausted-revision path in `sheet/src/paper.gleam` reached `apply_fresh/3` instead of rejecting or retrying earlier.
- Decide whether the failure is a real bug (the Gleam code or Erlang reference violated the law) or a tactic break (the behavior still holds, but a Gleam refactor changed the compiled BEAM shape so the `simp` lemmas in the law's `-proof` block need updating). Inspect `sheet/src/paper.gleam` before touching any `-proof` block.

## Extending a model

1. Read the changed source files and update the types, pure helpers, and actions in `quint/<Model>.qnt` so each indivisible step in the code stays one step in the model.
2. Keep existing invariants intact. Change an invariant only when the product promise changed on purpose, and cite the evidence (tests, doc comments, or changelog).
3. Add or update `run ...Test` scenarios and `observation` witnesses in `quint/<Model>_test.qnt` to cover the new behavior.
4. Update `quint/check.sh`:
   - Adjust the model's minimum distinct TLC state count in `history()`, `journal()`, or `frontend()` if the state space changed.
   - Update the expected `models`, `invariants`, `temporal`, `scenarios`, `witnesses`, `mutants`, and `controls` counts in the `case "$*"` block at the bottom of `quint/check.sh`.
5. If a front-end pure function signature changed, update `proofs/hegel/quint.mjs` and the matching `proofs/hegel/*.test.mjs`. If `History.qnt`, `Tablet.qnt`, or `Journal.qnt` changed their events or observed state, update `core/tests/history_model.rs`, `tests/tablet_model.rs`, or `mobile/tests/journal_model.rs`.
6. Run `bash quint/check.sh` and the matching `quint-connect` tests (`history_model`, `tablet_model`, `journal_model`).
7. Update the Coverage record and sync commit in this skill.

## Adding a mutant and proving it is caught

Every property must be able to fail. This repo uses four mutant patterns:

1. **Broken step action in `quint/<Model>_test.qnt`** (used for `History`, `Tablet`, and `Journal`). Define a step action in `<Model>_test.qnt` that injects one fault (for example `acceptStale` in `quint/History_test.qnt`), then add a `reject` call in `quint/check.sh`:
   ```sh
   reject quint/History_test.qnt rejectedUnchanged --step acceptStale
   ```
2. **Temporary-copy `sed` mutation for invariants in `quint/check.sh`** (used for the 8 front-end models and 4 callback controls; `Voice`, `Answer`, and `Binding` also appear under pattern 3). Call `mutate <Model> <invariantName> '<sed-expr>'`, which edits a copy in `$work` and passes it to `reject`:
   ```sh
   mutate Review stalePreviewCannotCommit 's/approve and eligible(s, o)/approve/'
   ```
3. **Temporary-copy `sed` mutation for TLC temporal properties in `quint/check.sh`** (used for `Journal`, `Voice`, `Answer`, and `Binding`). Call `mutate_temporal <Model> <temporalName> '<sed-expr>'`, which edits a copy in `$work` and passes it to `reject_temporal`:
   ```sh
   mutate_temporal Answer playbackSettles 's/else if (event == 3) silence(p)/else if (event == 3 and p.audible) silence(p)/'
   ```
4. **Disposable-copy implementation controls** in `proofs/hegel/controls.sh` (mutates copies of `portable/web/motion.js` and `portable/web/review.js` against executable Quint) and `proofs/controls.sh` (mutates copies of `sheet/src/paper.gleam` against Lynx and `portable/host/{conversation,journal,link,answer}.go` against Go Hegel).

To prove a new mutant is caught:

1. Add the mutant and increment the expected `mutants` or `controls` count in `quint/check.sh` (or add the assertion to `proofs/controls.sh`).
2. Run the suite and confirm the log prints `Caught ... with <property>` (Quint), `Lynx caught ...`, or `Hegel caught ...`.
3. For a Quint invariant mutant, verify that `reject` sees both `[violation]` and `❌ <invariantName>`. For a Quint temporal mutant, verify that `reject_temporal` sees both `Error: Temporal property q_temporalProps was violated.` and `[violation]`. A check that passes or fails for a different reason fails the run.

## What the checks leave out

- **History.** TLC checks up to 5 accepted events with empty, dot, or 2-point horizontal strokes. It omits large coordinates, the 16,384-point limit, revision overflow (proved for Gleam by Lynx), storage I/O, and input devices.
- **Tablet.** Delivers one handler event per step with two finger IDs, one pen ID, and the first three distinct samples, assuming positions are in bounds. It omits coordinates, camera math, barrel buttons, Shift modifier, frame buffering, and physical device timing.
- **Journal.** TLC checks two writers, two event values, and up to three committed frames. It omits oversized frames (`MAX_FRAME`), out-of-order disk persistence, and event base or history checks (covered in `History.qnt`). The Rust model test covers `mobile/src/journal.rs`; the Erlang and Gleam `Sheet` reader (`sheet/src/journal.erl`, `sheet/src/paper_sheet.gleam`) and `badEventSheetTest` stay model-only.
- **Front-end state (`Review`, `Ink`, `Mark`, `Voice`, `Answer`, `Binding`).** Models use finite revision, ticket, and attempt bounds. `Review` checks one selected line at a time, `Mark` uses integer CSS pixels and abstract proposal IDs, `Binding` assumes fresh turn markers, and `Voice` and `Answer` simulate callbacks without real audio hardware, microphones, or live chat providers.
- **Geometry (`Crop`, `Motion`).** `Crop` checks grid points from -1 to 3 against two boxes using scaled integer ticks. `Motion` checks two equal legs of length 5, 25, or 50 in 8 fifths directions and 9 timestamps. Hegel checks larger generated inputs (with a 0.0000001 paper-unit tolerance on canvas rendering), but neither covers arbitrary real coordinates, multi-segment rasterization, or hand-drawn arrow recognition.
- **Lynx (`paper.beam` and Erlang references).** `paper:apply_fresh/3` is a proof cutoff, so valid projection and file I/O are tested rather than proved. `dispatch_laws`, `link_laws`, and `answer_laws` prove laws of executable Erlang references compared to Go by Hegel, leaving filesystem concurrency, OS permissions, trust checks, and live client delivery outside the proof.
