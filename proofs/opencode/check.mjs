// Run only via replay.py in its disposable home. No remote provider, port or login.
import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { createHash, randomUUID } from "node:crypto"
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { setTimeout as delay } from "node:timers/promises"
import { OpenCode } from "@opencode/sdk"

const [pkg, client, out, variant] = process.argv.slice(2)
const home = process.env.HOME
assert.equal(home, process.env.TMPDIR)
assert.equal(process.cwd(), join(home, "project"))
const location = { directory: process.cwd() }
const model = { providerID: "inktest", id: "tape" }
const tools = ["inkmosphere_propose_edit", "inkmosphere_read_ink", "inkmosphere_read_sheet"]
if (existsSync(join(pkg,"version.json"))) {
  tools.splice(1,0,"inkmosphere_propose_ink")
  tools.push("inkmosphere_reply_on_paper")
}
const sha = data => createHash("sha256").update(data).digest("hex")
const input = createInterface({ input: process.stdin })[Symbol.asyncIterator]()
const stage = async name => {
  console.log("READY", name)
  assert.equal((await input.next()).value, name)
}

// Only the response to a provider request is scripted. OpenCode runs its own
// command, session, tool hooks, permissions, MCP transport and media encoding.
const installedPlugin = variant === "connected" && process.argv[6] === "--installed"
if (installedPlugin) assert.ok(existsSync(".opencode/plugins/inkmosphere.js"))
writeFileSync("opencode.json", JSON.stringify({
  ...(installedPlugin ? {} : { plugins: [join(pkg, "opencode")] }),
  providers: {
    inktest: {
      name: "Local transport test", env: [], package: "@opencode/ai/providers/openai-compatible",
      settings: { baseURL: "https://inktest.invalid/v1" },
      models: { tape: { name: "Script", capabilities: { input: ["text", "image"], tools: true } } },
    },
  },
}), { flag: "wx" })

let current, ctx, denied
async function respond(event) {
  assert.equal(event.sessionID, current.sessionID)
  assert.equal(new URL(event.request.url).hostname, "inktest.invalid")
  assert.equal(event.kind, "primary")
  const body = await event.request.json()
  const names = body.tools.map(t => t.function.name).filter(n => n.startsWith("inkmosphere_"))
  current.requests.push({ messages: body.messages, names: names.sort() })
  if (current.outage) {
    event.response = Response.json({ error: { message: "Simulated provider outage" } }, { status: 503 })
    return
  }
  const step = current.calls.shift()
  const call = typeof step === "function" ? await step(lastTool(body.messages)) :
    step?.first ? step.first(body.messages, body.tools) : step
  if (call?.builtin) {
    assert.equal(variant,"connected")
    assert.ok(["read","edit"].includes(call.builtin))
    assert.equal(call.args.path,"worker.py")
    assert.ok(body.tools.some(t=>t.function.name===call.builtin))
  }
  const delta = call ? {
    role: "assistant",
    tool_calls: [{ index: 0, id: randomUUID(), type: "function", function: {
      name: call.builtin ?? ("inkmosphere_" + call.name), arguments: JSON.stringify(call.args),
    } }],
  } : { role: "assistant", content: current.reply ?? "End of scripted transport check." }
  const chunk = {
    id: "fixture", object: "chat.completion.chunk", created: 1, model: "tape",
    choices: [{ index: 0, delta, finish_reason: call ? "tool_calls" : "stop" }],
  }
  event.response = new Response("data: " + JSON.stringify(chunk) + "\n\ndata: [DONE]\n\n", {
    headers: { "Content-Type": "text/event-stream" },
  })
}

const host = await OpenCode.create({
  models: { fetch: false, snapshot: false }, fs: { filewatcher: false, fff: false },
  fetch: async () => { throw Error("External network disabled for this check") },
  plugins: [{ id: "offline-response", async setup(c) {
    ctx = c
    await c.session.hook("http.request", async event => {
      try { await respond(event) }
      catch (error) {
        // Keep fixture assertion failures distinct from an SDK interruption.
        if (current) current.failure = error
        throw error
      }
    })
    await c.session.hook("retry", e => { e.decision = { retry: false } })
  } }],
})

