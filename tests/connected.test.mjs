import assert from "node:assert/strict"
import { randomUUID } from "node:crypto"
import { EventEmitter } from "node:events"
import { PassThrough } from "node:stream"
import { setImmediate as tick } from "node:timers/promises"
import test from "node:test"
import { connection } from "../scripts/opencode/connected.mjs"
import { connected } from "./opencode-fixture.mjs"

// Only the two pipe ends and the host are simulated here. The packaged
// SDK/browser test covers the real plugin, process, MCP and attached PNG.
function fixture() {
  const sent=[], replies=[], shares=new Map()
  const child = Object.assign(new EventEmitter(), {stdout:new PassThrough(),stdin:new PassThrough()})
  child.stdin.on("data",buf=>replies.push(JSON.parse(buf)))
  const write = data => child.stdout.write(JSON.stringify(data)+"\n")
  const ctx = {
    session:{get:async ({sessionID})=>({id:sessionID}), prompt:async msg=>{sent.push(msg)}},
    mcp:{list:async ()=>connected()},
  }
  const paper = connection(ctx, "/my app/paper", shares, ()=>true, (exe, args, {stdio})=>{
    assert.equal(exe,"/my app/paper")
    assert.deepEqual(args,["--conversation","--paper-key",args[2],"--sample"])
    assert.match(args[2],/^[a-f0-9]{64}$/)
    assert.deepEqual(stdio,["pipe","pipe","ignore"])
    queueMicrotask(()=>write({kind:"ready"}))
    return child
  })
  const run = (sessionID="bound", text="sample")=>paper.command.execute({sessionID,prompt:{text}})
  const offer = async id=>{write({kind:"offer",id});await tick()}
  const prompt = async (id, more={})=>{
    write({kind:"prompt",id,png:"iVBORw0KGgo=",voice:"a request",scope:"region",...more})
    await tick()
  }
  return {run,offer,prompt,ctx,sent,replies,shares,close:paper.close}
}

test("only an accepted offer delivers text plus one image to the initiating chat", async () => {
  const {run,offer,prompt,sent,replies,shares,close}=fixture()
  await assert.rejects(run("bound","sample --data /tmp"),/Use \/paper/)
  await run()
  await assert.rejects(run("other"),/original chat/)
  await assert.rejects(run("other","stop"),/original chat/)
  const id=randomUUID()
  await prompt(id)
  assert.deepEqual(sent,[])
  await offer(id)
  assert.deepEqual(replies,[{kind:"claim",id}])
  await prompt(id,{sessionID:"other",files:[{uri:"file:///irrelevant"}]})
  await prompt(id)
  await offer(id)
  assert.equal(sent.length,1)
  assert.equal(sent[0].sessionID,"bound")
  assert.equal(sent[0].delivery,"queue")
  assert.match(sent[0].text,/^a request\n/)
  assert.ok(sent[0].text.includes(id))
  assert.deepEqual(sent[0].files,[{name:"Inkmosphere-region.png",uri:"data:image/png;base64,iVBORw0KGgo=",source:{type:"inline"}}])
  assert.deepEqual(replies.at(-1),{kind:"queued",id})
  assert.equal(shares.get(id).sessionID,"bound")
  close()
  assert.equal(shares.size,0)
})

test("a stale, missing or stopped conversation cannot inherit another offer", async () => {
  for (const reason of ["stop","switched","offline","replaced","malformed"]) {
    const {run,offer,prompt,sent,replies,ctx,close}=fixture()
    await run()
    const id=randomUUID()
    const delayed=Promise.withResolvers()
    ctx.session.get=()=>delayed.promise
    await offer(id)
    if(reason==="stop")await run("bound","stop")
    if(reason==="replaced")await offer(randomUUID())
    delayed.resolve(reason==="offline"?undefined:{id:reason==="switched"?"other":"bound"})
    await tick()
    await prompt(id,reason==="malformed"?{png:"file:///other"}:{})
    assert.deepEqual(sent,[],reason)
    assert.ok(!replies.some(r=>r.kind==="queued"))
    close()
  }
})

test("unconfirmed delivery is reported once and never silently retried", async () => {
  const {run,offer,prompt,ctx,replies,shares,close}=fixture()
  let asked=0
  ctx.session.prompt=async ()=>{asked++;throw Error("connection lost")}
  await run()
  const id=randomUUID()
  await offer(id)
  await prompt(id)
  await prompt(id)
  assert.deepEqual(replies,[{kind:"claim",id},{kind:"uncertain",id}])
  assert.equal(asked,1)
  assert.equal(shares.size,0)
  close()
})
