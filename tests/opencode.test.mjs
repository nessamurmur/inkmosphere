import assert from "node:assert/strict"
import test from "node:test"
import { randomUUID } from "node:crypto"
import { EventEmitter } from "node:events"
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { PassThrough } from "node:stream"
import { setImmediate as tick } from "node:timers/promises"
import { fileURLToPath } from "node:url"
import { connection } from "../scripts/opencode/connected.mjs"
import {setup, request, connected, read} from "./opencode-fixture.mjs"

test("registers the local executable as a single argument and stays idle", async () => {
  const { command, sent, server, use } = await setup()
  assert.equal(command.name, "ink")
  assert.deepEqual(server, {
    type: "local",
    command: [fileURLToPath(new URL("../scripts/inkmosphere", import.meta.url)), "mcp"],
    codemode: false,
  })
  assert.throws(() => use("A", randomUUID()), /No matching share/)
  use("B", undefined, "other_read_sheet")
  assert.deepEqual(sent, [])
})

test("does not replace a preconfigured or disabled server", async () => {
  const { paste, server, sent } = await setup(undefined, { disabled: true })
  assert.equal(server, undefined)
  await assert.rejects(paste("A", request(randomUUID())), /separate inkmosphere server/)
  assert.deepEqual(sent, [])
})

test("rejects ambiguous, missing, malformed and unaddressed requests before sending", async () => {
  const { sent, paste } = await setup()
  const one = request(randomUUID())
  for (const text of ["", "latest", request("../sheet"), one + one, "quoted " + one]) {
    await assert.rejects(paste("A", text), /paste one request/)
  }
  await assert.rejects(paste(undefined, one), /paste one request/)
  assert.deepEqual(sent, [])
})

test("preserves delivery, attachments and the user's question in the chosen chat", async () => {
  const { command, close, sent, use, paste } = await setup()
  const id = randomUUID()
  const prompt = { text: request(id) + "\nWhat changed?", files: [{ uri: "file:///example" }] }
  await command.execute({ sessionID: "A", prompt, delivery: "steer" })
  await assert.rejects(paste("B", request(id)), /another chat/)
  assert.deepEqual(sent, [{ ...prompt, sessionID: "A", delivery: "steer" }])
  for (const tool of [read, "inkmosphere_read_ink", "inkmosphere_propose_edit", "inkmosphere_propose_ink", "inkmosphere_reply_on_paper"]) {
    use("A", id, tool)
    for (const other of ["B", "", undefined]) {
      assert.throws(() => use(other, id, tool), /No matching share/)
    }
    assert.throws(() => use("A", randomUUID(), tool), /No matching share/)
  }
  close()
  assert.throws(() => use("A", id), /No matching share/)
})

test("a delayed or failed prompt cannot let a second chat claim a share", async () => {
  const { promise, reject } = Promise.withResolvers()
  let count = 0
  const { paste, use } = await setup(() => ++count === 1 ? promise : undefined)
  const id = randomUUID()
  const inFlight = paste("A", request(id))
  await assert.rejects(paste("B", request(id)), /another chat/)
  reject(new Error("interrupted"))
  await assert.rejects(inFlight, error =>
    /Check this chat before retrying/.test(error.message) && error.cause?.message === "interrupted")
  assert.throws(() => use("A", id), /No matching share/)
  await assert.rejects(paste("B", request(id)), /another chat/)
  await paste("A", request(id))
  use("A", id)
  assert.equal(count, 2)
})