async function discover() {
  for (let i = 0; i < 100; i++) {
    const { data } = await host.mcp.list({ location })
    const registered = (await ctx?.tool.list() ?? []).map(t => t.id)
    if (data.some(s => s.name === "inkmosphere" && s.status.status === "connected") &&
        tools.every(name => registered.includes(name))) return
    await delay(150)
  }
  throw Error("OpenCode did not connect to all Inkmosphere tools")
}

function images(messages) {
  return messages.flatMap(m => Array.isArray(m.content) ? m.content : [])
    .filter(p => p.type === "image_url").map(p => {
      const prefix = "data:image/png;base64,"
      assert.ok(p.image_url.url.startsWith(prefix))
      return Buffer.from(p.image_url.url.slice(prefix.length), "base64")
    })
}

function lastTool(messages) {
  const index = messages.findLastIndex(m => m.role === "tool")
  assert.ok(index >= 0)
  const content = messages[index].content
  return { result: content.startsWith("{") ? JSON.parse(content) : content, png: images(messages.slice(index + 1)) }
}

async function run(sessionID, text, calls, command = false, script = {}) {
  current = { sessionID, calls: [...calls], requests: [], reply: script.reply }
  const prompt = { sessionID, text, delivery: "queue" }
  if (command) await host.session.command({ ...prompt, name: "ink" })
  else await host.session.prompt(prompt)
  await host.experimental.session.wait({ sessionID })
  const { requests, failure } = current
  current = undefined
  if (failure) throw failure
  assert.equal(requests.length, calls.length + 1, "Unexpected provider request count")
  for (const [role, phrase] of script.prior ?? []) {
    assert.ok(requests[0].messages.some(m => m.role === role && JSON.stringify(m.content).includes(phrase)),
      "Earlier turn missing at the provider boundary")
  }
  const available = tools.filter(t => sessionID !== denied || t !== "inkmosphere_read_ink")
  for (const request of requests) assert.deepEqual(request.names, available)
  return requests.slice(1).map(({ messages }) => lastTool(messages))
}

async function clipboard(label) {
  await stage(label)
  const text = execFileSync("xclip", ["-selection", "clipboard", "-out", "-target", "UTF8_STRING"],
    { encoding: "utf8", timeout: 5000 })
  assert.doesNotMatch(text, /datastore|Worker|Client|retry 3/)
  const share_id = text.match(/share_id=([a-f0-9-]{36})/)[1]
  return { text, args: { share_id } }
}

