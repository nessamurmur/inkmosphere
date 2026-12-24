# What leaves the paper

Drawing and transcription run locally. **Copying a picture creates
another copy.** Review its contents, the selected chat and its retention policy
before submitting. Inkmosphere does not need your coding client's transcript
or credentials.

## Native Linux desktop

An unnamed paper shows no ID. Local paper names become filenames in your
data directory. Names and controls stay out of snapshots. A name entered
in chat is visible to that chat. ChatGPT, Codex and Claude open the same
local paper when given the same name. A named OpenCode
paper uses a hash of its name and the chat key. A first launch can copy
your corresponding earlier journal. The original remains in place.

The app holds an exclusive lock on the open journal. Local speech decoding
runs in a child process. Speech samples and responses travel through pipes.
A chat can request a window through the opt-in `open_paper` tool. It
receives nothing until you share. That request ends on one send, client
cancellation, window close or timeout. In OpenCode, `/paper` stays linked
to its opening chat. Ctrl+Enter or releasing a deliberate far-button or
Shift+V hold sends only the selected drawing and any final transcript.
On a blank sheet it sends only your words. An empty selection shares nothing.
With no linked recipient, the app prepares the clipboard for you to paste.

The near button moves the view. A short tap on the voice button sends
nothing. Esc or loss of focus interrupts recording. V alone keeps the note
private. Copying a PNG excludes the transcript. You may copy the words
separately. Sharing with MCP makes a private snapshot available for up to
five minutes to a local client with the share ID. Esc, a new share or edits
withdraw access. Responses cannot save an edit. Only Ctrl+K keeps a preview.

## What to protect

| Data | What happens | What you can do |
| --- | --- | --- |
| Drawing | A local journal includes old revisions and erased strokes so Undo works after reopening. The example and blank paper use separate histories. | Use a private directory. Share a snapshot. A journal or backup can reveal deleted ink. |
| Voice | The desktop and Android paths use a local English model. The iOS design requires supported on-device speech. Raw microphone audio is handled in memory. A transcript can appear in a shared image and in an MCP request. | Record after choosing a region. Check the caption. Cancel or replace an inaccurate note before sharing. Avoid sensitive speech even on a cropped page. |
| Picture | Whole-sheet capture includes ink outside the viewport. A rectangular region clips the shared drawing at its edges. | Zooming is independent of selection. Press **R** and drag a region before dictating. Paste into a draft to inspect it. |
| Clipboard and chooser | Your operating system, sync software or chosen app can keep a copy after the original is gone. | Use a trusted destination. Check whether your clipboard syncs between devices. |
| Desktop page link | The launcher uses a local loopback address and a random key. The address can appear in the terminal or browser history. | Keep the entire URL private. Close the window and stop the launcher on shared machines. |
| Agent work | The client controls models, tools, permissions and any retained copies. | Review the proposed action, the diff and the tests in that client. |

## Optional Android pairing

`/paper phone` and `/paper phone sample` use one authorized Android Debug
Bridge (ADB) device. ADB gives the host broad access to your device.
Use a trusted development computer and phone. Turn off debugging when done.

The Linux launcher opens a private socket and gives the app a single-use
ticket through the Android shell. After pairing it removes the temporary
forwarding rule. The app has no Internet permission. Android WebView
uses microphone and audio settings permissions for local recording.
The app gets no OpenCode password, chat ID or chat history.

The phone opens the Linux sheet for that conversation. The host saves
**all linked strokes**, including edits outside a selection. The agent
gets only an explicitly sent snapshot and any transcript. Dragging three
fingers down and then right sends after transcription. Lifting after the
downward drag alone makes a private note. A three-finger swipe up sends
the snapshot and any draft. Opening the app from its icon keeps the
standalone phone journal separate and uses the system chooser.

## Portable OpenCode connection

**On linked paper opened with `/paper`**, releasing V first in **Shift+V**
or turning right after a right-button downward recording sends the local
transcript and a PNG directly to the chosen OpenCode chat. A short
right-click or Ctrl+Enter also sends. The provider can retain the text
and image, including the speech caption. Use **V** alone to dictate a
private draft. Raw audio and the conversation history stay on their own
sides of the link.

Esc asks the launcher to withdraw the request, even while the browser is
waiting for a share ID. When the launcher receives the withdrawal, it
rejects later claims and delayed submissions for that request. It cannot
recall data already sent to a client. If the connection drops, check the
original conversation before sending anything again.

The visible turn contains the words you dictated and one PNG. With no
words, the app asks to discuss the drawing first. The plugin marks the turn
with a random value in OpenCode message metadata. It checks the latest user
turn's marker in the [OpenCode context hook](https://opencode.ai/docs/build/plugins/server).
Only the matching turn in the linked chat gets the temporary share ID on
the model's read tool. The plugin does not copy message text or add tools
the client withheld. Tool requests can still contain temporary identifiers.

A short answer comes from a tool call by the linked agent. The host
stores it in memory for the current share, without writing it to the drawing
or exposing it in the title. Polling returns a readiness flag. When you
ask to listen, desktop and Android use the bundled English voice or an
installed offline voice. The iOS project uses system voices. Reading a
private draft stays on the recording device.

If you [configure a voice server](portable/PROJECT.md#use-a-local-voice-server-for-replies),
the host sends the current agent reply to that service only when you ask
to listen. The service receives the text and your voice settings. It gets
no image, journal, private draft, microphone audio or chat ID. The launcher
connects directly to a numeric address on the same computer. It ignores
proxy settings and redirects. The service controls its own logging and
network access. Choose one you trust to process text locally. On paired
Android, the resulting audio returns over the existing private link.
People nearby can hear playback. The coding client may retain the tool
call and chat reply.

Linked drawings use a local subdirectory for each conversation, keyed by a
hash of its OpenCode session ID. This separates ordinary use across chats.
Anyone with local file access can still read the journals. The launcher
receives the hash. The browser and image do not need the chat ID. Removing
the project link leaves saved sheets on disk. Standalone and earlier
unscoped journals remain available through the standalone launcher.

**In a standalone window Ctrl+Enter** prepares a request for a local Model Context Protocol (MCP)
receiver. It can include a dictated instruction and a short-lived identifier.
Treat it like the drawing. A local client holding that ID can read the active
snapshot and cropped ink. Standard MCP alone cannot verify the conversation
identity. Paste it only into the intended chat. The OpenCode adapter additionally
binds a pasted request to one chat within the running plugin.

A single snapshot remains available for at most five minutes. Withdrawing it,
editing the paper or creating another copy invalidates the old request. Press
**Esc** once to withdraw a pending request and retain the scope. Check the tab
title before clearing a selection. Withdrawal cannot recall a copy that has
already reached a recipient.

An agent can propose a supported motion for a circled stroke. On a linked
sheet it can also offer one new stroke inside the shared image. You decide
whether to keep it. Control access to project files through your coding client.
See the [project instructions](portable/PROJECT.md) and
[security reporting guide](SECURITY.md).

## While testing

The landing page's practice sheet keeps strokes in memory and has no microphone
or agent connection. Reopening the page clears that practice drawing. The full
app saves your ordinary ink. Building from source can download dependencies and
speech assets. Keep development logs, test recordings, journals and crash
artifacts private. Use invented examples for public reports.
