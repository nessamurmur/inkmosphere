# Changes

## Unreleased

If another program replaces the file of an open paper, the next stroke is
refused with a request to reopen the sheet. Earlier versions kept drawing
and lost every later stroke. Renamed and deleted papers still accept
strokes until another file takes their old name. To open the file again
after a refused or failed save, choose the paper from the list or reload
the page. Before, you had to quit the app.

On the web and in the Android WebView edition, a pen stroke now stays when
the system cancels a palm touch beside it. A cancelled touch stops a voice
recording only if its own gesture started it. After the first permission
prompt on an iPhone, VoiceOver now asks for another hold instead of a
permission check. If the recorder fails to load, the next press tries
again without a page reload.

The desktop app now refuses agent replies that contain hidden or
text-reversing characters, as the portable edition already did. The same
rule turns away joined emoji, some Persian text and wide Japanese spaces.
In the Help of a linked paper, a click on **Cancel** no longer leaves an
unrelated notice.

An arrow drawn by hand now keeps its single head in shared pictures when it
points up, down, left or diagonally. Before, accepting its motion added a
second head. The desktop, the web paper, practice and shared pictures now
use one rule to decide what counts as an arrow. The desktop moves the drawn
head of these arrows along their own line. The web paper and practice also
play arrows whose head was drawn first.

The native Linux installer works again when your home folder is a symbolic
link. It installs into the real folder, as version 0.5.1 did. Links inside
the home folder are still refused.

Source builds download a damaged or incomplete dependency again. If the new
copy is wrong too, the build stops and names the file with its expected and
actual checksum. The 32-bit and Android emulator builds stop when they meet
compiler output they do not know. Another esbuild version now only prints a
warning. Preparing a release checks that each Linux package it can run
passes its own installer.

