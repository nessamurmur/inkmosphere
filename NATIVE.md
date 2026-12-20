# Inkmosphere for Linux x64

Open `./inkmosphere` in the extracted directory or launch **Inkmosphere** from
the applications menu. The window is a Rust and Iced canvas. A bundled Gleam
worker saves your strokes through private pipes. Drawing, panning, dictation
and PNG copying work offline, with no account or browser.

[First drawing](START-HERE.md) · [Chat setup](CONNECT.md) · [Platform checks](PLATFORMS.md)

## Launch and install

Keep the package together, including `runtime` and `speech`. It needs a Linux
x64 desktop with Wayland or X11, glibc, libstdc++, libtinfo 6 and zlib. The
tested build uses glibc 2.43. Build from source on older distributions.

| Command | Result |
| --- | --- |
| `./inkmosphere` | Start or resume the personal paper. A new page is blank. |
| `./inkmosphere --name "System map"` | Open or create a separate local paper by name. |
| `./inkmosphere --chat sketch.paper` | Open a specific file in an existing directory. |
| `./inkmosphere --check` | Save and reopen a temporary stroke with Gleam. |
| `./inkmosphere install` | Add a versioned copy and a launcher to your user account. Python 3.11+ is needed for setup. |

Use **Ctrl+O** to see personal papers, open one or create a new one. Type a
name and choose **Save a copy** to keep the current ink and undo history
under that name. Existing names cannot be overwritten. Names appear in the
corner and window title. An unnamed paper has neither a label nor a visible ID.
You can choose the paper while ChatGPT Desktop, Codex CLI or Claude
waits for your first send. In OpenCode use `/paper stop`, then
`/paper NAME` in the same chat.

The personal file is `$XDG_DATA_HOME/digital-paper/page.paper`, normally
`~/.local/share/digital-paper/page.paper`. Local names live in `named/`.
OpenCode journals live under `linked/` with one opaque key per chat and name.
The first time an unnamed paper is missing here, Inkmosphere copies the
matching regular page from the earlier browser package, if present. It never
seeds a diagram. Close older windows before switching. Copies are independent.
Keep the original files if you plan to switch back.

## Keyboard and pen

Press **Shift+H** or click **Shortcuts**. Use **Esc** to dismiss help.

| Action | Gesture or key |
| --- | --- |
| Draw | Pen tip or left drag |
| Pan | Hold the near button and move, or middle-drag |
| Zoom | Scroll at the pointer or pinch |
| Fit and center everything | F |
| Restore the starting view | Home |
| Erase the nearest stroke | Shift+left-click |
| Undo or redo | Ctrl+Z or Ctrl+Shift+Z |
| Share a region | R, then drag between opposite corners |
| Dictate privately | Hold V until finished |
| Talk and send | Hold the far button, or hold Shift+V and release V first |
| Send the picture and any draft | Ctrl+Enter |
| Copy just the picture or words | Ctrl+Shift+C or Ctrl+Shift+V |
| Keep a proposal | Ctrl+K |
| Cancel or withdraw | Esc |

For a Wacom One, start with the lower button mapped to middle click and
the upper button to right click. **Swap buttons** in help reverses them for
Inkmosphere only. A short tap sends nothing. Wait for **Recording** before
speaking. Press **Esc**, move the pen outside the window or release Shift
before V to cancel. Losing focus also interrupts recording.

Voice uses the bundled offline US English Vosk model. On Linux it needs
`pw-record` from PipeWire or, if unavailable, ALSA's `arecord`. Each hold
lasts at most 30 seconds. Audio stays in memory. A silent or interrupted
recording sends nothing. Check the words with **V** before a consequential
request. The browser package has separate read-aloud and phone pairing features.

## Choose the recipient

- OpenCode `/paper` links directly to that conversation until the window
  closes. `/paper stop` also disconnects.
- An `open_paper` request from ChatGPT Desktop, Codex CLI or Claude waits up to five
  minutes for one deliberate send. Afterward the window works independently.
- In a standalone window **Ctrl+Enter** copies a five-minute request. Paste it
  into a local MCP client and keep the window open. In OpenCode prefix it
  with `/ink `. **Ctrl+Shift+C** copies a PNG for any image-capable chat.
  In the separate `codex exec` mode described in [CONNECT.md](CONNECT.md),
  circled lines start a standalone request. Use handwriting for those
  instructions. To dictate, use the normal chat window.

A whole sheet includes offscreen ink. A region clips the picture at the
highlighted box. Selecting a new area clears earlier words. A blank sheet
with a voice note sends just the text. An empty selection shares nothing.
Paper names, keyboard hints and erased strokes stay out of the picture.
Esc withdraws a pending request while keeping the region. Esc again clears
the selection. New ink, a new share or copying a PNG revokes the previous
request. A chat or clipboard can retain a copy it already received.

## Review an edit

An agent can offer a new stroke within the shared area. The teal preview is
temporary. **Ctrl+K** keeps it as ink. **Esc** dismisses it without changing
the crop. **Ctrl+Z** undoes a kept stroke, even after reopening.

For motion, press **L** and circle one complete line. Write an instruction
in blue or dictate one. **Ctrl+Z** removes a note stroke. **Ctrl+Enter**
requests a preview. The agent can propose a moving right arrow or a plain
left-to-right reveal. Correct an ambiguous note and try again. Starting a
new stroke while waiting or previewing cancels the pending edit. Keep and
Undo affect the drawing. Review code changes separately in your client.

## Build from source

Use a Linux desktop with a C toolchain, Rust and Cargo, Gleam, and Erlang/OTP 27 or later. The verified build uses Rust 1.100.1, Gleam 1.19.2, and OTP 27.3.4.1. The first build downloads dependencies. From the checkout run

```sh
cargo build --locked -p digital-paper
python3 -IB scripts/package-speech.py target/debug/speech
target/debug/digital-paper
```

The speech preparation step downloads pinned Vosk assets. Skip it for drawing
only. Keep `sheet/build/erlang-shipment` with this checkout. To produce a
relocatable package with the installed OTP runtime, choose a new destination.

```sh
bash scripts/package-linux.sh target/Inkmosphere
target/Inkmosphere/inkmosphere --check
target/Inkmosphere/inkmosphere
```

For the verified ZIP, use [the Linux release command](docs/RELEASE.md#build-the-native-linux-package-alone).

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

To test the optional OpenCode plugin with Node.js 24 or later, run `node --test tests/opencode.test.mjs tests/connected.test.mjs` in the checkout. See [the connection guide](CONNECT.md) to exercise the real OpenCode transport with offline responses.

## Verify the paper end to end

Follow the [verification setup](proofs/README.md), then run `bash proofs/verify.sh` on Linux x64.
Lynx checks the compiled Gleam decisions. Hegel compares the implementations
with executable Quint models for clipped ink, motion, review, voice, and overlapping prompts.
Run [the Quint checks](quint/README.md) separately to check the models within their bounds.
Bombadil drives the newly packaged paper in an isolated Chromium profile. These checks need no agent login.
