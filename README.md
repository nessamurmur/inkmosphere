# Inkmosphere

Sketch an architecture, sequence, or workflow on blank paper. Share it with the coding conversation you already have. Your agent can use the requirements in that conversation, ask about unclear ink, or make a change you request.

## Paper and voice

The [paper and voice guide](portable/START-HERE.md) covers the desktop packages with a local English speech model. Open the sample, press Space to animate its arrows, hold V to dictate and release to transcribe. Press Ctrl+Shift+Enter to copy an image and paste it into your current coding conversation. Review the request there before submitting. The [project guide](portable/PROJECT.md) explains the optional stdio MCP connection and the runnable worker.

See the [Android test APK](portable/android/README.md), [iOS Xcode handoff](portable/ios/README.md), [platform results](PLATFORMS.md) and [build and test commands](portable/VERIFY.md). Motion, recording, sharing and accepting a canvas edit are separate actions. There is no toolbar.

## Launch the native Linux alpha

The rest of this page describes the original Linux package with the `runtime` directory. It has its own launch modes and journal. The newer package with a `speech` directory has separate storage. Keep each app's paper files with that app.

Open a terminal in the extracted Linux package. Keep the runtime directory next to the executable. [Start with an editable example](START-HERE.md). Drawing and copying a PNG need no account.

```sh
./inkmosphere --sample
```

Use `./inkmosphere --chat` for a separate personal page, or `./inkmosphere --chat sketch.paper` for a named file. A new personal page opens blank. Reopen the same file to recover the drawing. The sample starts with the Client → API → Worker diagram and saves your edits too. Both modes leave you in charge of which chat receives each attachment.

This package targets x86-64 Linux with a desktop, X11 libraries, glibc, libstdc++, libtinfo 6 and zlib. The supplied binary uses glibc 2.39 or newer and libstdc++ with GLIBCXX_3.4.29. Build from source on older distributions. The app includes the sheet runtime. It writes feedback to the terminal and keeps all controls off the paper.

## Correct a drawing

- **Shift+left-click** a stroke to erase it. Touch the part you mean. The stroke closest to the initial contact disappears when you release. A sweep still removes just one stroke. A tie at a crossing picks the last stroke drawn.
- Press **Esc** before releasing to cancel the gesture. This stops any live share and keeps the selected area. A separate **Esc** while idle clears the area.
- **Ctrl+Z** undoes the last saved edit. **Ctrl+Shift+Z** redoes it. Both work after reopening. Drawing, erasing or keeping a new edit clears the redo history. Erasing a moving line removes its motion too. Undo restores both.
- While writing a blue note, **Ctrl+Z** removes a note stroke. During preview it dismisses the proposal. Only **Ctrl+K** keeps a proposal. Return to drawing with **Esc** before erasing paper ink.

An edit withdraws the active share. A selected region stays selected. Copy again to share the corrected version. Erased strokes stay in the private `.paper` history for Undo. Share a snapshot to exclude them. A client or clipboard manager can keep copies it already received.

This build reads older pages. Earlier builds cannot read the new erase and history records. Make a copy before opening an older drawing if you might switch back.

## Share in the current conversation

1. Draw with the left mouse button. Ordinary circles and handwriting stay on paper. Middle-drag to pan and scroll to zoom around the pointer. Press **F** to see all ink or **Home** for the original view. If that view would be empty when you reopen a drawing, the app fits all the ink into the window.
2. To share part of the drawing, press **R**, then drag between two opposite corners. The terminal confirms the selection. The rectangle stays active without an outline until you clear it or choose another selection. An empty or incomplete selection cannot send the whole sheet.
3. Press **Ctrl+Shift+C** for an image. Confirm the terminal reports the intended scope. Paste into an image-capable chat. For [Inkmosphere MCP](CONNECT.md), **right-click once** or press **Ctrl+Enter** instead. Paste the request into the current conversation within five minutes. In OpenCode with the bundled plugin, type `/ink` and a space before pasting. Leave the drawing open.
4. Add what you want the agent to do. For example, “Check this against the constraints we agreed on. If the diagram is clear, implement the retry policy and run the tests.” Sending the drawing alone authorizes no file changes.
5. **Esc** withdraws a live request and retains the region. **Esc** when idle clears the region. To retry, skip Esc and copy again. A fresh request, successful PNG copy or new ink withdraws the previous clipboard request. The agent can retain information it has already read.

The whole-sheet snapshot covers the ink, including points outside the viewport. The region snapshot clips lines at its edges. Neither includes window controls, conversation text, or the page journal. A PNG on the clipboard is a separate copy. Your clipboard manager and your chosen client control their copies.

## Try a reviewable canvas edit

1. Start a new drawing with `./inkmosphere --chat lines.paper`. Draw two separate lines. Try drawing the upper line from right to left.
2. Press **L**, then circle exactly one whole line. Avoid crossing either line. If the circle is ambiguous, the terminal asks for a tighter circle. Draw it again or press **Esc**.
3. Write “animate this line” in blue and sketch a right-pointing arrow beside the words. You can also write “animate this line from left to right.” **Ctrl+Z** removes the last note stroke. Right-click once or press **Ctrl+Enter**. Paste the request into the connected Codex conversation.
4. Watch the arrowhead follow the line to the right, pause and repeat. It moves right even if you drew the line backward. **Ctrl+K** keeps it. **Esc** discards it. Closing during preview saves no animation. Reopen the same drawing and press **Ctrl+Z** to undo a kept animation.

