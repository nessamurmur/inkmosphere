import test from "node:test"
import assert from "node:assert/strict"
import {surface} from "./surface.mjs"
import {arrow, travel} from "./motion.mjs"
import {drawPath} from "../web/motion.js"

const releaseOrders = [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]]
const up = [0,-95], down = [0,95]
const triple = p => [p,p,p]

test("listening is distinct from sharing and never accepts an edit", () => {
  for(const linked of [true,false]){
    const {calls,canvas,key,chord,signal}=surface(linked)
    for(const opts of [{repeat:true},{isComposing:true},{ctrlKey:true},{altKey:true},{shiftKey:true}]){
      key("down","a",opts)
    }
    assert.deepEqual(calls,[])
    key("down","a")
    const mouse=(type,y)=>canvas.dispatchEvent(Object.assign(new Event("pointer"+type),{
      pointerType:"mouse",pointerId:3,button:2,clientX:180,clientY:y
    }))
    mouse("down",215);mouse("move",147);mouse("up",121)
    assert.deepEqual(calls,linked?["listen","listen"]:[])
    chord([[0,0],[0,0],[0,0],[0,0]],[1,0,3,2])
    assert.equal(calls.at(-1),"readBack")
    signal("inkexplore",true)
    const before=calls.length
    chord([[0,0],[0,0],[0,0],[0,0]],[0,1,2,3])
    assert.equal(calls.length,before)
    assert.ok(!calls.some(x=>["share","copy","talkToChat","keep","startVoice"].includes(x)))
  }
})

test("push-to-talk requires its own recording and an uninterrupted, focused shortcut", () => {
  for (const connected of [true,false]) for (const admit of [true,false]) {
    for (const event of ["none","blur","hidden","Escape","Shift","stop","repeat","late","explore"]) {
      const {calls,signal,key} = surface(connected,admit)
      const held={shiftKey:true}
      if (event!=="late") key("down","Shift",held)
      key("down","V",{...held,repeat:event==="repeat"})
      if (event==="blur") signal("blur")
      if (event==="explore") signal("inkexplore",true)
      if (event==="hidden") {
        document.hidden=true
        document.dispatchEvent(new Event("visibilitychange"))
      }
      if (event==="stop") signal("inkcommand","stop")
      if (event==="Escape") key("down","Escape")
      if (event==="Shift") key("up","Shift")
      key("up","V",held)
      key("up","V",held)
      const direct=calls.filter(x=>["talkToChat","share","copy","keep"].includes(x))
      assert.deepEqual(direct,connected&&admit&&event==="none"?["talkToChat"]:[],event)
    }
    const {calls,key} = surface(connected,admit)
    key("down","v")
    key("down","Shift",{shiftKey:true})
    key("up","V",{shiftKey:true})
    assert.ok(!calls.includes("talkToChat"))
  }
})

test("a downward hold alone is private and a deliberate turn uses only its own linked recording", () => {
  for (const order of releaseOrders) for (const amount of [0,115,116,141]) {
    for (const connected of [true,false]) for (const admit of [true,false]) {
      const {calls,touch}=surface(connected,admit)
      for (const i of [0,1,2]) touch("down",i)
      for (const i of [0,1,2]) touch("move",i,down)
      for (const i of [0,1,2]) touch("move",i,[amount,95])
      for (const i of order) touch("up",i,[amount,95])
      assert.deepEqual(calls.filter(x=>["talkToChat","share","copy","stopVoice","keep"].includes(x)),
        !admit?[]:connected&&amount>=116?["talkToChat"]:["stopVoice"])
    }
  }
})

test("three fingers agree on one direction, independently of lift order", () => {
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
      const started = direction===down
      assert.ok(calls.includes(event==="pointercancel" && !started ? "interrupt" : "cancelVoice"))
      assert.ok(!calls.some(x=>["share","copy","stopVoice","keep"].includes(x)))
    }
  }
})

test("a cancelled palm leaves the pen drawing and a cancelled pen drops its stroke", () => {
  for (const landed of ["first","later"]) for (const cancelled of ["palm","pen"]) {
    const {calls,touch,canvas} = surface()
    const pen = (type,x) => canvas.dispatchEvent(Object.assign(new Event("pointer"+type), {
      pointerType:"pen",pointerId:7,button:0,clientX:x,clientY:180
    }))
    if (landed==="first") touch("down",2)
    pen("down",60)
    if (landed==="later") touch("down",2)
    calls.length = 0
    pen("move",90)
    if (cancelled==="palm") touch("cancel",2)
    else pen("cancel",90)
    pen("move",130)
    pen("up",150)
    assert.deepEqual(calls,cancelled==="palm"?["extend","interrupt","extend","extend","end"]:
      ["extend","interrupt","cancelStroke"],landed)
  }
})

test("cancelling a touch leaves a recording it did not start", () => {
  for (const exploring of [true,false]) for (const by of ["key","command"]) {
    const {calls,signal,touch,key} = surface()
    signal("inkexplore",exploring)
    if (by==="key") key("down","v")
    else signal("inkcommand","start")
    touch("down",1)
    calls.length = 0
    touch("cancel",1)
    if (by==="key") key("up","v")
    else signal("inkcommand","stop")
    assert.deepEqual(calls,exploring?["interrupt","stopVoice"]:["interrupt","cancelStroke","stopVoice"],by)
  }
})

test("cancelling any finger of a gesture ends it for the others", () => {
  for (const fingers of [1,2,3,4]) for (let lost=0;lost<fingers;lost++) {
    const {calls,touch} = surface()
    const all = Array.from({length:fingers},(_,i)=>i)
    for (const i of all) touch("down",i)
    calls.length = 0
    touch("cancel",lost)
    for (const i of all) touch("move",i,up)
    for (const i of all) touch("up",i,up)
    assert.deepEqual(calls,["interrupt","cancelStroke"],`${lost} of ${fingers}`)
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

test("a path keeps its own color and width, a single point leaves a dot and no points leave nothing", () => {
  const drawn = points => {
    const calls = []
    const context = new Proxy({}, {
      get:(_,method) => (...args) => { calls.push([method,...args]) },
      set:(_,name,value) => calls.push([name,value])
    })
    drawPath(context,{points,color:"#0d756c",width:4.5})
    return calls
  }
  const pen = [["strokeStyle","#0d756c"],["lineWidth",4.5],["beginPath"]]
  assert.deepEqual(drawn([{x:3,y:4},{x:8,y:9},{x:1,y:2}]),
    [...pen,["moveTo",3,4],["lineTo",8,9],["lineTo",1,2],["stroke"]])
  assert.deepEqual(drawn([{x:3,y:4}]),[...pen,["moveTo",3,4],["lineTo",3.01,4],["stroke"]])
  assert.deepEqual(drawn([]),[])
})

test("an arrowhead advances along its shaft in every orientation", () => {
  const near = (a,b) => assert.ok(Math.abs(a-b)<1e-7)
  for (let deg=0;deg<360;deg++) for (const scale of [.4,1,3]) {
    const ux=Math.cos(deg*Math.PI/180), uy=Math.sin(deg*Math.PI/180)
    const project=([x,y])=>[500+scale*(x*ux-y*uy),-300+scale*(x*uy+y*ux)]
    const ink=[[0,0],[45,0],[100,0],[85,11],[100,0],[85,-11]].map(project)
    const route=arrow(ink)
    assert.deepEqual(route,ink.slice(0,3))
    if(deg===0)assert.deepEqual(arrow(ink.toReversed()),route)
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
