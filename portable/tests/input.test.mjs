// Exercise the production gesture recognizer against an independent table of
// intended actions. This simulates the DOM, not physical assistive technology.
import test from "node:test"
import assert from "node:assert/strict"
import {bind} from "../web/input.js"
import {arrow, travel} from "../web/motion.js"

function surface() {
  const canvas = new EventTarget()
  globalThis.window = new EventTarget()
  globalThis.document = Object.assign(new EventTarget(), {
    body:{style:{}}, documentElement:{style:{}}, hidden:false
  })
  canvas.style = {}
  canvas.setPointerCapture = () => {}
  const calls = []
  bind(canvas, new Proxy({}, {get:(_,method) => () => calls.push(method)}))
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
  return {calls, signal, chord, touch, canvas}
}

const releaseOrders = [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]]
const up = [0,-95], down = [0,95]
const triple = p => [p,p,p]

test("three fingers agree on one direction, independently of lift order", () => {
  // Include just-short, diagonal, horizontal and still contacts.
  const choices = [up,down,[0,0],[0,-75],[0,75],[45,-99],[45,99],[113,0],[-113,0]]
  const {calls,chord} = surface()
  for (const a of choices) for (const b of choices) for (const c of choices) {
    for (const order of releaseOrders) {
      calls.length = 0
      chord([a,b,c],order)
      const dispatch = calls.filter(x=>["share","copy","startVoice","stopVoice","keep"].includes(x))
      const expected = a===b && b===c && a===up ? ["share"] :
        a===b && b===c && a===down ? ["startVoice","stopVoice"] : []
      assert.deepEqual(dispatch, expected, JSON.stringify({a,b,c,order}))
    }
  }
})

test("an interruption cancels a held recording or pending share before any finger lifts", () => {
  for (const event of ["blur","pointercancel","inkexplore","hidden","cancel"]) {
    for (const order of releaseOrders) for (const direction of [up,down]) {
      const {calls,chord,signal,touch} = surface()
      chord(triple(direction),order,()=>{
        if (event==="pointercancel") touch("cancel",1)
        else if (event==="hidden") {
          document.hidden=true
          document.dispatchEvent(new Event("visibilitychange"))
        } else if (event==="cancel") signal("inkcommand","cancel")
        else signal(event,true)
      })
      assert.ok(calls.includes("cancelVoice"))
      assert.ok(!calls.some(x=>["share","copy","stopVoice","keep"].includes(x)))
    }
  }
})

test("touch exploration leaves the event uncaptured and uses separate named commands", () => {
  const {calls,signal,chord,canvas} = surface()
  signal("inkexplore",true)
  assert.equal(canvas.style.touchAction,"auto")
  calls.length = 0
  for (const order of releaseOrders) for (const p of [up,down,[0,0],[-90,0],[90,0]]) {
    assert.deepEqual(chord(triple(p),order),[false,false,false])
  }
  assert.deepEqual(calls,[])
  signal("inkcommand","start")
  signal("inkcommand","stop")
  signal("inkcommand","read")
  assert.deepEqual(calls,["startVoice","stopVoice","readBack"])
  signal("inkcommand","share")
  assert.deepEqual(calls.slice(3),["share"])
  document.hidden=true
  signal("inkcommand","share")
  signal("inkcommand","start")
  assert.equal(calls.length,4)
})

test("an arrowhead advances along its shaft in every orientation", () => {
  const near = (a,b) => assert.ok(Math.abs(a-b)<1e-7)
  for (let deg=0;deg<360;deg++) for (const scale of [.4,1,3]) {
    const ux=Math.cos(deg*Math.PI/180), uy=Math.sin(deg*Math.PI/180)
    const project=([x,y])=>[500+scale*(x*ux-y*uy),-300+scale*(x*uy+y*ux)]
    const ink=[[0,0],[45,0],[100,0],[85,11],[100,0],[85,-11]].map(project)
    const route=arrow(ink)
    assert.deepEqual(route,ink.slice(0,3))
    for(const fraction of [.15,.4,.5,.8,1]) {
      const paths=[]
      const ctx={beginPath(){paths.push([])}, moveTo(...p){paths.at(-1).push(p)},
                 lineTo(...p){paths.at(-1).push(p)}, stroke(){}}
      travel(ctx,route,fraction)
      const [left,tip,right]=paths.at(-1)
      const [x,y]=project([fraction*100,0])
      near(tip[0],x)
      near(tip[1],y)
      for(const wing of [left,right]) assert.ok((x-wing[0])*ux+(y-wing[1])*uy>0)
    }
  }
})
