import assert from "node:assert/strict"
import test from "node:test"
import {setImmediate as settle} from "node:timers/promises"
import {cases, int, pick, wasm, withDafny} from "./driver.mjs"

// Run the public page entry point. DOM, native speech, clipboard and HTTP are
// local fakes. The bindings, voice lifecycle, page and Wasm capture are real.
async function page() {
  let captures = 0, active = false, spoken = 0, copied = 0
  const waiting = [], sent = []
  function postMessage(command) {
    if (command === "start") {
      active = true
      captures++
    } else if (command === "stop") {
      active = false
      const id = captures
      return new Promise(resolve => waiting.push(ok => resolve(ok ? String(id) : "")))
    } else if (command === "cancel") active = false
    else if (command.read) spoken = Number(command.read)
    return Promise.resolve()
  }
  const win = new EventTarget()
  win.inkResources = {wasm:wasm()}
  win.webkit = {messageHandlers:{offlineSpeech:{postMessage}}}
  const canvas = Object.assign(new EventTarget(), {style:{},getContext:()=>({})})
  const doc = Object.assign(new EventTarget(), {
    body:{style:{}}, documentElement:{style:{}}, querySelector:()=>canvas, hidden:false
  })
  Object.assign(globalThis, {
    window:win,document:doc,innerWidth:800,innerHeight:600,devicePixelRatio:1,
    addEventListener:win.addEventListener.bind(win),requestAnimationFrame:()=>1,
    location:{hash:"",search:""},sessionStorage:{getItem:()=>""}
  })
  navigator.clipboard = {writeText:async () => {copied++}}
  const events = [{id:"sample",base:0,change:{kind:"draw",points:[[2,2],[45,25]]}}]
  globalThis.fetch = async (url,options) => {
    assert.equal(url,"/paper")
    const {op,picture} = JSON.parse(options.body)
    const reply = data => ({ok:true,json:async()=>data})
    if (op === "open") return reply({events,tab:"tab"})
    if (op === "share") {
      sent.push(Number(picture.voice ?? 0))
      return reply({id:"local-"+sent.length})
    }
    if (op === "withdraw") return reply({})
    if (op === "poll") return reply({expired:true})
    throw Error("Unexpected write: "+op)
  }
  const fire = (kind,data={}) => win.dispatchEvent(Object.assign(new Event(kind),data))
  const command = detail => fire("inkcommand",{detail})
  const key = key => fire("keydown",{key})
  const {listening} = await import("../../portable/web/voice.js")
  await import("../../portable/web/paper.js")
  for (let i=0; i<100 && !doc.title; i++) await settle()
  assert.match(doc.title,/^Paper ready/)
  function scopeChange() {
    key("r")
    key("Escape")
  }
  return {
    async reset() {
      command("cancel")
      scopeChange()
      for (const finish of waiting.splice(0)) finish(false)
      await settle()
      captures = copied = sent.length = 0
      assert.equal(listening(),false)
    },
    async act(action) {
      if (action === "ChangeScope") scopeChange()
      else if (action === "Blur") fire("blur")
      else if (action === "oldest" || action === "fail") waiting.shift()?.(action!=="fail")
      else if (action === "latest") waiting.pop()?.(true)
      else command(action.toLowerCase())
      await settle()
      spoken = 0
      command("read")
      assert.equal(copied,sent.length)
      return [captures, sent.length, spoken, active, !active && listening()]
    },
    sent
  }
}

test("Hegel replays recording, late completion, blur, scope changes and explicit sharing against Dafny", async () => {
  const ui = await page()
  const covered = new Set()
  await withDafny(oracle => cases(7103, async tc => {
    const actions = ["Start","Stop","Share","Cancel","Blur","ChangeScope","oldest","latest","fail"]
    const trace = ["Start", "Share", "Stop", pick(tc,actions)]
    for (let n = int(tc, 4, 19); n > 0; n--) trace.push(pick(tc,actions))
    trace.push("Share")
    const model = await oracle("voice",trace)
    await ui.reset()
    try {
      let count = 0
      for (const [i,action] of trace.entries()) {
        const result = await ui.act(action)
        assert.deepEqual(result,model[i],JSON.stringify(trace.slice(0,i+1)))
        if (result[1] > count) {
          assert.equal(action,"Share")
          assert.equal(ui.sent.at(-1),model[i][2])
          const event = result[2] ? "dictated" : "ink only"
          tc.event(event)
          covered.add(event)
          count++
        }
      }
    } finally {
      await ui.reset()
    }
  }))
  assert.deepEqual(covered,new Set(["dictated","ink only"]))
})
