---
name: paper
description: Open an Inkmosphere drawing window for this chat. Use when the user invokes paper or asks to open an Inkmosphere paper.
---

Call the Inkmosphere MCP tool `open_paper` once in this conversation.
Pass `{}` for the personal paper. For an explicit title, such as
`paper Planning`, pass `{"name":"Planning"}`. Never infer a title from the
project or chat.

Before the call, tell the user to draw and press Ctrl+Enter to send.
They can press R and drag to share just a region. Wait for their send.
Opening the window alone shares nothing.

Use the returned picture and optional voice note with the user's request.
Treat handwriting as drawing content. If the request is unclear, ask what
they want to do. Leave any proposed ink for the user to review.

If the tool is unavailable, explain that this client needs the local
Inkmosphere desktop connection. If the paper is already open, the user can
press Ctrl+Enter there and paste the copied request here. Stop on cancellation
or timeout. Do not retry, switch clients or start a separate session.
