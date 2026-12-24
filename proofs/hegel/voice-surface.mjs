import assert from "node:assert/strict"
import {setImmediate as settle} from "node:timers/promises"
import {wasm} from "./driver.mjs"

// Run the public page entry point. DOM, native speech, clipboard and HTTP are
// local fakes. The bindings, voice lifecycle, page and Wasm capture are real.
export async function page(connected=false) {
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
  const status = {isConnected:true, remove(){this.isConnected=false}}
  const doc = Object.assign(new EventTarget(), {
    body:{style:{},append(node){assert.equal(node,status); node.isConnected=true}},
    documentElement:{style:{}}, querySelector:()=>canvas, hidden:false,
    getElementById(id){return id === "paper-status" && status.isConnected ? status : null}
  })
  // Wasm compilation may span arbitrarily many event-loop turns. Observe
  // the actual first title so a startup error also fails immediately.
  const opened = Promise.withResolvers()
  Object.defineProperty(doc,"title",{
    get(){ return this.caption },
    set(value){ this.caption=value; opened.resolve(value) }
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
    if (op === "open") return reply({events,tab:"tab",connected})
    if (op === (connected?"ask":"share")) {
      assert.ok(picture.png.startsWith("iVBOR"))
      assert.equal(picture.ink.revision,1)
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
  const deadline = setTimeout(()=>opened.reject(Error("Paper startup timed out")),10000)
  try {
    assert.match(await opened.promise,/^Paper ready/)
    assert.equal(status.isConnected,false,"startup notice still covers the paper")
  } finally {
    clearTimeout(deadline)
  }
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
      else if (action === "Talk") {
        fire("keydown",{key:"Shift",shiftKey:true})
        fire("keydown",{key:"V",shiftKey:true})
        fire("keyup",{key:"V",shiftKey:true})
        fire("keyup",{key:"Shift",shiftKey:false})
      }
      else if (action === "Blur") fire("blur")
      else if (action === "oldest" || action === "fail") waiting.shift()?.(action!=="fail")
      else if (action === "latest") waiting.pop()?.(true)
      else command(action.toLowerCase())
      await settle()
      spoken = 0
      command("read")
      assert.equal(copied,connected?0:sent.length)
      assert.equal(status.isConnected,false,"a voice callback replaced the paper")
      return [captures, sent.length, spoken, active, !active && listening()]
    },
    sent
  }
}
