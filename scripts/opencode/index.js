import { fileURLToPath } from "node:url"
import { existsSync } from "node:fs"
import { connection } from "./connected.mjs"

const executable = fileURLToPath(new URL("../inkmosphere", import.meta.url))
const copiedRequest = /^Read my Inkmosphere image [^()\n]*\(share_id=([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})\)\./
const tools = new Set(["inkmosphere_read_sheet", "inkmosphere_read_ink", "inkmosphere_propose_edit", "inkmosphere_propose_ink", "inkmosphere_reply_on_paper"])

export default {
  id: "inkmosphere",
  async setup(ctx) {
    // A binding only narrows access. The paper process still checks every read.
    const shares = new Map()
    let configured = false
    const paper = connection(ctx, executable, shares, () => configured)
    const linked = existsSync(new URL("../version.json", import.meta.url))
    if (linked) await ctx.session.hook("context", paper.context)
    function binding(id) {
      const now = Date.now()
      for (const [key, entry] of shares) {
        if (entry.expires <= now) shares.delete(key)
      }
      return shares.get(id)
    }

    await ctx.tool.hook("execute.before", ({ tool, sessionID, input }) => {
      if (!tools.has(tool)) return
      const entry = binding(input?.share_id)
      if (!configured || !entry?.submission || entry.sessionID !== sessionID) {
        throw new Error("No matching share in this chat. Use /ink here with a fresh Inkmosphere request.")
      }
    })

    await ctx.mcp.transform(editor => {
      // Respect an existing definition, including a deliberately disabled one.
      configured = !editor.get("inkmosphere")
      if (!configured) {
        paper.close()
        shares.clear()
        return
      }
      editor.set("inkmosphere", { type: "local", command: [executable, "mcp"], codemode: false })
    })

    await ctx.command.transform(editor => {
      // The original native edition has no connected launcher.
      if (linked) editor.add(paper.command)
      editor.add({
        name: "ink",
        description: "Paste one Inkmosphere request into this chat",
        async execute({ sessionID, prompt, delivery }) {
          if (!configured) {
            throw new Error("Check /mcps. Use the Inkmosphere plugin without a separate inkmosphere server entry.")
          }
          const text = prompt.text.trim()
          const id = copiedRequest.exec(text)?.[1]
          if (!sessionID || !id || text.indexOf("share_id=") !== text.lastIndexOf("share_id=")) {
            throw new Error("After /ink paste one request copied by right-clicking the paper.")
          }
          const entry = binding(id) ?? { sessionID, expires: Date.now() + 300_000, submission: null }
          if (entry.sessionID !== sessionID) {
            throw new Error("That share belongs to another chat. Right-click the paper for a new request.")
          }
          if (entry.direct) throw new Error("This turn came from the linked sheet. Retry there.")
          // Reserve before awaiting discovery. Only open the tools for an actual submission.
          shares.set(id, entry)
          const servers = await ctx.mcp.list().catch(() => undefined)
          if (!servers?.data.some(s => s.name === "inkmosphere" && s.status.status === "connected")) {
            throw new Error("No prompt submitted. Check /mcps and retry /ink in this chat, or paste a PNG from Ctrl+Shift+C.")
          }
          if (binding(id) !== entry) {
            throw new Error("No prompt submitted. Copy a fresh request from the paper.")
          }
          // An older failed prompt must not close a later submission's tools.
          const attempt = Symbol()
          entry.submission = attempt
          try {
            await ctx.session.prompt({ ...prompt, sessionID, delivery })
          } catch (cause) {
            if (entry.submission === attempt) entry.submission = null
            throw new Error("OpenCode could not confirm submission. Check this chat before retrying /ink here.", { cause })
          }
        },
      })
    })
    return () => { configured = false; paper.close(); shares.clear() }
  },
}
