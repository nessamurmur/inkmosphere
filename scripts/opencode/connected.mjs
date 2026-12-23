// OpenCode SDK and child pipe bindings. All decisions about sessions,
// grants, command arguments, prompts and callbacks run in client.wasm.
import { spawn } from "node:child_process"
import { randomUUID } from "node:crypto"
import { once } from "node:events"
import { existsSync, readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { createInterface } from "node:readline"
import { session } from "./abi.mjs"

const installed = existsSync(new URL("../version.json", import.meta.url))
const module = new WebAssembly.Module(readFileSync(new URL(installed
  ? "./client.wasm" : "../../target/blood/client.wasm", import.meta.url)))
const string = s => typeof s === "string" ? s : ""

export function connection(ctx, executable, {launch = spawn, enabled = false} = {}) {
  const native = existsSync(join(dirname(executable), "native.json"))
  const call = session(new WebAssembly.Instance(module).exports, "client")
  const children = new Map()
  function step(command, cause) {
    const effect = call({now:Date.now(), command})
    if (effect.kind === "error") throw Error(effect.message, {cause})
    return effect
  }
  function disconnect(key) {
    const child = children.get(key)
    children.delete(key)
    child?.stdin.end()
  }
  function configure(enabled) {
    const result = step({op:"configure", enabled, native})
    if (!enabled) for (const key of children.keys()) disconnect(key)
    return result
  }
  async function online() {
    try {
      const servers = await ctx.mcp.list()
      return Boolean(servers?.data.some(s => s.name === "inkmosphere" && s.status.status === "connected"))
    } catch { return false }
  }
  async function discover(sessionID) {
    try {
      const [chat, ready] = await Promise.all([ctx.session.get({sessionID}), online()])
      return {chat:string(chat?.id), online:ready}
    } catch { return {chat:"", online:false} }
  }
  function guard({sessionID, tool, input}) {
    step({op:"guard", session:string(sessionID), tool:string(tool), id:string(input?.share_id)})
  }
  async function paste({sessionID, prompt, delivery}) {
    const {id, ticket} = step({op:"paste", session:string(sessionID), text:string(prompt.text)})
    const {session, attempt} = step({op:"submit", id, ticket, online:await online()})
    const result = {op:"settled", id, ticket, attempt}
    try { await ctx.session.prompt({...prompt, sessionID:session, delivery}) }
    catch (cause) { return step({...result, success:false}, cause) }
    step({...result, success:true})
  }
  function context({sessionID, messages, tools}) {
    const turn = messages.findLast(m => m.role === "user")?.metadata?.inkmosphereTurn
    const read = tools.inkmosphere_read_sheet
    const result = step({op:"context", session:string(sessionID), turn:string(turn), read:Boolean(read)})
    if (result.kind === "describe") {
      tools.inkmosphere_read_sheet = {...read, description:result.prefix + read.description}
    }
  }
  async function receive(window, message) {
    const {kind, png, voice} = message
    const base = {window, id:string(message.id)}
    let effect
    if (kind === "offer" || kind === "cancel") {
      effect = step({op:kind, ...base})
    } else if (kind === "prompt") {
      const image = typeof png === "string" ? {prefix:png.slice(0,16), length:png.length} : null
      effect = step({op:"prompt", ...base, scope:string(message.scope), image,
        voice:typeof voice === "string" ? voice : null, turn:randomUUID()})
    } else return
    if (effect.kind === "check") {
      effect = step({op:"claim", ticket:effect.ticket, ...await discover(effect.session)})
    } else if (effect.kind === "post") {
      const {ticket, session, text, turn, filename} = effect
      const request = {sessionID:session, delivery:"queue", text, files:[]}
      if (filename) {
        request.metadata = {inkmosphereTurn:turn}
        request.files.push({name:filename, uri:"data:image/png;base64," + png, source:{type:"inline"}})
      }
      let success = false
      try { await ctx.session.prompt(request); success = true } catch {}
      effect = step({op:"sent", ticket, success})
    }
    if (effect.kind === "respond") {
      children.get(window)?.stdin.write(JSON.stringify(effect.receipt) + "\n")
    }
  }
  const command = {
    name:"paper",
    description:configure(enabled).description,
    async execute({sessionID, prompt}) {
      const effect = step({op:"open", session:string(sessionID), text:string(prompt.text).normalize("NFC"),
        attached:Boolean(prompt.files?.length)})
      const {window} = effect
      if (effect.kind === "close") {
        const child = children.get(window)
        // EOF asks the process to close. Exit releases its file lock and loopback listener.
        const closed = child && once(child, "exit", {signal:AbortSignal.timeout(10000)})
        disconnect(window)
        try { await closed }
        catch { throw Error("Close the paper window before reopening it.") }
        return
      }
      function end() {
        step({op:"exit", window})
        disconnect(window)
      }
      try {
        const {args, error} = step({op:"launch", window, ...await discover(effect.session)})
        const child = launch(executable, args, {stdio:["pipe","pipe","ignore"], windowsHide:true})
        children.set(window, child)
        await new Promise((resolve, reject) => {
          const lines = createInterface({input:child.stdout})
          function finish() {
            clearTimeout(timer)
            end()
            reject(Error(error))
          }
          const timer = setTimeout(finish, 10000)
          child.once("error", finish)
          child.once("exit", finish)
          child.stdin.on("error", finish)
          lines.on("error", finish)
          lines.on("line", row => {
            try {
              const message = JSON.parse(row)
              if (message.kind === "ready") {
                clearTimeout(timer)
                resolve()
              } else receive(window, message).catch(finish)
            } catch { finish() }
          })
        })
      } catch (error) {
        end()
        throw error
      }
    },
  }
  return {command, guard, paste, context, configure, close:() => { configure(false) }}
}
