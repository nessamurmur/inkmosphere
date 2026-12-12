# Digital Paper

Draw on a blank Linux canvas. Circle one line, add a handwritten request and choose **Send**. Codex can offer a left-to-right animation. **Keep** saves that animation as a separate operation. **Undo** restores the original view.

## Run from a checkout

Use a Linux Wayland or X11 desktop with a C toolchain, Rust and Cargo, Gleam and Erlang/OTP 27 or later. The tested versions are Rust 1.100.1, Gleam 1.19.2 and OTP 27.3.4.1. The first build downloads dependencies and exports the sheet process under `sheet/build/erlang-shipment`. Keep that directory with the checkout while running the binary.

```sh
cargo run --locked -- sketch.paper
```

A new file starts blank. Reopen the same file to recover the page. With no path, the app uses `$XDG_DATA_HOME/digital-paper/page.paper`, falling back to `~/.local/share/digital-paper/page.paper`. The parent directory of an explicit path must already exist.

Drawing and reopening a page work locally. **Send** requires the Codex CLI on your path, signed in on a host that can run `codex exec` and local stdio MCP servers. Check `codex login status` in that environment. Codex can require approval for tools. Keep its normal approval and trust settings.

## Try the two-line example

1. Draw two separate lines with a mouse or touch input. Try drawing the first from right to left.
2. Circle one whole line in a single stroke. Close the loop without crossing any ink. A teal outline and a prompt appear. If the circle intersects ink or contains two lines, draw a tighter circle.
3. Write **animate this line from left to right** in blue on the page. The next strokes after a selection are temporary instructions. Use **Ctrl+Z** to remove a note stroke or **Esc** to cancel.
4. Choose **Send**. If Codex cannot read the note, the app asks you to write it again. If the CLI is missing or fails, keep the page open. The circle and note stay in memory. Check the terminal, fix the problem, then choose **Retry**. Only **Send** and **Retry** start a request.
5. Inspect the looping reveal. **Cancel** leaves the saved page alone. **Keep** saves playback for just the selected stroke. **Undo** appears briefly after keeping or reopening. **Ctrl+Z** can undo the animation after that button disappears.

The app supports one kept animation at a time. New ink while waiting or previewing cancels the pending change. The current canvas uses window coordinates, with no scrolling or zoom. A closed drawing around existing ink is treated as a selection gesture.

## What crosses the boundary

The Rust canvas redraws the selected stroke, circle and note into a PNG in a temporary private directory. It excludes other strokes even when they fall inside the crop bounds. The sheet journal stays local. The request image is shared with the configured Codex session when the session reads the selection.

The binary also serves two stdio MCP tools. `read_selection` returns the PNG and structured `revision` and `stroke_ids`. `propose_edit` takes that revision, the selected `stroke_id` and one action from `animate_left_to_right`, `unclear` or `unsupported`. It can stage one proposal. Only the canvas can keep or undo it.

For a separately connected client, use a private directory you own.

```sh
mkdir -m 700 requests
cargo run --locked -- --handoff requests sketch.paper
```

After **Send**, the terminal prints a one-use request path. Within three minutes, have the client launch `target/debug/digital-paper mcp <request-path>` over stdio. Ask it to inspect the blue handwriting with `read_selection`, then call `propose_edit` using the returned ID and revision. Cancel or finish the request to remove the temporary files. An abrupt app exit can leave a request directory behind.

## Check the implementation

```sh
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
HEGEL_TEST_CASES=500 ICED_TEST_BACKEND=tiny-skia cargo test --locked
(cd sheet && gleam format --check src test && gleam test)
```

The default suite uses simulated Iced input and a deterministic MCP peer. It checks the rendered animation, both targets, untouched pixels, stale replies, recovery and undo. One test kills the BEAM process and retries the original operation. Another kills the supervised OTP worker. Every acknowledged edit is stored in a checksummed, synced journal. Edits refer to the revision of the original drawing and never replace its points.

`automatic_send_retries_the_same_draft` runs with an isolated `PATH`. It checks a missing CLI, a failed process, an empty reply, and a retry through the compiled stdio server. A test process stands in for Codex. The default suite needs no Codex installation or account.

### Check Send with live Codex

Run this opt-in check from the checkout on a Linux host where the standalone Codex CLI is already signed in and can start local stdio MCP servers. Keep the usual sandbox, trust and approval settings. The check sends synthetic handwritten ink to Codex.

```sh
command -v codex
codex --version
codex login status
evidence="$(mktemp -d)"
echo "$evidence"
PAPER_EVIDENCE="$evidence" ICED_TEST_BACKEND=tiny-skia \
  cargo test --locked --test canvas canvas_with_codex_cli -- --ignored --exact --nocapture
```

Expect one passing test. Codex must call `read_selection` and `propose_edit` without a relay. Inspect the PNGs in the printed directory. Only the circled line should animate. The test checks that Preview leaves the journal untouched, **Keep** survives reopening, and **Undo** restores the original pixels.

If `codex exec` reports a read-only file system while initializing its app server, the CLI could not start a turn. Use a host where Codex can initialize its own state. Keep the read-only sandbox for the request. The separate `canvas_with_external_client` test checks `--handoff` only.

## Optional proof checks

`bash proofs/check-revision.sh` builds the sheet and verifies the stale-revision guard in its compiled `paper.beam`. Set `LYNX_HOME` to a [Lynx v0.2.0 checkout](https://github.com/josevalim/lynx/tree/4c49ca1100244200c053c6dc5d18309834302a7e). The check uses Lean 4.36.0 with Lake, Elixir 1.18 and the matching OTP compiler source headers.

`dafny verify proofs/Undo.dfy` checks a separate model of Keep followed by Undo. It uses Dafny 4.11.0. The proof covers that model only. The Rust projection, disk recovery and UI are tested separately.
