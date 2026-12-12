// Offline provider for portable/tests/terminal.py only. It scripts the response
// at the provider boundary. OpenCode routes every command, user turn and tool.
import { appendFileSync, existsSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { tmpdir } from "node:os"
import { randomUUID } from "node:crypto"

export default {
  id: "paper-terminal-check",
  async setup(ctx) {
    const dir = ctx.location.directory
    if (dir !== join(tmpdir(), "project") || !existsSync(join(dir, ".offline-test"))) return
    const record = label => appendFileSync(join(dir, "events"), label + "\n")
    let chat, id, state = "open", metadata, png
    const phrase = "show me the way back to the worker"
    const constraint = "keep the queue in memory"
    record("installed")
    await ctx.session.hook("retry", event => { event.decision = { retry:false } })
    await ctx.session.hook("http.request", async event => {
      event.response = new Response("Outside this test", { status:418 })
      if (new URL(event.request.url).hostname !== "inktest.invalid" || event.model.providerID !== "inktest") {
        return record("unexpected provider refused")
      }
      function respond(text, tool, args) {
        const delta = tool ? { role:"assistant", tool_calls:[{
          index:0, id:randomUUID(), type:"function",
          function:{name:"inkmosphere_" + tool, arguments:JSON.stringify(args)},
        }] } : {role:"assistant", content:text}
        const chunk = {
          id:"test", object:"chat.completion.chunk", created:1, model:"tape",
          choices:[{index:0, delta, finish_reason:tool ? "tool_calls" : "stop"}],
        }
        event.response = new Response("data: " + JSON.stringify(chunk) + "\n\ndata: [DONE]\n\n", {
          headers:{"Content-Type":"text/event-stream"},
        })
      }
      if (event.kind !== "primary") return respond("Offline application test")
      const {messages, tools} = await event.request.clone().json()
      if (!tools.some(t => t.function.name === "inkmosphere_propose_ink")) return record("missing tools")
      if (!messages.some(m => m.role === "user" && m.content === constraint)) return record("missing constraint")
      if (state === "open") {
        chat = event.sessionID
        state = "picture"
        respond("I will keep the queue in memory. This is an offline scripted check.")
        return record("ready")
      }
      if (event.sessionID !== chat) return record("wrong session")
      const picture = content => content?.find?.(p => p.type === "image_url")?.image_url.url
      const latest = messages.findLastIndex(m => m.role === "tool")
      if (state === "picture") {
        const user = messages.findLast(m => m.role === "user")
        const text = JSON.stringify(user.content)
        png = picture(user.content)
        const read = tools.find(t => t.function.name === "inkmosphere_read_sheet")
        id = read?.function.description.match(/share_id=([a-f0-9-]{36})/)?.[1]
        if (!id || !png?.startsWith("data:image/png;base64,") || !text.includes(phrase) ||
            text.includes(constraint) || text.includes("share_id=")) {
          return record("missing linked prompt")
        }
        state = "sheet"
        respond(null, "read_sheet", {share_id:id})
        return record("spoken words and picture")
      }
      if (latest < 0) return record("no tool result")
      const result = messages[latest].content
      if (state === "sheet") {
        if (!messages.slice(latest+1).some(m => picture(m.content) === png)) return record("image mismatch")
        metadata = JSON.parse(result)
        if (metadata.revision !== 44 || metadata.scope !== "sheet" ||
            metadata.paths !== 44 || !metadata.read_id || metadata.voice_note !== phrase) return record("wrong sheet")
        writeFileSync(join(dir,"picture.png"), Buffer.from(png.split(",")[1],"base64"), {flag:"wx"})
        state = "ink"
        respond(null, "read_ink", {share_id:id})
        return record("MCP image matched")
      }
      if (state === "ink") {
        const ink = JSON.parse(result)
        if (ink.strokes?.length !== 44 || ink.revision !== metadata.revision) return record("bad ink")
        state = "preview"
        respond(null, "propose_ink", {share_id:id, read_id:metadata.read_id, revision:metadata.revision,
          points:[[582,291],[548,283],[529,264],[523,235],[532,214],[558,195],[609,189],[675,189],
                  [704,183],[727,169],[740,149],[740,123],[724,140],[740,123],[754,140]]})
        return record("ink matched")
      }
      if (state !== "preview" || !result.includes("Nothing was saved")) return record("unexpected reply")
      state = "done"
      respond("I proposed a return arrow. The queue stays in memory. Review the teal line on the sheet.")
      record("proposal returned")
    })
  },
}