async function check(label, to, other, expected) {
  const { text, args } = await clipboard(label)
  const { share_id } = args
  const calls = [
    { name: "read_sheet", args }, { name: "read_ink", args },
    { name: "propose_edit", args: {
      ...args, read_id: randomUUID(), revision: expected.revision, stroke_id: 1, action: "animate_arrow_right",
    } },
  ]
  const otherBefore = await host.session.context({ sessionID: other })
  if (label === "region") {
    const before = await host.session.context({ sessionID: to })
    const server = { location, server: "inkmosphere" }
    await host.mcp.disconnect(server)
    assert.ok(!(await host.mcp.list({ location })).data
      .some(s => s.name === server.server && s.status.status === "connected"))
    current = { sessionID: to, calls: [], requests: [] }
    await assert.rejects(host.session.command({ sessionID: to, name: "ink", text }), /Check \/mcps/)
    await host.experimental.session.wait({ sessionID: to })
    assert.equal(current.requests.length, 0)
    current = undefined
    assert.deepEqual(await host.session.context({ sessionID: to }), before)
    assert.deepEqual(await host.session.context({ sessionID: other }), otherBefore)
    await host.mcp.connect(server)
    await discover()
    await assert.rejects(host.session.command({ sessionID: other, name: "ink", text }), /another chat/)
    console.log("PASS disconnected server blocked the prompt, both chats unchanged, original chat retained")

    // A connected MCP server does not imply that the model read the paper.
    // The offline fixture disables the host's provider retries.
    current = { sessionID: to, calls: [], requests: [], outage: true }
    await host.session.command({ sessionID: to, name: "ink", text, delivery: "queue" })
    await host.experimental.session.wait({ sessionID: to })
    const failed = await host.session.context({ sessionID: to })
    assert.ok(failed.some(m => m.error && JSON.stringify(m.error).includes("Simulated provider outage")))
    assert.equal(current.requests.length, 1)
    const messages = current.requests[0].messages
    assert.ok(messages.some(m => m.role === "user" && JSON.stringify(m.content).includes(share_id)))
    assert.equal(images(messages).length, 0)
    current = undefined
    assert.deepEqual(await host.session.context({ sessionID: other }), otherBefore)
    await assert.rejects(host.session.command({ sessionID: other, name: "ink", text }), /another chat/)
    console.log("PASS scripted 503 recorded in original chat, no image transferred, no prompt in the other chat")
  }
  const [sheet, ink, edit] = await run(to, text, calls, true)
  assert.deepEqual(await host.session.context({ sessionID: other }), otherBefore)
  const native = existsSync(join(pkg, "native.json")) || existsSync(join(pkg, "runtime/sheet.sh"))
  if (native) {
    assert.match(sheet.result.read_id, /^[0-9a-f-]{36}$/)
    assert.match(edit.result.error.message, /Read this exact picture first/)
  } else {
    assert.match(edit.result.error.message, /read-only/)
  }
  assert.deepEqual(sheet.result, native ? {...expected, read_id:sheet.result.read_id} : expected)
  assert.equal(sheet.png.length, 1)

  const dir = join(home, label)
  function reference(tool, flags = []) {
    const data = execFileSync(client, ["--config", "./mcporter.json", "call", "inkmosphere." + tool,
      "--no-oauth", "--args", JSON.stringify(args), "--output", "json", ...flags],
      { cwd: pkg, timeout: 25000 })
    return JSON.parse(data)
  }
  assert.deepEqual(sheet.result, reference("read_sheet", ["--save-images", dir]))
  const png = readFileSync(join(dir, readdirSync(dir).find(file => file.endsWith(".png"))))
  assert.equal(sha(sheet.png[0]), sha(png))
  assert.deepEqual(ink.result, reference("read_ink"))
  writeFileSync(join(out, label + ".png"), sheet.png[0])
  writeFileSync(join(out, label + ".json"), JSON.stringify(ink.result, null, 2) + "\n")
  console.log("PASS", label, "MCPorter parity at OpenCode provider boundary", JSON.stringify(expected), sha(png))

  await assert.rejects(host.session.command({ sessionID: other, name: "ink", text }), /another chat/)
  assert.deepEqual(await host.session.context({ sessionID: other }), otherBefore)
  // Supply the exact ID to the scripted response in the wrong session.
  for (const attempt of await run(other, "Check that foreign calls fail.", calls)) {
    assert.match(attempt.result.error.message, /No matching share/)
    assert.equal(attempt.png.length, 0)
  }
  console.log("PASS", label, "other session unchanged, duplicate command and all three foreign calls refused")
  if (label === "region") {
    await host.session.update({ sessionID: to, permissions: [
      { action: "inkmosphere_read_ink", resource: "*", effect: "deny" },
    ] })
    denied = to
    await run(to, "Check a permission denial.", [])
    console.log("PASS OpenCode omits read_ink after a session permission denies it")
  }
  await stage("withdraw-" + label)
  const [revoked] = await run(to, "Check withdrawal.", calls.slice(0, 1))
  assert.match(revoked.result.error.message, /unavailable or expired/)
  assert.equal(revoked.png.length, 0)
  console.log("PASS", label, "withdrawn share cannot be read again")
}

