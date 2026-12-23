import { spawn } from "node:child_process"
import { createHash, randomUUID } from "node:crypto"
import { once } from "node:events"
import { existsSync } from "node:fs"
import { dirname, join } from "node:path"
import { createInterface } from "node:readline"

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

// A picture is an inline attachment in a real user turn. No prompt parser,
// synthetic agent turn, session search, transcript copy or model override.
function turn(sessionID, { id, png, voice, scope }, native) {
  if (!uuid.test(id) || typeof voice !== "string" || voice.length > 8192) {
    throw Error("Invalid paper capture")
  }
  if (native && scope === "voice" && png === "" && voice.trim()) {
    return { sessionID, delivery: "queue", text: voice.trim(), files: [] }
  }
  if (!["sheet","region","line"].includes(scope) || typeof png !== "string" ||
      !png.startsWith("iVBORw0KGgo") || png.length > 24 * 1024 * 1024) {
    throw Error("Invalid paper capture")
  }
  const request = voice.trim() || "Discuss this drawing with me before making changes."
  return {
    sessionID, delivery: "queue", text: request,
    metadata: { inkmosphereTurn: randomUUID() },
    files: [{ name: "Inkmosphere-" + scope + ".png", uri: "data:image/png;base64," + png, source: { type: "inline" } }],
  }
}

