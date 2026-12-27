import test from "node:test"
import assert from "node:assert/strict"
import "./runtime.mjs"
import {service} from "../web/runtime.js"

let refusal
globalThis.location = {hash:"",search:""}
globalThis.window = Object.assign(new EventTarget(), {webkit:{messageHandlers:{offlineSpeech:{
  async postMessage(command) { if (command==="start") throw Error(refusal) }
}}}})
const {start,listening} = await import("../web/voice.js")

test("only a first-use prompt on iPhone asks for another hold", async () => {
  const board = service("paper_board")
  const notices = []
  let recording
  function send(event) {
    for (const task of board({event,now:1,hidden:false}).effects) {
      if (task.op==="notify") notices.push([task.text,task.warning])
      if (task.op==="record") recording = start(task.job,send)
    }
  }
  try {
    send({op:"open",events:[],seed:[],size:{x:390,y:844},
      host:{mobile:true,connected:false,phone:false,touch:true,apple:true}})
    for (const [reason,message] of [
      ["early","Hold to talk after permission"],
      ["Local English speech unavailable","Microphone unavailable. Check permission and try again"],
      ["No audio input","Microphone unavailable. Check permission and try again"],
      ["Unable to record","Microphone unavailable. Check permission and try again"],
      ["Paper is in the background","Microphone unavailable. Check permission and try again"],
      ["","Microphone unavailable. Check permission and try again"]
    ]) {
      refusal = reason
      send({op:"act",action:{op:"startVoice"},nonce:"",speaking:false})
      await recording
      assert.deepEqual(notices.at(-1),[message,true],reason)
      assert.equal(listening(),false)
    }
  } finally {
    board.close()
  }
})