async function verifyHistory(sessionID, ...labels) {
  const history = await host.session.context({ sessionID })
  const files = history.flatMap(m => m.content ?? [])
    .flatMap(part => part.state?.content ?? []).filter(p => p.type === "file")
  assert.equal(files.length, labels.length)
  for (const [i, label] of labels.entries()) {
    const expected = readFileSync(join(out, label + ".png")).toString("base64")
    assert.ok(files[i].uri === "data:image/png;base64," + expected)
  }
}

async function checkRace(to, other) {
  const untouched = await host.session.context({ sessionID: other })
  const proposal = args => ({ name: "propose_edit", args })
  const seen = new Set()
  async function share(label, revision, stroke) {
    const { text, args } = await clipboard(label)
    assert.ok(!seen.has(args.share_id))
    seen.add(args.share_id)
    const calls = [{ name: "read_sheet", args }]
    if (!stroke) calls.push({ name: "read_ink", args })
    else calls.push(async ({ result }) => {
      const { read_id, ...target } = result
      assert.ok(read_id)
      assert.deepEqual(target, { scope: "line", revision, stroke_id: stroke })
      // Hold the actual turn after the read. Release only once the correction is on disk.
      const edit = proposal({ ...args, read_id, revision, stroke_id: stroke, action: "animate_arrow_right" })
      if (label === "old") await stage("correct")
      return edit
    })
    const [image, reply] = await run(to, text, calls, true)
    assert.equal(image.png.length, 1)
    writeFileSync(join(out, label + ".png"), image.png[0])
    if (!stroke) {
      const { read_id, ...region } = image.result
      assert.match(read_id, /^[0-9a-f-]{36}$/)
      assert.deepEqual(region, { scope: "region", revision, paths: 35, size: [586, 396] })
      writeFileSync(join(out, label + ".json"), JSON.stringify(reply.result, null, 2) + "\n")
    } else if (label === "old") {
      assert.match(reply.result.error.message, /unavailable or expired/)
      console.log("PASS delayed proposal rejected after the drawing changed")
    } else {
      assert.match(reply.result, /Rightward arrow preview requested/)
      console.log("PASS same chat received a fresh preview for the replacement connector")
    }
    await assert.rejects(host.session.command({ sessionID: other, name: "ink", text }), /another chat/)
  }
  await share("before", 46)
  await share("old", 46, 19)
  await share("after", 48)
  await share("fresh", 48, 47)
  await verifyHistory(to, "before", "old", "after", "fresh")
  assert.deepEqual(await host.session.context({ sessionID: other }), untouched)
  console.log("PASS all four images in order in one chat, second chat unchanged")
  await stage("reviewed")
}

// These responses are a conversation fixture. Only the installed client
// can supply its own earlier turns. No answer is pasted into the drawing.
const problems = {
  late: {
    context: "Two prompts can overlap. Preserve the original five-minute deadline and chat.",
    question: "I see the check mark before the cross. Should the second send still work if the first fails later?",
    decision: "Keep the second send in this chat. I would test both reply orders against that same deadline.",
    words: ["what happens when the first one fails", "the second one should work fix it and run the tests"],
  },
  undo: {
    context: "The desktop journal must open existing drawings without a format change.",
    question: "The stroke reached disk but the reply got lost. If you undo it before the retry, should it stay gone?",
    decision: "Keep the undo. I would reopen the file and check that replaying the first stroke leaves every byte alone.",
    words: ["what if the same message comes back twice", "just once fix it and run the tests"],
  },
}

