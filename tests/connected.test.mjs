import assert from "node:assert/strict"
import { randomUUID } from "node:crypto"
import { setImmediate as tick } from "node:timers/promises"
import test from "node:test"
import { linkedFixture as fixture } from "./linked-fixture.mjs"

test("portable stop releases the fixed listener before another chat can open", async () => {
  const {run,child,close}=fixture()
  try {
    await run()
    await run("bound","stop")
    assert.equal(child.exitCode,0)
  } finally { close() }
})

test("phone opens only in the requesting chat and can neither pick a destination nor change it", async () => {
  for(const sample of [false,true]){
    const {run,offer,prompt,sent,close}=fixture(sample?["--phone","--sample"]:["--phone"])
    for(const bad of ["phone other","phone --sample","phone sample extra"]){
      await assert.rejects(run("bound",bad),/Use \/paper/)
    }
    await run("bound",sample?"phone sample":"phone")
    assert.deepEqual(sent,[])
    await assert.rejects(run("other","phone"),/original chat/)
    const id=randomUUID()
    await offer(id)
    await prompt(id,{sessionID:"other"})
    await prompt(id)
    assert.deepEqual(sent.map(p=>p.sessionID),["bound"])
    await run("bound","stop")
    await prompt(id)
    assert.equal(sent.length,1)
    close()
  }
})

test("only an accepted offer delivers text plus one image to the initiating chat", async () => {
  const {run,offer,prompt,sent,replies,access,close}=fixture()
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
  assert.equal(sent[0].text,"a request")
  assert.ok(!JSON.stringify(sent[0]).includes(id))
  assert.deepEqual(sent[0].files,[{name:"Inkmosphere-region.png",uri:"data:image/png;base64,iVBORw0KGgo=",source:{type:"inline"}}])
  assert.deepEqual(replies.at(-1),{kind:"queued",id})
  access(id)
  assert.throws(()=>access(id, "other"), /No matching share/)
  close()
  assert.throws(()=>access(id), /No matching share/)
})

test("a paper reference appears only on its exact turn and permitted read tool", async t => {
  let now = 0
  t.mock.method(Date, "now", () => now)
  const {run,offer,prompt,sent,context,access,close}=fixture()
  const id=randomUUID()
  await run()
  await offer(id)
  await prompt(id)
  const marker=sent[0].metadata
  const read=Object.freeze({description:"read only",input:{}})
  const user={role:"user",metadata:marker,get content(){throw Error("Do not read transcript text")}}
  function tools(messages,sessionID="bound",grant=true){
    const catalog=grant?{inkmosphere_read_sheet:read}:{}
    context({sessionID,messages,tools:catalog})
    return catalog.inkmosphere_read_sheet?.description
  }
  assert.ok(tools([user]).includes(id))
  assert.match(tools([user]),/reply_on_paper/)
  assert.equal(read.description,"read only")
  assert.equal(tools([user],"other"),"read only")
  assert.equal(tools([user,{role:"user"}]),"read only")
  assert.equal(tools([{role:"user",metadata:{inkmosphereTurn:id}}]),"read only")
  assert.equal(tools([user],"bound",false),undefined)
  assert.ok(tools([user,{role:"assistant"},{role:"tool"}]).includes(id))
  now = 300_000
  assert.equal(tools([user]),"read only")
  await offer(randomUUID())
  assert.equal(tools([user]),"read only")
  close()
  assert.equal(tools([user]),"read only")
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
  const {run,offer,prompt,ctx,replies,access,close}=fixture()
  let asked=0
  ctx.session.prompt=async ()=>{asked++;throw Error("connection lost")}
  await run()
  const id=randomUUID()
  await offer(id)
  await prompt(id)
  await prompt(id)
  assert.deepEqual(replies,[{kind:"claim",id},{kind:"uncertain",id}])
  assert.equal(asked,1)
  assert.throws(()=>access(id), /No matching share/)
  close()
})
