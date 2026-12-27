import assert from "node:assert/strict"
import { randomUUID } from "node:crypto"
import { EventEmitter } from "node:events"
import { cpSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { PassThrough } from "node:stream"
import { setImmediate as tick } from "node:timers/promises"
import test from "node:test"
import { fileURLToPath, pathToFileURL } from "node:url"
import { connection } from "../scripts/opencode/connected.mjs"
import { connected } from "./opencode-fixture.mjs"

const ready = child => child.stdout.write('{"kind":"ready"}\n')

function fixture(...starts) {
  const windows = []
  const paper = connection({
    session: { get: async ({ sessionID }) => ({ id: sessionID }) },
    mcp: { list: async () => connected() },
  }, "/my app/paper", { enabled: true, launch: () => {
    const child = Object.assign(new EventEmitter(), { stdin: new PassThrough(), stdout: new PassThrough() })
    const start = starts[windows.push(child) - 1]
    queueMicrotask(() => start(child))
    return child
  } })
  const run = (text = "") => paper.command.execute({ sessionID: "bound", prompt: { text } })
  return { run, windows, close: paper.close }
}

async function outcome(promise) {
  const result = { state: "waiting" }
  promise.then(() => { result.state = "opened" }, error => Object.assign(result, { state: "failed", error }))
  for (let i = 0; i < 20; i++) await tick()
  return result
}

for (const [name, start] of Object.entries({
  "the program cannot start": child => child.emit("error", Error("ENOENT")),
  "the program exits first": child => child.emit("exit", 1),
  "the program prints something else": child => child.stdout.write("Segmentation fault\n"),
  "a reply to the program cannot be written": child => {
    child.stdin.write = () => { throw Error("EPIPE") }
    child.stdout.write(`{"kind":"offer","id":"${randomUUID()}"}\n`)
  },
  "its input pipe breaks": child => child.stdin.emit("error", Error("EPIPE")),
  "its output pipe breaks": child => child.stdout.emit("error", Error("EIO")),
})) {
  test(`/paper reports a failure at once and can open again when ${name}`, async () => {
    const { run, windows, close } = fixture(start, ready)
    const first = await outcome(run())
    assert.equal(first.state, "failed")
    assert.match(first.error.message, /Could not open the paper here/)
    assert.ok(windows[0].stdin.writableEnded)
    assert.equal((await outcome(run())).state, "opened")
    assert.equal(windows.length, 2)
    close()
  })
}

test("/paper gives a silent program ten seconds before it reports a failure and can open again", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] })
  const { run, windows, close } = fixture(() => {}, ready)
  const first = await outcome(run())
  t.mock.timers.tick(9999)
  await tick()
  assert.equal(first.state, "waiting")
  assert.ok(!windows[0].stdin.writableEnded)
  t.mock.timers.tick(1)
  await tick()
  assert.equal(first.state, "failed")
  assert.ok(windows[0].stdin.writableEnded)
  assert.equal((await outcome(run())).state, "opened")
  t.mock.timers.tick(10000)
  await tick()
  assert.ok(!windows[1].stdin.writableEnded)
  close()
})

test("/paper stop reports a window that is still open after ten seconds", async t => {
  const limits = []
  const limit = new AbortController()
  t.mock.method(AbortSignal, "timeout", ms => { limits.push(ms); return limit.signal })
  const { run, windows } = fixture(ready)
  await run()
  const stopped = await outcome(run("stop"))
  assert.equal(stopped.state, "waiting")
  assert.ok(windows[0].stdin.writableEnded)
  assert.deepEqual(limits, [10000])
  limit.abort()
  await tick()
  assert.equal(stopped.state, "failed")
  assert.match(stopped.error.message, /Close the paper window before reopening it/)
})

test("an installed plugin adds /paper and its context hook", async t => {
  const root = mkdtempSync(join(tmpdir(), "Inkmosphere plugin "))
  t.after(() => rmSync(root, { recursive: true }))
  cpSync(fileURLToPath(new URL("../scripts/opencode", import.meta.url)), join(root, "opencode"), { recursive: true })
  cpSync(fileURLToPath(new URL("../target/blood/client.wasm", import.meta.url)), join(root, "opencode/client.wasm"))
  writeFileSync(join(root, "version.json"), "{}")
  const { default: plugin } = await import(pathToFileURL(join(root, "opencode/index.js")))
  const commands = [], hooks = []
  const hook = name => hooks.push(name)
  const close = await plugin.setup({
    command: { transform: edit => edit({ add: command => commands.push(command.name) }) },
    session: { hook },
    tool: { hook },
    mcp: { transform: edit => edit({ get() {}, set() {} }) },
  })
  t.after(close)
  assert.deepEqual(commands, ["paper", "ink"])
  assert.deepEqual(hooks, ["context", "execute.before"])
})
