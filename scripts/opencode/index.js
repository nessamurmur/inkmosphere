import { fileURLToPath } from "node:url"

const executable = fileURLToPath(new URL("../inkmosphere", import.meta.url))
const copiedRequest = /^Read my Inkmosphere image [^()\n]*\(share_id=([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})\)\./
const tools = new Set(["inkmosphere_read_sheet", "inkmosphere_read_ink", "inkmosphere_propose_edit"])

export default {
  id: "inkmosphere",
  async setup(ctx) {
    // A binding only narrows access. The paper process still checks every read.
    const shares = new Map()
    let configured = false
    function owner(id) {
      const now = Date.now()
      for (const [key, entry] of shares) {
        if (entry.expires <= now) shares.delete(key)
      }
      return shares.get(id)?.sessionID
    }

    await ctx.tool.hook("execute.before", ({ tool, sessionID, input }) => {
      if (!tools.has(tool)) return
      if (!configured || !sessionID || owner(input?.share_id) !== sessionID) {
        throw new Error("No matching share in this chat. Use /ink here with a fresh Inkmosphere request.")
      }
    })

    await ctx.mcp.transform(editor => {
      // Respect an existing definition, including a deliberately disabled one.
      configured = !editor.get("inkmosphere")
      if (!configured) {
        shares.clear()
        return
      }
      editor.set("inkmosphere", { type: "local", command: [executable, "mcp"], codemode: false })
    })

    await ctx.command.transform(editor => {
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
          const current = owner(id)
          if (current && current !== sessionID) {
            throw new Error("That share belongs to another chat. Right-click the paper for a new request.")
          }
          // Bind before the first await. A queued prompt must never switch chats.
          if (!current) shares.set(id, { sessionID, expires: Date.now() + 300_000 })
          await ctx.session.prompt({ ...prompt, sessionID, delivery })
        },
      })
    })
    return () => shares.clear()
  },
}
