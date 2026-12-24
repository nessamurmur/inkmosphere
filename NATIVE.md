# Inkmosphere for Linux x64

Open `./inkmosphere` in the extracted directory or launch **Inkmosphere** from
the applications menu. Blood handles pen input, draws on a GTK 3 canvas
and saves each edit in the app process. Drawing, panning, dictation
and PNG copying work offline, with no account or browser.

[First drawing](START-HERE.md) · [Chat setup](CONNECT.md) · [Platform checks](PLATFORMS.md)

## Launch and install

Keep the package together, including `speech` and `opencode`. It needs a Linux
x64 desktop with Wayland or X11, GTK 3, GDK, Cairo, Pango, GLib, GIO and
glibc. The speech library also uses libstdc++. Build from source if the
binary requires a newer system library than your distribution provides.

| Command | Result |
| --- | --- |
| `./inkmosphere` | Start or resume the personal paper. A new page is blank. |
| `./inkmosphere --name "System map"` | Open or create a separate local paper by name. |
| `./inkmosphere --chat sketch.paper` | Open a specific file in an existing directory. |
| `./inkmosphere --check` | Save and reopen a temporary stroke in a private directory. |
| `./inkmosphere install` | Add a versioned copy and a launcher to your user account. |

Use **Ctrl+O** to see personal papers, open one or create a new one.
Use the arrow keys and **Enter** to open a listed paper. Typing or pasting
a title clears the highlight. Choose **Save a copy** or press **Ctrl+Enter**
with a new name to keep the current ink and undo history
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

Use Linux x64, [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20),
Clang 16 or newer and GTK 3. The compiler and its standard library must
match [workspace.blood](workspace.blood). The Linux compiler distribution
requires an x86-64-v3 processor. Clang 19 and Python 3.12 were used here.
On Debian or Ubuntu install the GTK 3 development package or the matching
runtime libraries. The build script can locate versioned libraries with
`ldconfig`. Put `blood` and `clang` on PATH. To reproduce the tested
Linux package, put `ld.lld-19` there too. We used Debian Clang and
LLD 19.1.7. Linking with GNU ld produces a different executable.
The packages select a generic CPU for the app so it can also run on
older x64 processors.

```sh
bash scripts/build.sh
target/blood/inkmosphere --check
target/blood/inkmosphere
```

The first build fetches the locked Blood packages. Append
`target/blood/inkmosphere --dev` to the build command for a development build.
To enable dictation, run
`python3 -IB scripts/package-speech.py target/blood/speech`.
It verifies the Vosk library and English model before extraction.

For a relocatable folder, use Clang 19 and LLD 19 for the OpenCode
WebAssembly client. Clang 18 rejects the `getelementptr nuw` instruction
Blood emits for Wasm32. On Ubuntu 24.04, install `clang-19` and `lld-19`,
then put `/usr/lib/llvm-19/bin` first on PATH so both `clang` and
`wasm-ld` use that version. Choose a new destination. The installer, journal
and offline speech decoder are entry points in the same native binary.

```sh
bash scripts/package-linux.sh target/Inkmosphere
target/Inkmosphere/inkmosphere --check
target/Inkmosphere/inkmosphere install --dry-run
```

## Run the checks

```sh
blood pkg fetch
blood check
blood test --engine native --timeout 300
blood lint
python3 -IB scripts/test_install.py
```

The [models](paper/models/README.md) cover retries, undo branches, stylus
and finger input, preview approval, voice and chat delivery. The journal
suite injects write and sync failures and simulated power loss. An
acknowledged change must survive a restart. After a write failure, reopen
the file before resuming work.

## Verify the paper end to end

Follow the [verification guide](proofs/README.md) and run
`bash proofs/verify.sh`. Xvfb drives the packaged GTK app in a private home.
Tests check cropped pictures, clipboard ownership, a real MCP subprocess,
late requests, journal recovery after a forced stop and local Vosk speech
recognition using synthetic audio. The standalone Codex test runs a local
test double. [Connection checks](CONNECT.md) describe the separate live
path. The portable browser tests launch their own isolated Chromium profiles.
