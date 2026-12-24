# Inkmosphere

**A sheet of paper for you and your coding agent.** Draw with a pen or mouse,
say what you mean and send just the part of the sketch you want to discuss.
The first paper is blank. The app saves drawings locally. You choose what
to share with a chat.

[Try the whiteboard](https://nessamurmur.github.io/inkmosphere/#paper) · [Watch a search bug get fixed](https://nessamurmur.github.io/inkmosphere/#film) · [Run the two tests](examples/search/README.md)

![A smiling planet holds a flowchart while Nessa Jane’s butterfly writer circles the last box.](site/assets/garden.webp)

[Install](INSTALL.md) · [First drawing](START-HERE.md) · [Connect a chat](CONNECT.md) · [Platforms](PLATFORMS.md) · [Release notes](CHANGELOG.md) · [Contribute](CONTRIBUTING.md) · [MIT](LICENSE)

## Open the desktop app

On **Linux x64**, extract the verified Linux package. Run `./inkmosphere`
directly or use `./inkmosphere install` for an applications-menu entry.
If you have a source-only release, use the [checkout instructions](INSTALL.md#one-command-from-a-desktop-checkout)
for that version. The Linux app is written in [Blood](https://blood-lang.org/)
and draws through GTK 3. It saves each edit to a checksummed local journal.
The packaged app includes its offline voice model.

**Shift+H** shows the controls. **Ctrl+O** opens named papers, starts a
new one or saves a named copy. **F** centers all ink without changing the
drawing. Use **Shift+click** to erase, **Ctrl+Z** to undo and **Ctrl+Shift+Z**
to redo. Keep the journal private. It contains earlier revisions.

## Use your own chat

| Client | Setup in the extracted folder | In the chat |
| --- | --- | --- |
| ChatGPT Desktop | `./inkmosphere install --codex` | In a local Codex workspace, type `@paper` and select **Paper**. |
| Codex CLI | `./inkmosphere install --codex` | Enter `$paper` or `$paper Planning`. |
| Claude Code | `./inkmosphere install --claude-code` | Enter `/paper` or `/paper Planning`. |
| Claude Desktop | `./inkmosphere install --claude-desktop` | Ask “Open an Inkmosphere paper.” |
| OpenCode | `./inkmosphere install --project "/path/to/project"` | Enter `/paper` or `/paper Planning` in that project. |
| Other image-capable clients | No setup | Press **Ctrl+Shift+C** on the paper. Paste the picture. |

For a source checkout, use `python3 -IB scripts/install.py` in place of
`./inkmosphere install`. Combine the flags for the clients you use, then
restart those clients. ChatGPT Desktop and Codex CLI share one local
installation. Setup checks a temporary stroke and the tools without
opening your personal drawing or using your microphone.

1. Draw. Press **R** and drag a rectangle to limit what the agent sees.
   Otherwise a share includes all ink, even strokes beyond the window.
2. On a **Wacom One**, hold the button near the tip to pan. Hold the farther
   button until **Recording** appears, speak and release. A linked chat gets
   your words and the selected picture. An independent window copies a
   request for you to paste. Use **Shift+H → Swap buttons** if needed.
3. From the keyboard, hold **V** to dictate privately, then **Ctrl+Enter**
   to share. **Shift+V** sends on release of V. Release Shift first to
   cancel. Speech recognition runs locally in US English.
4. A reply can appear on the paper. A new stroke appears in teal for review.
   Press **Ctrl+K** to keep it, **Esc** to discard it. The agent needs
   a new share to review later edits. [What leaves the device](PRIVACY.md)

## Other builds

The [native guide](NATIVE.md) covers development, storage and testing.
The [portable edition](portable/START-HERE.md) supports other Linux
architectures, Windows and Apple silicon macOS. The separate Linux browser
package retains spoken readback and Android pairing. See the
[platform matrix](PLATFORMS.md) for mobile and hardware coverage.

## Make it yours

- [Build from source](NATIVE.md#build-from-source) with Blood 0.0.20.
  Start with `blood pkg fetch` and `blood test --engine native paper/models`
  to run the [executable models](paper/models/README.md).
- [Fork and contribute](CONTRIBUTING.md) or [run the formal models and property tests](proofs/README.md).
- [Compare the Blood rewrite with 0.5.1](proofs/RESULTS.md), including drawing accuracy and file compatibility.
- Explore [two real project exercises](proofs/opencode/CONVERSATIONS.md) and [the worker model](examples/worker/README.md).
- [Build the offline landing page](site/README.md) with the same example ink and arrow renderer.
- Read the [community guidelines](CODE_OF_CONDUCT.md) and [security policy](SECURITY.md).

Inkmosphere is available under the [MIT License](LICENSE). Retain the license and copyright notice with copies. Bundled dependencies, typefaces and speech assets have [separate notices](NOTICES.md).