The website follows [Nessa Jane’s garden](https://blog.nessajane.tech/brand-kit/)
in light and dark themes. Try the Blood practice sheet, watch a staged
OpenCode session about a late search result, then run the
[before and after example](examples/search/README.md). The site now shows
testing limits for each platform and connection, with separate install
commands for desktop packages and Linux source checkouts.

## 0.6.0

Rewrote Inkmosphere in Blood 0.0.20. The native Linux app uses GTK 3
and an in-process journal. The desktop launchers, editor, Android paper,
OpenCode integration, practice page and shared drawing engine now use the
same Blood workspace. Kept the Digital Paper 1 format, local speech,
existing client tools and explicit review before an agent edit.

Added 24 bounded Blood models with four fair-progress checks, generated
properties, fault injection and end-to-end comparisons with the previous
implementation. Preserved the independent Quint suites and added delivery
receipts. The new checks cover interrupted recording, stale approvals,
duplicate submissions, file locking, first-save durability, upgrades and
undo after restart. Esc now withdraws an in-flight portable share even
before the browser receives the share ID. If the Android WebView renderer
stops, the binding closes the affected paper, cancels pending permission
and speech callbacks and releases the link. Android and iOS readback now
end when the voice finishes or fails. A late callback cannot stop the next
utterance.

If the portable editor cannot save a stroke it stops dictation and
keeps the existing ink on screen for recovery. A persistent notice
explains when a drawing or the editor could not open. See the
[verification guide](proofs/README.md).

The 64-bit Linux and Windows packages now target a generic CPU.
The native desktop uses a lossless indexed PNG for clipboard pictures
with up to 256 opaque colors. It keeps the original PNG path for other
images, chat attachments and mobile exports.
This build uses a new native renderer. Exported PNGs can differ at
antialiased edges. Physical tablet input, Apple device builds, real
Windows hardware and live provider conversations need independent checks.

## 0.5.1

Fixed Wacom and other tablet pens not drawing in the native Linux desktop app
on Wayland. The window now binds Wayland's tablet protocol on its existing
Wayland connection so pen tip contact, strokes, erasers, and barrel buttons
work on compositors (such as Hyprland) that do not emulate mouse clicks for
tablet tools. Also mapped Linux `BTN_TOUCH` (`0x14a`) for compositors that
forward tablet tip presses as pointer buttons, while keeping mouse input
working without duplicate strokes. X11 behavior is unchanged.

Linux tests now include an in-process Wayland test compositor that replays
scripted pen-tip, eraser, hover, barrel-button, multi-surface, and shared
Wayland-connection sequences end to end. Physical tablet hardware still needs
a hands-on check on your desktop.

## 0.5.0

Choose your client before copying the website's install prompt. The prompt
now includes the corresponding install flag and launch instructions.
If a previous prompt only linked OpenCode, run `./inkmosphere install --codex`
from the new Linux x64 package to add ChatGPT Desktop and Codex CLI.
Your existing OpenCode projects keep their links.

After restarting the client, select **Paper** with `@paper` in ChatGPT
Desktop's local Codex workspace or type `$paper` in Codex CLI. For Claude
Code, install with `--claude-code` and use `/paper`. For Claude Desktop,
install with `--claude-desktop` and ask “Open an Inkmosphere paper.”
Include a title to open a named paper. Press **Ctrl+Enter** to share.

Fixed a case where ChatGPT Desktop and Codex CLI received the drawing's
details but lost the image when passing the result to the chat.

Linux tests used isolated client profiles, simulated input and scripted
tool calls. The ChatGPT Desktop backend, Codex CLI and Claude Code returned
a selected image. Signed-out Claude Desktop read its settings and its
configured server was exercised separately. Signed-in chat and physical
pen input remain unverified.

## 0.4.0

Linux x64 now opens a native Rust canvas backed by the local Gleam journal.
A new paper starts blank. Shift+H shows the controls. Ctrl+O opens a local
paper by name or saves a named copy. F centers your drawing.

OpenCode opens a chat’s own paper with `/paper` or a named one with
`/paper NAME`. ChatGPT Desktop and Codex CLI on the same host can request
a paper for one explicit send. Use `install --codex` to connect them.
The near pen button pans, the far button records until release. Recognition
is local. The native package can be installed without compilers. Phone
pairing and spoken readback remain in the portable edition.

Linux testing used X11, nested Wayland, synthetic stylus events, PipeWire,
offline speech, two OpenCode chats with scripted replies, Codex CLI and the
Codex backend bundled in ChatGPT Desktop. A physical pen, real microphone
and signed-in model turns still need hands-on checks.

## 0.3.0

Desktop and Android now include an offline English voice, Grace from
KittenTTS 2 Nano. Press T to check a private draft or A to hear an
offered reply. On Android, tap with four fingers. Repeat to stop, even
while the voice is loading. The first playback takes a moment to start.

Linked paper can use a local speech server for agent replies, including
Kokoro on CPU and Ming on GPU. See “Use a local voice server for replies”
in `PROJECT.md`. Private drafts stay on the recording device. Android
tries installed offline voices in quality order if the model cannot run.
The iOS project prefers enhanced or premium system voices.

Use matching desktop and Android builds. Source builds now need esbuild.
The development APK requires the same signing key to upgrade in place.
Uninstalling clears local drawings.

Readback checks used Linux x64, Chromium and Android 15 emulation with
synthetic input. Physical phones, speakers and the Apple build remain
untested. Windows and macOS are cross-built. iOS ships as Xcode source.

## 0.2.0

Open the current OpenCode conversation's paper on one paired Android
device with `/paper phone` or `/paper phone sample` on Linux. Drag three
fingers down, speak, turn right and lift to send one turn. Review the
agent's ink on the phone. The linked journal stays on Linux. Launching
the Android app directly still opens its offline papers.

For a straight arrow, the agent can give `propose_ink` just the tail and
tip with `arrow=true`. The preview includes both wings. Only Keep saves it.

Use the matching desktop plugin and Android test APK. Read the pairing
instructions in `PROJECT.md` before enabling debugging. A different test
signing key prevents an in-place Android update. Uninstalling deletes
local drawings.

The paired workflow was tested on Linux x64 with an Android 15 emulator,
synthetic speech and touch, and a local model in a resumed OpenCode chat.
Physical Android hardware and wireless debugging remain untested.
Windows and macOS packages are cross-built. iOS ships as an Xcode project.

## 0.2.0-alpha.4

**Stay on the drawing for review.** When a preview appears, hold the
right mouse button and draw a large ✓ to keep it. Drag left to dismiss.
On a linked touchscreen, use three fingers together for the same marks.
Hold two fingers still for one second, lift and circle a connector to
request motion. The hold itself never shares. Ctrl+K, Esc and L still work.

- The whole check mark must belong to the same visible preview. Lost
  focus, disagreement between fingers and incomplete marks cancel review.
- Use the normal install command to upgrade an intact managed link.
  The installer checks the previous launcher without executing it.
  Other projects keep their versions. See [upgrades](INSTALL.md#upgrade-one-project).
- Linux x64 checks used real packaged applications, Chromium and OpenCode
  with synthetic input and scripted answers. Touch events were simulated.
  The native phone picture chooser still uses a separate handoff.

## 0.2.0-alpha.3

**Hear a question without leaving the drawing.** On linked OpenCode
paper, press **A** or drag up with the right mouse button to hear a
short reply. Esc stops playback. Answer by holding Shift+V and releasing
V first. Your agent can offer a question or a change for review.

- Listening never submits a prompt or changes the drawing. One share
  can receive one response. The reply expires with its share.
- An agent can use the same `scripts/install.py` entry point from a
  desktop checkout on Linux, Windows or Apple silicon. Missing Rust
  target support is reported before building. Linux x64 was tested on
  the host. Windows and macOS still need native verification.
- Playback needs a local English browser voice or, on Linux, the system
  FFmpeg with Flite. The usual chat remains available without a local voice.
- The Linux check uses OpenCode 2.5.1, synthetic speech and a scripted
  provider. It compares the actual question audio with a separate render.
  Physical speaker, mic, live provider and phone round trips remain open.

## 0.2.0-alpha.2

**Talk to your project and let your agent draw back.** From the same
OpenCode conversation, run `/paper sample`. Hold Shift+V, describe the
change and release V first. The visible turn contains your words and the
picture. Your agent can offer a new stroke or animate one circled connector.
Ctrl+K keeps a preview. Esc discards it. Ctrl+Z undoes a kept change.

- Set up one project without rewriting its settings. From a trusted Linux
  checkout, run `python3 -IB scripts/install.py --project "/path/to/project"`.
  Desktop packages include a native `install` and `unlink` command.
- Reopen the same chat to recover its own paper. Regular and sample
  drawings have separate local journals. Previous unscoped drawings
  remain available from the standalone launcher.
- Hold V alone for a private draft. Use Ctrl+Enter to share deliberately.
  After an uncertain delivery, check the original conversation before
  retrying. New ink invalidates stale proposals.
- The Linux x64 checks use OpenCode 2.5.1 in a disposable project, scripted
  responses and a synthetic mic. They exercise the terminal, SDK, actual
  worker edit and independent tests. A live provider and physical devices
  remain to be checked. Mobile uses the system picture chooser.

See `INSTALL.md` and `portable/VERIFY.md` in the matching source for setup,
the full test procedure and the limits of this preview.

## 0.2.0-alpha.1

The first packaged preview brings sketching, a spoken request and a coding
conversation together. Start with the editable **Client → API → Worker**
example. Let the invoice retry while a receipt gets through.

- Draw on a sheet with no toolbar. Pan and zoom, erase a stroke, undo and
  redo. Press Space on desktop to play hand-drawn arrows.
- Choose the whole sheet or a region. Hold V on desktop for local English
  dictation. Check the caption before sharing.
- Copy a picture for your existing chat or use the optional desktop MCP
  tools. A proposed motion on a circled line stays in preview until Keep.
- Explore the Python worker and its tests, generated properties and models.
  The source includes the community guides and offline website builder.

### Choosing a download

Extract the entire ZIP. Keep its `speech` folder with the launcher. The
desktop builds require a recent Chromium browser. Use `--version` to check
the installed build and `--sample` to open the example. The app works
locally without an agent account.

| Download suffix | What to expect |
| --- | --- |
| `Linux-x64.zip` | Best-tested path. Run `./inkmosphere --sample` in the extracted folder. |
| `Linux-ARM64.zip`, `Linux-ARMv7.zip`, `Linux-x86.zip` | Linux builds. Additional architectures tested under emulation. |
| `Windows-x64.zip`, `Windows-ARM64.zip`, `Windows-x86.zip` | Cross-built, unsigned. Run `.\inkmosphere.exe --sample` in PowerShell. Native runs remain open. |
| `macOS-ARM64.zip` | Apple silicon bundle, cross-built. Native execution, signing and notarization remain open. |
| `Android.zip` | Development-signed test APK for Android 11+. Review the signing warning below. |
| `iOS-Xcode.zip` | iOS 17+ project for Xcode. Requires an Apple build. No installable IPA is included. |
| `source.zip` | Exact source, MIT license, contributor guide, tests and site builder. |

The **x86** suffix means 32-bit. A compatible local browser is a separate
requirement. Physical microphones, pens, screen readers and mobile sharing
still need device testing. Use normal operating-system protections.

### Before upgrading

Keep a backup of your drawings. This alpha has no automatic migration from
the older native Linux journal. Android test packages use development signing
keys. A differently signed build cannot update an existing installation in
place. Uninstalling clears local drawings. Use a disposable test device or
profile and retain your original installation if it contains work you need.

A clipboard or chat can retain earlier copies. Review each image and
destination. Your client controls project permissions, model access and
provider charges. See `START-HERE.md`, `PROJECT.md` and the source's
`PLATFORMS.md` for the limits of the available builds.