You can also draw the arrow itself in one continuous stroke. Draw the shaft to the right, draw one wing back, return to the tip, then draw the other wing. Circle this arrow with **L** and write “animate this line.” The preview moves your own arrowhead. Separate strokes inside the circle remain ambiguous.

If the agent needs clarification, your handwriting stays on the page. Add a detail or use **Ctrl+Z** to correct the note, then send it again.

If the client is unavailable, keep the app open. **Ctrl+Shift+C** copies just the line, circle and handwritten note for discussion. A PNG cannot return a preview. **Ctrl+Enter** prepares a fresh request in `--chat` or `--sample`. During the wait, **Esc** stops the request and restores the circle and note. A second **Esc** discards the draft. A failed launch or timeout also preserves it. Drafts stay in memory. Drawing a new stroke while waiting or previewing cancels the pending edit.

The agent can offer a moving right arrow or a plain left-to-right reveal. If you want the reveal, ask for one without an arrowhead. The writer’s original stroke stays intact. Sharing a kept arrow shows its resting direction. An earlier version can reopen existing plain reveals but cannot read the new arrow event, so keep a copy before going back to an older build. The agent can discuss or work on any diagram in chat. The canvas never runs instructions in the drawing.

## Other platforms and input

[See platform evidence and adapter boundaries](PLATFORMS.md). The gesture assignments are provisional. The Linux tests include simulated touch and stylus events. No physical pen is required to run the checks.

The earlier Android JNI prototype remains in `android/`. See `android/README.md` to replay that Activity on Linux or build it on a host with the Android SDK and NDK. The paper and voice APK uses the WebAssembly version of the Rust engine and a separate application ID.

## Build from source

Use a Linux desktop with a C toolchain, Rust and Cargo, Gleam, and Erlang/OTP 27 or later. The verified build uses Rust 1.100.1, Gleam 1.19.2, and OTP 27.3.4.1. The first build downloads dependencies. From the checkout run

```sh
cargo run --locked -- --chat sketch.paper
```

The checkout binary is `target/debug/digital-paper`. Keep `sheet/build/erlang-shipment` with that checkout. Without a path the app reopens `$XDG_DATA_HOME/digital-paper/page.paper`, or `~/.local/share/digital-paper/page.paper`. The example uses `sample.paper` in the same directory. The parent of an explicit path must exist.

To build a portable directory with Python 3 and the local OTP runtime, use a new destination.

```sh
bash scripts/package-linux.sh target/Inkmosphere
cd target/Inkmosphere
./inkmosphere --chat sketch.paper
```

The paper stores signed world coordinates up to four million units on either side of the origin. Existing positive-coordinate pages open unchanged. Older builds can reject new out-of-range coordinates. Keep backups before switching versions.

## Run the checks

```sh
cargo fmt --all --check
cargo clippy --locked --workspace --all-targets -- -D warnings
HEGEL_TEST_CASES=500 ICED_TEST_BACKEND=tiny-skia cargo test --locked
(cd sheet && gleam format --check src test && gleam test)
cargo test --locked --lib sheet::tests::kill_beam_and_retry_kept_edit -- --exact --nocapture
cargo test --locked --lib sheet::tests::retry_after_synced_keep_with_a_lost_acknowledgement -- --exact
cargo test --locked --lib sheet::tests::retry_after_synced_erase_undo_and_redo -- --exact --nocapture
HEGEL_TEST_CASES=500 HEGEL_STATISTICS=true cargo test --locked --test correction -- --nocapture
```

The default tests simulate input and use a deterministic MCP peer. No agent account is required. They check region privacy, world coordinates, ambiguous gestures, stale edits, failed sends, isolated previews, and undo. The crash tests kill the BEAM process and retry the same operation, including a lost acknowledgement after a synced write. The journal stores one synced, checksummed record per accepted change. A Gleam test also kills the supervised worker.

[Check live clients and recover failed requests](CONNECT.md) before treating a test peer as evidence of a real model turn.

To test the optional OpenCode plugin with Node.js 24 or later, run `node --test tests/opencode.test.mjs` in the checkout. See [the connection guide](CONNECT.md) to exercise the real OpenCode transport with offline responses.

## Optional proof checks

`bash proofs/check-revision.sh` builds the sheet and verifies the stale-revision guard in its compiled `paper.beam`. Set `LYNX_HOME` to a [Lynx v0.2.0 checkout](https://github.com/josevalim/lynx/tree/4c49ca1100244200c053c6dc5d18309834302a7e). The check uses Lean 4.36.0 with Lake, Elixir 1.18 and the matching OTP compiler source headers.

`dafny verify proofs/Undo.dfy` checks a separate model of Keep followed by Undo. It uses Dafny 4.11.0. The proof covers that model only. The Rust projection, disk recovery and UI are tested separately.