// One launcher per explicit command. The session comes from the command context
// and cannot be supplied, switched or overridden by the page or the recording.
export function connection(ctx, executable, shares, configured, launch = spawn) {
  const native = existsSync(join(dirname(executable), "native.json")) || existsSync(join(dirname(executable), "runtime", "sheet.sh"))
  let active
  // Keep the visible user turn in the user's own words. Only the model's
  // read_sheet description for that exact turn gets the temporary reference.
  // Inspect roles and our own marker only. No history lookup or text parsing.
  function context({sessionID, messages, tools}) {
    if (!active || active.sessionID !== sessionID || !configured()) return
    const id = active.current
    const entry = shares.get(id)
    if (!entry?.direct || !entry.submission || entry.sessionID !== sessionID || entry.expires <= Date.now()) return
    const marker = messages.findLast(m => m.role === "user")?.metadata?.inkmosphereTurn
    const read = tools.inkmosphere_read_sheet
    if (!read || !marker || marker !== entry.turn) return
    const note = entry.scope === "line"
      ? "For requested motion, read this line first and propose_edit on that line."
      : "For requested ink, read this picture and read_ink before using propose_ink."
    tools.inkmosphere_read_sheet = {...read, description:
      "Attached Inkmosphere " + entry.scope + " (share_id=" + id + "). " + note +
      " The user reviews canvas proposals. If no paper edit is needed, use reply_on_paper after reading to offer a short answer or ask one specific question. Answer in chat too. " + read.description}
  }
  function stop(link = active) {
    if (!link || link !== active) return
    active = undefined
    if (link.current) shares.delete(link.current)
    link.child?.stdin.end()
  }
  async function available(sessionID) {
    const [chat, servers] = await Promise.all([ctx.session.get({sessionID}), ctx.mcp.list()])
    return chat?.id === sessionID && configured() &&
      servers?.data.some(s => s.name === "inkmosphere" && s.status.status === "connected")
  }
  async function receive(link, message) {
    const { id, kind } = message
    if (active !== link || !uuid.test(id)) return
    const reply = kind => {
      if (active === link && link.current === id) link.child.stdin.write(JSON.stringify({id,kind}) + "\n")
    }
    if (kind === "cancel" && link.current === id) {
      shares.delete(id)
      link.current = undefined
      link.claimed = false
      return
    }
    if (kind === "offer") {
      if (link.current === id || shares.has(id)) return
      if (link.current) shares.delete(link.current)
      link.current = id
      link.claimed = false
      const ready = await available(link.sessionID).catch(() => false)
      if (active !== link || link.current !== id) return
      link.claimed = ready
      reply(ready ? "claim" : "unavailable")
      return
    }
    if (kind !== "prompt" || link.current !== id || !link.claimed) return
    link.claimed = false
    let prompt
    try { prompt = turn(link.sessionID, message, native) }
    catch { reply("unavailable"); return }
    if (!configured() || shares.has(id)) { reply("unavailable"); return }
    const entry = { sessionID: link.sessionID, expires: Date.now() + 300_000, submission: Symbol(),
      direct: true, turn: prompt.metadata?.inkmosphereTurn, scope: message.scope }
    if (prompt.files.length) shares.set(id, entry)
    try {
      await ctx.session.prompt(prompt)
      reply("queued")
    } catch {
      if (shares.get(id) === entry) shares.delete(id)
      // A failed acknowledgement does not prove that the provider saw nothing.
      reply("uncertain")
    }
  }
  const command = {
    name: "paper",
    description: native
      ? "Open this chat’s paper. Add a name to open a separate paper. /paper stop disconnects."
      : "Open this chat’s paper. /paper phone opens paired Android. /paper stop disconnects.",
    async execute({ sessionID, prompt }) {
      const mode = prompt.text.trim().normalize("NFC")
      const phone = mode === "phone" || mode === "phone sample"
      if (native && phone) throw Error("Phone pairing requires the portable edition. Use /paper to open the desktop app.")
      if (native && mode === "sample") throw Error("The desktop app opens your paper directly. Use /paper or /paper My sketch.")
      const invalid = native
        ? [...mode].length > 80 || /[\p{Cc}\p{Zl}\p{Zp}]/u.test(mode)
        : !phone && !["", "sample", "stop"].includes(mode)
      if (!sessionID || invalid || prompt.files?.length) {
        throw Error(native
          ? "Use /paper, /paper followed by a name of up to 80 characters, or /paper stop in the intended chat."
          : "Use /paper, /paper phone or /paper stop in the intended chat.")
      }
      if (active && active.sessionID !== sessionID) throw Error("Close the paper in its original chat first.")
      if (mode === "stop") {
        // The native window releases its journal lock after it receives EOF.
        const closed = native && active?.child && once(active.child, "exit", { signal: AbortSignal.timeout(10000) })
        stop()
        try { await closed }
        catch { throw Error("Close the paper window before reopening it.") }
        return
      }
      if (active) throw Error("A paper is open here. Close it or run /paper stop before reopening.")
      const link = { sessionID }
      active = link
      try {
        if (!await available(sessionID) || active !== link) throw Error("Check this chat and /mcps before opening paper.")
        // The local launcher needs a stable journal key, never the chat ID.
        const key = createHash("sha256").update("inkmosphere/opencode/paper/v1\0").update(sessionID)
        if (native && mode) key.update("\0").update(mode)
        const args = ["--conversation", "--paper-key", key.digest("hex")]
        if (native && mode) args.push("--name", mode)
        if (phone) args.push("--phone")
        if (!native && mode.endsWith("sample")) args.push("--sample")
        const child = link.child = launch(executable, args, { stdio: ["pipe", "pipe", "ignore"], windowsHide: true })
        await new Promise((resolve, reject) => {
          const lines = createInterface({input: child.stdout})
          function end() {
            clearTimeout(timer)
            stop(link)
            reject(Error(phone
              ? "Close other paper. On Linux, check adb devices for one authorized phone with the matching APK, then retry here."
              : "Could not open the paper here. Close any other paper and try /paper in this chat."))
          }
          const timer = setTimeout(end, 10000)
          child.once("error", end)
          child.once("exit", end)
          child.stdin.on("error", end)
          lines.on("error", end)
          lines.on("line", row => {
            try {
              const message = JSON.parse(row)
              if (message.kind === "ready") {
                clearTimeout(timer)
                resolve()
              } else receive(link, message).catch(end)
            } catch { end() }
          })
        })
      } catch (e) {
        stop(link)
        throw e
      }
    },
  }
  return { command, context, close: () => stop() }
}