test("overlapping sends preserve the latest result, original chat and deadline", async t => {
  let now = 0
  t.mock.method(Date, "now", () => now)
  for (const order of [[1,0], [0,1]]) for (const retryOK of [true, false]) {
    now = 0
    const pending = []
    const {paste, use, close} = await setup(() => {
      const reply = Promise.withResolvers()
      pending.push(reply)
      return reply.promise
    })
    const id = randomUUID()
    const outcomes = []
    for (const at of [0, 299_000]) {
      now = at
      outcomes.push(paste("A", request(id)).then(() => true, () => false))
      await new Promise(resolve => setImmediate(resolve))
      assert.equal(pending.length, outcomes.length)
    }
    for (const i of order) {
      const ok = i === 1 ? retryOK : !retryOK
      if (ok) pending[i].resolve()
      else pending[i].reject(new Error("interrupted"))
      assert.equal(await outcomes[i], ok)
      await assert.rejects(paste("B", request(id)), /another chat/)
      assert.throws(() => use("B", id), /No matching share/)
    }
    now = 299_999
    if (retryOK) assert.doesNotThrow(() => use("A", id), "earlier failure revoked the retry")
    else assert.throws(() => use("A", id), /No matching share/)
    now++
    assert.throws(() => use("A", id), /No matching share/)
    close()
  }
})

test("a missing or disconnected server submits nothing and reserves the retry for the same chat", async () => {
  let status
  const { paste, sent, use } = await setup(undefined, undefined, () => status())
  const id = randomUUID()
  for (status of [
    () => ({ data: [{ name: "other", status: { status: "connected" } }] }),
    () => ({ data: [{ name: "inkmosphere", status: { status: "disabled" } }] }),
    async () => { throw Error("Discovery offline") },
  ]) {
    await assert.rejects(paste("A", request(id)), /Check \/mcps/)
    await assert.rejects(paste("B", request(id)), /another chat/)
    assert.throws(() => use("A", id), /No matching share/)
    assert.deepEqual(sent, [])
  }
  status = connected
  await paste("A", request(id))
  use("A", id)
  assert.deepEqual(sent.map(s => s.sessionID), ["A"])
})

test("closing the plugin while checking the connection never submits a stale prompt", async () => {
  const { promise, resolve } = Promise.withResolvers()
  const { paste, sent, close } = await setup(undefined, undefined, () => promise)
  const id = randomUUID()
  const pending = paste("A", request(id))
  await assert.rejects(paste("B", request(id)), /another chat/)
  close()
  resolve(connected())
  await assert.rejects(pending, /fresh request/)
  assert.deepEqual(sent, [])
})

test("a retry cannot extend a binding past five minutes", async t => {
  t.mock.timers.enable({ apis: ["Date"] })
  const { paste, use } = await setup()
  const id = randomUUID()
  await paste("A", request(id))
  t.mock.timers.tick(299_999)
  await paste("A", request(id))
  use("A", id)
  t.mock.timers.tick(1)
  assert.throws(() => use("A", id), /No matching share/)
})

function native(t) {
  const root = mkdtempSync(join(tmpdir(), "Inkmosphere test "))
  t.after(() => rmSync(root, { recursive: true }))
  mkdirSync(join(root, "runtime"))
  writeFileSync(join(root, "runtime/sheet.sh"), "")
  writeFileSync(join(root, "version.json"), "{}")
  const launches = [], sent = [], replies = []
  let child
  const write = message => child.stdout.write(JSON.stringify(message) + "\n")
  const ctx = {
    session: { get: async ({ sessionID }) => ({ id: sessionID }), prompt: async msg => sent.push(msg) },
    mcp: { list: async () => connected() },
  }
  const paper = connection(ctx, join(root, "inkmosphere"), new Map(), () => true, (_, args) => {
    assert.ok(!child || child.exitCode === 0, "The prior window still holds the journal lock")
    launches.push(args)
    child = Object.assign(new EventEmitter(), { stdin: new PassThrough(), stdout: new PassThrough() })
    child.stdin.on("data", buf => replies.push(JSON.parse(buf)))
    const window = child
    window.stdin.once("finish", async () => {
      await tick()
      window.exitCode = 0
      window.emit("exit")
    })
    queueMicrotask(() => write({ kind: "ready" }))
    return child
  })
  t.after(paper.close)
  const run = (text = "", sessionID = "bound") => paper.command.execute({ sessionID, prompt: { text } })
  return { paper, run, launches, write, ctx, replies, sent }
}

