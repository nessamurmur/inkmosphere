# Inkmosphere · first drawing on native Linux

Open a terminal in the extracted **Inkmosphere** folder on a Linux desktop.
Keep the folder together. Leave the terminal open for feedback.

```sh
./inkmosphere --sample
```

You can draw, erase, reopen and copy this diagram without logging in. Left-drag
to draw, Shift+click a stroke to erase it, Ctrl+Z to undo. Middle-drag pans.
Scroll zooms. **F** fits the ink. Close and run the command again to resume.
For your own page, run `./inkmosphere --chat`. It starts blank and saves separately.

## Bring the drawing into the conversation you already have

1. For the whole drawing leave it as is. For just the Client box, press **R**
   and drag from above its upper left to below its lower right. The terminal
   confirms the region. The paper stays clear.
2. Press **Ctrl+Shift+C**. Check the terminal says **Copied PNG** with the
   scope you meant. Switch to your existing image-capable coding chat, paste
   and check the attachment before submitting. That chat supplies the context.
3. For the whole example ask “How does this flow fit our earlier constraints?
   Ask me about anything unclear before making changes.” For a real change,
   say what to edit and which tests to run.

**Already connected via [MCP](CONNECT.md)?** For structured ink or a canvas
preview, press **Ctrl+Enter** or right-click the paper once. Start the shortcut
with the paper focused. If you switched windows, release the keys first. Paste the
request into your chosen Codex chat. In OpenCode with the bundled plugin,
type `/ink` and a space first. Add your question and submit. Leave the paper
open. Copying a request delivers nothing on its own. It expires in five minutes.

**No reply or tool unavailable?** Check the same chat first. Keep your
selection. Press **Ctrl+Shift+C** for a PNG, or **Ctrl+Enter** for a fresh
MCP request. Check the terminal before pasting. A failed copy can leave an
old clipboard item. Esc withdraws a live request. When idle, Esc clears
the region, so skip Esc when retrying.

[Paper gestures and review](NATIVE.md) · [Connecting a local agent](CONNECT.md)
