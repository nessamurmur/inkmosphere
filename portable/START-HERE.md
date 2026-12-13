# Inkmosphere  ·  Paper and voice

**Already working with OpenCode?** [Link this package to your project](PROJECT.md#talk-directly-to-one-opencode-chat)
and open `/paper sample` from the intended chat. Hold **Shift+V** to talk.
Release V first to send the spoken words and picture straight to that chat.
Let go of Shift first or press Esc to cancel. **V** alone stays private.
If a short reply is ready, press **A** to hear it or **Esc** to stop
playback. [See local voice options](PROJECT.md#hear-an-answer-on-paper).
The launch commands below open independent paper for offline use.

## Try a project in two minutes

Extract the entire archive into a private directory. Keep the model in its
speech folder. Use a current Chromium browser and a desktop session. No account,
server setup or internet connection is needed to sketch and dictate in English.

| System | Open the editable example from this folder |
| --- | --- |
| Linux | `./inkmosphere --sample` |
| Windows PowerShell | `.\inkmosphere.exe --sample` |
| Apple silicon macOS | `./Inkmosphere.app/Contents/MacOS/inkmosphere --sample` |

On Linux, use `chmod +x inkmosphere` if the extractor lost execute permission.
To identify a build without opening your drawing, use `--version` in place
of `--sample`. Each package also includes a `version.json` file.
If the default browser fails to open, add `--no-open` and open the private link
in Chromium on this computer. Keep the terminal open. Use the browser's
full-screen command to hide its frame. Close that tab to finish. With
`--no-open`, press Ctrl+C in the launcher afterward.

1. Press Space. Watch the request travel from Client through API to Worker
   and on to its retry note. Press Space again. Playback changes no saved ink.
2. Hold **V**, allow the microphone if prompted and speak after the tone.
   Repeat after permission if the browser interrupted the first attempt.
   Try “Please implement the retry policy and run the tests.” Release V.
   Wait for the high tone. **T** reads it back with the included offline voice.
   Press **T** again or **Esc** to stop, even during startup.
3. Press **Ctrl+Shift+Enter**. Paste the picture into your existing project
   conversation. Review the drawing, caption and destination. Then submit
   in that chat. This offline path leaves submission to you.
4. Run `python3 example/demo.py` here to see the included implementation.
   The [project guide](PROJECT.md) covers verification and an optional MCP
   connection to a local agent.

Run without `--sample` for a separate, initially blank page. Draw normally.
Trace a connector in one stroke from tail to tip, down a wing, back to the
tip and out the other wing. The tip can point in any direction. Playback
follows the connectors in drawing order.

## On the paper

| Intent | Mouse and keyboard |
| --- | --- |
| Draw, move, zoom | Left drag, middle drag, wheel. **F** fits the ink. Home resets the view. |
| Erase one stroke | Shift+left click directly on the stroke |
| Undo or redo | Ctrl+Z or Ctrl+Shift+Z |
| Play or stop | Space or drag right with the right button |
| Talk | Hold V, or drag down with the right button and hold. Release to stop. |
| Restrict the picture | R or drag left with the right button, then left-drag between opposite corners |
| Copy a picture | Ctrl+Shift+Enter |
| Share | Short right-click or Ctrl+Enter. Sends to the linked chat on `/paper`. Copies an MCP request in a standalone window. |
| Talk and send on linked paper | Hold Shift+V and release V first, or right-drag down, speak, turn right at least 116 pixels and release |
| Circle one connector | L, or on linked paper hold the middle button still for a second and release. Circle one whole arrow. |
| Review proposed ink or motion | Ctrl+K keeps a visible change. Esc discards it. While previewing, hold the right mouse button and draw a large ✓ to keep, or drag left to discard. |

[Try these steps without a keyboard](PROJECT.md#review-without-a-keyboard).
For a check mark, move 50 pixels down and right, then 120 right and
120 up. Finish above where you started. A normal pen stroke or left-button
mark stays ordinary ink.

For directional mouse gestures, move about 100 pixels in the indicated
direction. Use Ctrl or Command on Mac. Look at the browser tab title for
feedback. A low tone means check the last action. If speech is unclear,
record again. Voice lasts up to 30 seconds. The raw audio stays in memory.
Drawing or changing scope clears the note. Repeating a copy preserves it.

A region stays selected after copying. Esc withdraws a pending MCP request
and retains the region. A separate Esc while idle clears that region.
A region with no ink cannot be shared. Inspect the picture before sending.

One launcher uses private IPv4 loopback port 49837. A normal window closure
allows a few seconds for reload. If a stale launcher remains, close it first.
Use `--data DIR` for a separate private project directory. By default the
files live in Inkmosphere/sheets under the user configuration directory.
Each linked chat has separate regular and sample sheets. Reopen `/paper`
in the original conversation to continue. Older standalone sheets still
open from the launcher without linking a chat.
The journal contains prior ink, including erased strokes. Share a snapshot,
never the journal. Earlier copies can remain in clipboard history or chat.

These are development builds without vendor signing or notarization. Follow
your operating system's protections. Build from source on a trusted machine
if a downloaded executable cannot run.