test("native /paper keeps the original unnamed journal and isolates names by chat", async t => {
  const { paper, run, launches, sent } = native(t)
  assert.doesNotMatch(paper.command.description, /sample|phone/)
  await assert.rejects(run("sample"), /Use \/paper/)
  for (const phone of ["phone", "phone sample"]) await assert.rejects(run(phone), /portable edition/)
  for (const name of ["a\nb", "x".repeat(81)]) {
    await assert.rejects(run(name), /Use \/paper/)
  }
  assert.equal(launches.length, 0)
  const open = async (name, chat) => {
    await run(name, chat)
    await run("stop", chat)
    return launches.at(-1)
  }
  const args = await open()
  assert.deepEqual(args, ["--conversation", "--paper-key",
    "0ad9d6520338cb7275fac3039900542f2783ad0fc71d2a82b0dd842aba2d1fd7"])
  const named = await open(" Café sketches ")
  assert.match(named[2], /^[0-9a-f]{64}$/)
  assert.deepEqual(named, ["--conversation", "--paper-key", named[2], "--name", "Café sketches"])
  assert.deepEqual(named, await open("Cafe\u0301 sketches"))
  assert.notEqual(named[2], args[2])
  assert.notEqual(named[2], (await open("Café sketches", "other"))[2])
  assert.notEqual(named[2], (await open("Other sketches"))[2])
  assert.deepEqual(sent, [])
})

test("native cancellation revokes a claim in flight and keeps names out of the chat", async t => {
  const { paper, run, write, ctx, replies, sent } = native(t)
  await run("Private label")
  const delay = Promise.withResolvers()
  ctx.session.get = () => delay.promise
  const stale = randomUUID(), id = randomUUID()
  const prompt = { kind: "prompt", png: "iVBORw0KGgo=", scope: "region", voice: "a request" }
  write({ kind: "offer", id: stale })
  write({ kind: "cancel", id: stale })
  delay.resolve({ id: "bound" })
  await tick()
  assert.deepEqual(replies, [])
  write({ ...prompt, id: stale })
  write({ kind: "offer", id })
  await tick()
  write({ kind: "cancel", id: stale })
  write({ ...prompt, id })
  await tick()
  assert.deepEqual(replies, [{ kind: "claim", id }, { kind: "queued", id }])
  assert.equal(sent.length, 1)
  assert.equal(sent[0].text, prompt.voice)
  assert.doesNotMatch(JSON.stringify(sent[0]), /Private label/)
  const description = () => {
    const tools = { [read]: { description: "Read the drawing" } }
    paper.context({ sessionID: "bound", messages: [{ role: "user", metadata: sent[0].metadata }], tools })
    return tools[read].description
  }
  assert.ok(description().includes(id))
  assert.match(description(), /reply_on_paper/)
  write({ kind: "cancel", id })
  await tick()
  assert.equal(description(), "Read the drawing")
})

test("a deliberate voice-only send on a blank paper attaches no stale image", async t => {
  const {paper,run,write,sent,replies} = native(t)
  await run()
  for (const [voice,png] of [["", ""], ["hello", "old picture"], ["hello", ""]]) {
    const id = randomUUID()
    write({kind:"offer",id})
    await tick()
    write({kind:"prompt",scope:"voice",id,png,voice})
    await tick()
  }
  assert.equal(sent.length,1)
  assert.equal(sent[0].text,"hello")
  assert.deepEqual(sent[0].files,[])
  assert.equal(replies.at(-1).kind,"queued")
  const tools={inkmosphere_read_sheet:{description:"Read the picture"}}
  paper.context({sessionID:"bound",messages:[{role:"user",metadata:sent[0].metadata}],tools})
  assert.equal(tools.inkmosphere_read_sheet.description,"Read the picture")
})
