import "./runtime.mjs"
import {bind} from "../web/input.js"

let release
export function surface(connected=false,admit=true,shown=()=>null) {
  release?.()
  const canvas = new EventTarget()
  globalThis.window = new EventTarget()
  globalThis.document = Object.assign(new EventTarget(), {
    body:{style:{}}, documentElement:{style:{}}, hidden:false
  })
  canvas.style = {}
  canvas.setPointerCapture = () => {}
  const calls = []
  release = bind(canvas, new Proxy({}, {get:(_,method) => arg => {
    calls.push(method==="stopVoice" && arg ? "talkToChat" : method)
    return admit
  }}),connected,shown)
  function fire(target, name, data) {
    const event = Object.assign(new Event(name, {cancelable:true}), data)
    target.dispatchEvent(event)
    return event.defaultPrevented
  }
  const touch = (type, id, [x,y]=[0,0]) => fire(canvas, "pointer"+type, {
    pointerType:"touch", pointerId:id, button:0, clientX:50+75*id+x, clientY:240+y
  })
  const signal = (name, detail) => fire(window, name, {detail})
  const chord = (end, order, after=()=>{}) => {
    const caught = end.map((_,i)=>touch("down",i))
    end.forEach((point,i)=>touch("move",i,point))
    after()
    for (const i of order) touch("up",i,end[i])
    return caught
  }
  function key(type,key,opts={}) {
    return fire(window,"key"+type,{key,...opts})
  }
  return {calls, signal, chord, touch, canvas, key}
}
