import assert from "node:assert/strict"
import test from "node:test"
import { randomUUID } from "node:crypto"
import { fileURLToPath } from "node:url"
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
  for (const tool of [read, "inkmosphere_read_ink", "inkmosphere_propose_edit"]) {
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

test("a late failure cannot revoke a confirmed retry in the same chat", async () => {
  const earlier = Promise.withResolvers()
  const submitted = Promise.withResolvers()
  let n = 0
  const { paste, use } = await setup(() => {
    if (++n === 1) {
      submitted.resolve()
      return earlier.promise
    }
  })
  const id = randomUUID()
  const first = paste("A", request(id))
  await submitted.promise
  await paste("A", request(id))
  earlier.reject(new Error("delayed failure"))
  await assert.rejects(first, /Check this chat before retrying/)
  use("A", id)
  assert.throws(() => use("B", id), /No matching share/)
  assert.equal(n, 2)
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