async function dialogue(to, other, problem) {
  const untouched = await host.session.context({ sessionID: other })
  const { context, question, decision, words } = problem
  await run(to, context, [], false, { reply: "Show me the part you mean." })
  const prior = [["user", context]]
  const record = { provider: "scripted offline", context, turns: [] }
  for (const [i, label] of ["ask", "clarify"].entries()) {
    const { text, args } = await clipboard(label)
    const ink = JSON.parse(readFileSync(join(out, label + "-ink.json"), "utf8"))
    assert.ok(!text.includes(context) && !text.includes(question))
    assert.equal(ink.scope, i === 0 ? "sheet" : "region")
    const reply = i === 0 ? question : decision
    const [picture, strokes] = await run(to, text, [
      { name: "read_sheet", args }, { name: "read_ink", args },
    ], true, { prior, reply })
    assert.equal(picture.png.length, 1)
    assert.deepEqual(strokes.result, ink)
    const { voice_note, ...meta } = picture.result
    assert.equal(voice_note, words[i])
    assert.ok(text.includes(voice_note))
    assert.deepEqual(meta, { revision: ink.revision, paths: ink.strokes.length, size: ink.size, scope: ink.scope })
    writeFileSync(join(out, label + ".png"), picture.png[0])
    await assert.rejects(host.session.command({ sessionID: other, name: "ink", text }), /another chat/)
    assert.deepEqual(await host.session.context({ sessionID: other }), untouched)
    prior.push(["user", voice_note], ["assistant", reply])
    record.turns.push({ ...picture.result, reply, sha256: sha(picture.png[0]) })
    console.log("PASS", label, "in the original chat, exact ink and speech, second chat unchanged")
  }
  const pictures = ["ask", "clarify"]
  if (variant === "late") {
    const { text, args } = await clipboard("motion")
    const reply = "The second arrow is moving in preview. You decide whether to keep it."
    const [image, proposal] = await run(to, text, [
      { name: "read_sheet", args }, ({ result }) => {
        const { read_id, voice_note, ...target } = result
        assert.deepEqual(target, { scope: "line", revision: 14, stroke_id: 7 })
        assert.ok(read_id && text.includes(voice_note))
        assert.equal(voice_note, "move this arrow to the right")
        return { name: "propose_edit", args: { ...args, read_id, revision: target.revision,
          stroke_id: target.stroke_id, action: "animate_arrow_right" } }
      },
    ], true, { prior, reply })
    assert.equal(image.png.length, 1)
    assert.match(proposal.result, /Nothing was saved/)
    const { read_id, ...meta } = image.result
    writeFileSync(join(out, "motion.png"), image.png[0])
    prior.push(["user", meta.voice_note], ["assistant", reply])
    pictures.push("motion")
    record.turns.push({ ...meta, reply, sha256: sha(image.png[0]) })
    await assert.rejects(host.session.command({ sessionID: other, name: "ink", text }), /another chat/)
  }
  await verifyHistory(to, ...pictures)
  await stage("done")
  // A final, text-only request checks that the answer made it into the
  // same history. The former share IDs are already revoked.
  await run(to, "Summarize the test plan.", [], false, { prior, reply: "End of offline check." })
  assert.deepEqual(await host.session.context({ sessionID: other }), untouched)
  writeFileSync(join(out, "dialogue.json"), JSON.stringify(record, null, 2) + "\n")
  console.log("PASS earlier constraint, question and", pictures.length, "spoken turns at provider boundary, images in order")
}

async function switchPaper(first, other) {
  const a = await host.session.context({ sessionID:first })
  const b = await host.session.context({ sessionID:other })
  const command = (sessionID, text) => host.session.command({sessionID, name:"paper", text, delivery:"queue"})
  for (const [id, step] of [[first,"original"],[other,"other"],[first,"resume"],[other,"resume-other"]]) {
    await command(id, "")
    try {
      await stage(step)
    } finally {
      await command(id, "stop")
    }
    assert.deepEqual(await host.session.context({ sessionID:first }), a)
    assert.deepEqual(await host.session.context({ sessionID:other }), b)
  }
  console.log("PASS four real /paper openings in two chats. No dispatch or conversation changes.")
}

