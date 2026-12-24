import assert from "node:assert/strict"
import { EventEmitter } from "node:events"
import { PassThrough } from "node:stream"
import { setImmediate as tick } from "node:timers/promises"
import { connection } from "../scripts/opencode/connected.mjs"
import { connected } from "./opencode-fixture.mjs"

// Only the two pipe ends and the host are simulated here. The packaged
// SDK/browser test covers the real plugin, process, MCP and attached PNG.
export function linkedFixture(flags=["--sample"]) {
  const sent=[], replies=[]
  const child = Object.assign(new EventEmitter(), {stdout:new PassThrough(),stdin:new PassThrough()})
  child.stdin.on("data",buf=>replies.push(JSON.parse(buf)))
  child.stdin.once("finish",async ()=>{
    await tick()
    child.exitCode = 0
    child.emit("exit",0)
  })
  const write = data => child.stdout.write(JSON.stringify(data)+"\n")
  const ctx = {
    session:{get:async ({sessionID})=>({id:sessionID}), prompt:async msg=>{sent.push(msg)}},
    mcp:{list:async ()=>connected()},
  }
  const paper = connection(ctx, "/my app/paper", {enabled:true,launch:(exe, args, {stdio})=>{
    assert.equal(exe,"/my app/paper")
    assert.deepEqual(args,["--conversation","--paper-key",args[2],...flags])
    assert.match(args[2],/^[a-f0-9]{64}$/)
    assert.deepEqual(stdio,["pipe","pipe","ignore"])
    queueMicrotask(()=>write({kind:"ready"}))
    return child
  }})
  const run = (sessionID="bound", text="sample")=>paper.command.execute({sessionID,prompt:{text}})
  const offer = async id=>{write({kind:"offer",id});await tick()}
  const prompt = async (id, more={})=>{
    write({kind:"prompt",id,png:"iVBORw0KGgo=",voice:"a request",scope:"region",...more})
    await tick()
  }
  const access = (id, sessionID="bound") => paper.guard({sessionID,tool:"inkmosphere_read_sheet",input:{share_id:id}})
  return {run,offer,prompt,ctx,sent,replies,access,child,context:paper.context,close:paper.close}
}
