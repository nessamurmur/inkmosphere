# Your first paper

Open **Inkmosphere** from the Linux applications menu or run `./inkmosphere`
in the extracted package. Draw with the pen tip or left mouse button.
Ink saves locally as you go. **Shift+H** shows the controls. Click the
small **Shortcuts** hint to open the same guide with a pen.

- **F** centers all your ink. **Home** restores the starting view.
- **Ctrl+O** opens a paper by name. A new name starts blank. Choose
  **Save a copy** to give the current drawing a name and keep the original.
- **Shift+click** erases one stroke. **Ctrl+Z** undoes. **Ctrl+Shift+Z** redoes.

## Use a Wacom One

Hold the button **near the tip** and move the pen to pan. Hold the **far
button** until you see **Recording**, speak, then release. A linked
window sends your words with the drawing. A standalone window copies
a request for you to paste. **Esc** cancels before release.

Inkmosphere accepts the two Linux stylus buttons and their middle and right
mouse equivalents. If they are reversed, use **Shift+H → Swap buttons**.
The app remembers that choice. If the driver sends keyboard shortcuts,
assign middle click near the tip and right click farther away.

## Bring a drawing into chat

| Where you start | How to share |
| --- | --- |
| ChatGPT Desktop | In a local Codex workspace, type `@paper` and select **Paper**. |
| Codex CLI | Enter `$paper` or `$paper Design`. |
| Claude Code | Enter `/paper` or `/paper Design`. |
| Claude Desktop | Ask “Open an Inkmosphere paper.” |
| An OpenCode project with the plugin | Enter `/paper` or `/paper Design` in the chat. |
| Any image-capable chat | **Ctrl+Shift+C** copies a PNG. Paste it in your chat. |

Press **R** and drag a box to limit the picture. Otherwise the whole drawing,
including offscreen ink, is in scope. Hold **V** to draft a voice note
privately. **Ctrl+Enter** shares it. **Ctrl+Shift+V** copies just the words.

To install this package for your user, run `./inkmosphere install`.
Add `--codex` for ChatGPT Desktop and Codex CLI, `--claude-code` for Claude
Code, `--claude-desktop` for Claude Desktop or `--project "/path/to/project"`
for one OpenCode project. Combine the flags you need. Restart your client.

[Connection and recovery](CONNECT.md) · [Native app guide](NATIVE.md)