async function connected(sessionID, other) {
  const constraint = "Keep the queue in memory. No new datastore."
  const untouched = await host.session.context({ sessionID:other })
  await run(sessionID, constraint, [])
  const before = await host.session.context({ sessionID })
  const command = (sessionID, text) => host.session.command({sessionID, name:"paper", text, delivery:"queue"})
  await command(sessionID, "sample")
  try {
    await assert.rejects(command(other, "sample"), /original chat/)
    await assert.rejects(command(other, "stop"), /original chat/)
    await stage("private")
    assert.deepEqual(await host.session.context({ sessionID }), before)
    assert.deepEqual(await host.session.context({ sessionID:other }), untouched)
    console.log("PASS only the chosen chat opened paper, no prompt on open, private dictation or cancel")
    const record={provider:"offline scripted responses",constraint,turns:[]}
    async function say(label, phrase, calls=[], reply="I see Client, API and Worker. I will keep the queue in memory.") {
      let share_id, picture
      current = {sessionID, reply, calls:[{first(messages, catalog) {
        const user = messages.findLast(m=>m.role==="user")
        const content = JSON.stringify(user.content)
        assert.ok(content.includes(phrase), "Missing dictated request")
        assert.ok(!content.includes(constraint), "Copied a prior requirement into the new request")
        assert.ok(messages.some(m=>m.role==="user" && JSON.stringify(m.content).includes(constraint)))
        if(record.turns.length)assert.ok(messages.some(m=>m.role==="assistant" &&
          JSON.stringify(m.content).includes(record.turns[0].reply)),"Prior reply left the chat")
        const png=images([user])
        assert.equal(png.length,1,"Expected an inline PNG before calling any tool")
        picture=png[0]
        assert.ok(!content.includes("share_id="), "Protocol text visible in user turn")
        const read = catalog.find(tool => tool.function.name === "inkmosphere_read_sheet")
        share_id=read.function.description.match(/share_id=([a-f0-9-]{36})/)?.[1]
        assert.ok(share_id, "Missing paper binding on the read tool")
        return {name:"read_sheet",args:{share_id}}
      }},...calls.map(fn=>result=>fn(result,share_id))],requests:[]}
      await stage(label)
      for (let i=0;i<200 && !current.requests.length && !current.failure;i++) await delay(50)
      await host.experimental.session.wait({sessionID})
      const {failure,requests} = current
      current=undefined
      if(failure)throw failure
      assert.equal(requests.length,2+calls.length)
      for(const request of requests)assert.deepEqual(request.names,tools)
      const sheet=lastTool(requests[1].messages)
      assert.equal(sheet.result.voice_note,phrase)
      assert.equal(sha(sheet.png[0]),sha(picture))
      assert.deepEqual(await host.session.context({sessionID:other}),untouched)
      assert.ok((await host.session.context({sessionID})).some(m=>m.type==="assistant" &&
        JSON.stringify(m.content).includes(reply)),"Scripted reply missing from the chosen chat")
      record.turns.push({label,words:phrase,picture:label+".png",sha256:sha(picture),
        scope:sheet.result.scope,revision:sheet.result.revision,reply})
      writeFileSync(join(out,label+".png"),picture)
      console.log("PASS",label,"one user prompt with dictated text and inline PNG, equal MCP image, original constraint retained")
      return {share_id, sheet:sheet.result, last:lastTool(requests.at(-1).messages).result}
    }
    // Use the host's ordinary read and edit tools on a disposable checkout.
    // The scripted provider knows this answer. Python independently verifies
    // the exact file diff and reruns failing tests after the host's edit.
    const whole=await say("speak","please implement the retry policy and run the tests",[
      ({result})=>{
        assert.equal(result.scope,"sheet")
        assert.equal(result.paths,44)
        return {builtin:"read",args:{path:"worker.py"}}
      },
      ({result})=>{
        assert.ok(result.includes("RETRIES = 4")&&result.includes("DELAY_NS = 1_000_000_000"),"Worker read failed")
        return {builtin:"edit",args:{path:"worker.py",oldString:"RETRIES = 4\nDELAY_NS = 1_000_000_000",
          newString:"RETRIES = 3\nDELAY_NS = 2_000_000_000"}}
      }
    ], "Client sends work through the API to the Worker. I kept the in-memory queue and set three two-second retries.")
    await stage("repair")
    assert.equal(whole.sheet.paths,44)
    assert.equal(whole.sheet.scope,"sheet")
    const copied = "Read my Inkmosphere image with the inkmosphere read_sheet MCP tool (share_id="+whole.share_id+")."
    await assert.rejects(host.session.command({sessionID:other,name:"ink",text:copied}),/another chat/)
    await assert.rejects(host.session.command({sessionID,name:"ink",text:copied}),/linked sheet/)
    await verifyHistory(sessionID, "speak")
    const history = await host.session.context({sessionID})
    const userFiles = history.filter(m=>m.type==="user").flatMap(m=>m.files ?? [])
    assert.equal(userFiles.length,1)
    assert.equal(userFiles[0].mime,"image/png")
    assert.ok(userFiles[0].data===readFileSync(join(out,"speak.png")).toString("base64"))
    console.log("PASS same chat retained the user attachment and the independent MCP response")
    const server = {location, server:"inkmosphere"}
    await host.mcp.disconnect(server)
    await stage("offline")
    assert.deepEqual(await host.session.context({sessionID}),history)
    assert.deepEqual(await host.session.context({sessionID:other}),untouched)
    await host.mcp.connect(server)
    await discover()
    const question="After three retries, should the worker send the failure back to the API?"
    const retry = await say("retry",whole.sheet.voice_note,[
      ({result},share_id)=>({name:"reply_on_paper",args:{share_id,
        revision:result.revision,read_id:result.read_id,text:question}})
    ],question)
    assert.match(retry.last,/offered for listening/)
    writeFileSync(join(out,"question.txt"),question)
    await stage("listen")
    assert.notEqual(retry.share_id,whole.share_id)
    assert.ok(readFileSync(join(out,"speak.png")).equals(readFileSync(join(out,"retry.png"))))
    await verifyHistory(sessionID,"speak","retry")
    console.log("PASS unavailable MCP sent nothing. A deliberate retry used the same picture and request with a fresh ID")
    const words = "show me the way back to the worker"
    const points = [[217,294],[194,290],[178,283],[165,269],[161,251],[165,238],[175,228],
      [190,222],[217,219],[332,217],[356,211],[372,201],[382,182],[384,154],[371,170],[384,154],[396,172]]
    async function draw(label, extra=[]) {
      let read_id,revision
      const turn=await say(label,words,[
        ({result},share_id)=>{
          assert.equal(result.scope,"region")
          assert.deepEqual(result.size,[588,430])
          assert.equal(result.paths,34+extra.length)
          read_id=result.read_id
          revision=result.revision
          return {name:"read_ink",args:{share_id}}
        },
        ({result},share_id)=>{
          assert.deepEqual(result.strokes.map(s=>s.id),[...Array.from({length:34},(_,i)=>i+11),...extra])
          assert.deepEqual(Object.keys(result).sort(),["revision","scope","size","strokes"])
          assert.equal(result.revision,revision)
          return {name:"propose_ink",args:{share_id,read_id,revision,points}}
        }
      ],"I sketched a return arrow. You can review it on the paper.")
      assert.match(turn.last,/Nothing was saved/)
      return turn
    }
    const first=await draw("draw")
    await stage("discard")
    const regionChat=await host.session.context({sessionID})
    await host.mcp.disconnect(server)
    await stage("region-offline")
    assert.deepEqual(await host.session.context({sessionID}),regionChat)
    assert.deepEqual(await host.session.context({sessionID:other}),untouched)
    await host.mcp.connect(server)
    await discover()
    const second=await draw("again")
    assert.notEqual(first.share_id,second.share_id)
    assert.ok(readFileSync(join(out,"draw.png")).equals(readFileSync(join(out,"again.png"))))
    console.log("PASS two deliberate region requests omitted the Client and its outgoing arrow, identical picture after discard")
    await stage("keep")
    const late=await say("stale",words,[async ({result},share_id)=>{
      assert.equal(result.scope,"region")
      assert.equal(result.revision,46)
      await stage("correct")
      return {name:"propose_ink",args:{share_id,read_id:result.read_id,revision:result.revision,points}}
    }],"The drawing changed. Please send the new selection if you still want the arrow.")
    assert.match(late.last.error.message,/unavailable|expired|changed/)
    const fresh=await draw("fresh",[47])
    assert.equal(fresh.sheet.revision,47)
    assert.notEqual(fresh.share_id,late.share_id)
    assert.ok(!readFileSync(join(out,"fresh.png")).equals(readFileSync(join(out,"stale.png"))))
    await stage("restore")
    console.log("PASS a correction between read and reply blocked stale ink. The same chat received the corrected region")
    const motion=await say("line","move this arrow to the right",[
      ({result},share_id)=>{
        assert.equal(result.scope,"line")
        assert.equal(result.stroke_id,18)
        return {name:"propose_edit",args:{share_id,read_id:result.read_id,revision:result.revision,
          stroke_id:result.stroke_id,action:"animate_arrow_right"}}
      }
    ],"Only the circled connector is moving in preview.")
    assert.match(motion.last,/Nothing was saved/)
    const labels=["speak","retry","draw","again","stale","fresh","line"]
    await verifyHistory(sessionID,...labels)
    const all=(await host.session.context({sessionID})).filter(m=>m.type==="user")
    assert.equal(all.length,1+labels.length)
    for(const [i,label] of labels.entries()){
      assert.equal(all[i+1].files.length,1)
      assert.equal(all[i+1].text,record.turns[i].words)
      assert.ok(all[i+1].files[0].data===readFileSync(join(out,label+".png")).toString("base64"))
    }
    console.log("PASS all inline attachments in the chosen chat byte-match the MCP images in order")
    writeFileSync(join(out,"exchange.json"),JSON.stringify(record,null,2)+"\n")
    await stage("finish")
  } finally {
    await command(sessionID,"stop")
  }
}

