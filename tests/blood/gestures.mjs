// Compare what the DOM would actually do, including capture, default
// prevention, cancellation, action order, coordinates and chord timing.
import assert from "node:assert/strict"
import {resolve} from "node:path"
import {pathToFileURL} from "node:url"
import "../../portable/tests/runtime.mjs"
import {bind} from "../../portable/tests/bind.mjs"

const original = (await import(pathToFileURL(resolve(process.argv[2],"portable/web/input.js")))).bind
let clock = 0, seed = 0x68617368, count = 0
const next = n => {
  seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5
  return (seed >>> 0) % n
}
const pick = a => a[next(a.length)]
Object.defineProperty(performance, "now", {value:() => clock})
function trace() {
  let now = 0, events = []
  const send = (type,data={},delay=0) => events.push({type,data,at:now+=delay})
  const modifier = () => pick([{}, {}, {}, {shiftKey:true}, {ctrlKey:true}, {altKey:true}, {metaKey:true}])
  const key = (type, key, mods={}) => send("key"+type,{key,...mods})
  const command = () => send("inkcommand",{detail:pick(["share","read","keep","dismiss","start","stop","play","cancel"])})
  const interrupt = () => {
    switch (next(8)) {
      case 0: send("blur"); break
      case 1: send("visibilitychange",{hidden:true}); send("visibilitychange",{hidden:false}); break
      case 2: send("preview",{visible:next(2)}); break
      case 3: send("pointercancel"); break
      case 4: send("lostpointercapture",{pointerId:next(5)}); break
      case 5: send("inkexplore",{detail:!!next(2)}); break
      case 6: key("down","Escape"); break
      case 7: command()
    }
  }
  for (let j=0;j<6;j++) {
    switch (next(9)) {
      case 0: interrupt(); continue
      case 1: command(); continue
      case 2: send("wheel",{clientX:next(500),clientY:next(440),deltaY:next(500)-250}); continue
      case 3: case 4: {
        const mods=modifier(), k=pick(["v","V","Shift","Enter","k","z","r","l","Home","c","f","Escape"," ","t","a"])
        const hold = mods.shiftKey ? "Shift" : mods.ctrlKey ? "Control" : mods.metaKey ? "Meta" : ""
        if (hold && next(4)) key("down",hold,mods)
        key("down",k,{...mods,repeat:next(20)===0,isComposing:next(20)===0})
        if (!next(4)) interrupt()
        key("up",k,mods)
        if (hold) key("up",hold)
        continue
      }
    }
    const device=pick(["mouse","pen","touch","touch","touch"])
    const n=device==="touch" ? next(5)+1 : 1
    const button=device==="mouse" ? pick([0,1,2,2]) : device==="pen" ? pick([0,0,5]) : 0
    const mods = modifier()
    const bases=Array.from({length:n}, (_,i) => ({button, pointerId:i,
      pointerType:next(15)?device:pick(["mouse","pen"]), ...mods}))
    const point = (type,i,x,y,ms=0) => send("pointer"+type, {...bases[i],
      clientX:100+65*i+x,clientY:175+y, buttons:type==="up"?0:button===2?2:1},ms)
    for(let i=0;i<n;i++) point("down",i,0,0,pick([0,6,25,65,230]))
    const shape=pick([[[0,0]],[[10,1]],[[-96,32]],[[50,60],[100,0],[152,-48]],
      [[0,76],[116,76]],[[0,98]],[[0,-120]],[[90,0]],[[105,42]],[[next(311)-140,next(230)-110]]])
    const coords = []
    for(const [x,y] of shape) for(let i=0;i<n;i++) {
      coords[i] = next(6)?[x,y]:[x+next(80)-40,y+next(51)-25]
      point("move",i,...coords[i],next(17))
    }
    if (!next(3)) interrupt()
    now+=pick([0,100,349,350,600,1239,1240,1799,1800])
    const order=Array.from({length:n},(_,i)=>i)
    while(order.length) {
      const [i]=order.splice(next(order.length),1)
      point("up",i,...coords[i])
      if (!next(20)) interrupt()
    }
  }
  return {events,linked:!!next(2),admit:!!next(2),preview:!!next(2)}
}

function replay(bind, {events,linked,admit,preview}) {
  clock=0
  const canvas=Object.assign(new EventTarget(),{style:{}})
  globalThis.window=new EventTarget()
  globalThis.document=Object.assign(new EventTarget(),{hidden:false,body:{style:{}},documentElement:{style:{}}})
  const log=[]
  const board=new Proxy({}, {get:(_,name)=>(...args)=>{
    if(name==="stopVoice" || name==="readBack") args=[!!args[0]]
    if(name==="pinch") args[2]=Number(args[2].toPrecision(11))
    log.push([name,...args])
    return admit
  }})
  let visible=preview?{}:null
  canvas.setPointerCapture=id=>log.push(["capture",id])
  const release=bind(canvas,board,linked,()=>visible)
  for(const {at,type,data} of events) {
    clock=at
    if(type==="preview"){visible=data.visible?{}:null;continue}
    const target=type==="visibilitychange"?document:type.includes("pointer")||type==="wheel"?canvas:window
    if(target===document)document.hidden=data.hidden
    const event=Object.assign(new Event(type,{cancelable:true}),data)
    target.dispatchEvent(event)
    log.push([type,event.defaultPrevented,canvas.style.touchAction])
  }
  release?.()
  return log
}
for(let i=0;i<2500;i++) {
  const input=trace()
  const baseline=replay(original,input), found=replay(bind,input)
  try { assert.deepEqual(found,baseline) }
  catch(error) {
    console.error("Case",i,JSON.stringify(input))
    throw error
  }
  count+=input.events.length
}
console.log("PASS",count,"DOM events across 2500 generated gesture and keyboard sequences")
