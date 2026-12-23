import { fileURLToPath } from "node:url"
import { existsSync } from "node:fs"
import { connection } from "./connected.mjs"

const executable = fileURLToPath(new URL("../inkmosphere", import.meta.url))

export default {
  id: "inkmosphere",
  async setup(ctx) {
    const paper = connection(ctx, executable)
    const linked = existsSync(new URL("../version.json", import.meta.url))
    if (linked) await ctx.session.hook("context", paper.context)
    await ctx.tool.hook("execute.before", paper.guard)
    await ctx.mcp.transform(editor => {
      // Respect an existing definition, including a deliberately disabled one.
      const enabled = !editor.get("inkmosphere")
      paper.configure(enabled)
      if (enabled) editor.set("inkmosphere", {type:"local", command:[executable, "mcp"], codemode:false})
    })
    await ctx.command.transform(editor => {
      if (linked) editor.add(paper.command)
      editor.add({name:"ink", description:"Paste one Inkmosphere request into this chat", execute:paper.paste})
    })
    return paper.close
  },
}