try {
  await discover()
  const a = await host.session.create({ location, model, title: "Transport A" })
  const b = await host.session.create({ location, model, title: "Transport B" })
  assert.notEqual(a.id, b.id)
  console.log("PASS OpenCode discovered",tools.length,"tools and opened two isolated test records")
  if (variant === "connected") {
    if (process.argv.includes("--switch")) await switchPaper(a.id,b.id)
    else await connected(a.id,b.id)
  } else if (Object.hasOwn(problems, variant)) {
    await dialogue(a.id, b.id, problems[variant])
  } else if (variant === "race") {
    await checkRace(a.id, b.id)
  } else if (variant === "portable") {
    await check("whole", a.id, b.id, {
      scope: "sheet", revision: 44, paths: 44, size: [933, 390],
      voice_note: "please implement the retry policy and run the tests",
    })
    await check("region", b.id, a.id, { scope: "region", revision: 44, paths: 9, size: [246, 140] })
  } else if (variant === "distant") {
    await check("whole", a.id, b.id, { scope: "sheet", revision: 54, paths: 54, size: [3463, 390] })
    await check("region", b.id, a.id, { scope: "region", revision: 54, paths: 36, size: [614, 410] })
  } else {
    await check("whole", a.id, b.id, { scope: "sheet", revision: 47, paths: 47, size: [933, 390] })
    await check("region", b.id, a.id, { scope: "region", revision: 47, paths: 9, size: [246, 140] })
  }
  if (variant !== "connected" && variant !== "race" && !Object.hasOwn(problems, variant)) {
    await verifyHistory(a.id, "whole")
    await verifyHistory(b.id, "region")
    console.log("PASS each disposable history contains only the image explicitly sent there")
  }
} finally {
  await host.close()
  await input.return()
  process.stdin.unref()
}
