import assert from "node:assert/strict"
import test from "node:test"
import {surface} from "./surface.mjs"

const tick=[[20,20],[50,60],[95,20],[166,-62]]
const left=[[-33,16],[-124,5]]
const actions=calls=>calls.filter(k=>["share","keep","copy","undo","redo","escape","startVoice","stopVoice","talkToChat"].includes(k))

function scene(){
  let current={}
  const events=surface(true,true,()=>current)
  function point(type,[x,y]=[0,0],props={}) {
    events.canvas.dispatchEvent(Object.assign(new Event("pointer"+type,{cancelable:true}),{
      pointerId:7,pointerType:"mouse",button:2,buttons:type==="up"?0:2,clientX:260+x,clientY:180+y
    },props))
  }
  function draw(stroke,interrupt=()=>{},props={}) {
    point("down",[0,0],props)
    for (const p of stroke) point("move",p,props)
    interrupt()
    point("up",stroke.at(-1),props)
  }
  return {...events,point,draw,show:value=>{current=value}}
}

test("a linked accessibility action reviews only a painted proposal",()=>{
  for(const [command,action] of [["keep","keep"],["dismiss","escape"]]){
    const {signal,show,calls}=scene()
    signal("inkexplore",true)
    signal("inkcommand",command)
    show(null)
    signal("inkcommand",command)
    assert.deepEqual(actions(calls),[action])
  }
})

test("a secondary check mark accepts the visible proposal only after release",()=>{
  for(const [stroke,result] of [[tick,["keep"]],[left,["escape"]]]){
    const {draw,calls}=scene()
    draw(stroke,()=>assert.deepEqual(actions(calls),[]))
    assert.deepEqual(actions(calls),result)
  }
})

test("ordinary ink, pan, a straight flick and a spoken turn cannot decide a preview",()=>{
  for(const props of [{button:0,buttons:1},{button:1,buttons:4},
    {pointerType:"pen",button:0,buttons:1},{pointerType:"touch",button:0,buttons:1}]){
    const {draw,calls}=scene()
    draw(tick,undefined,props)
    assert.deepEqual(actions(calls),[])
  }
  for(const stroke of [[[0,0]],[[0,95],[160,95]],[[0,-92]],[[160,0]],[[160,-60]],
    [[45,60],[0,0],[175,-70]],[[45,60],[230,113],[200,-65]],tick.slice(0,3)]){
    const {draw,calls}=scene()
    draw(stroke)
    assert.deepEqual(actions(calls),[],JSON.stringify(stroke))
  }
})

test("a late or replaced preview and interrupted gestures never approve anything",()=>{
  for(const event of ["late","replaced","blur","cancel","capture","modified","mixed","escape","hidden","expired"]){
    const {draw,calls,signal,point,show,key,canvas}=scene()
    if(event==="late")show(null)
    draw(tick,()=>{
      if(event==="late"||event==="replaced")show({})
      if(event==="expired")show(null)
      if(event==="blur")signal("blur")
      if(event==="cancel")point("cancel")
      if(event==="capture")canvas.dispatchEvent(Object.assign(new Event("lostpointercapture"),{pointerId:7}))
      if(event==="modified")point("move",tick.at(-1),{ctrlKey:true})
      if(event==="mixed")point("move",tick.at(-1),{buttons:3})
      if(event==="escape")key("down","Escape")
      if(event==="hidden")document.hidden=true
    })
    assert.deepEqual(actions(calls),[],event)
  }
})

test("touch review needs agreement through the last release and stops for a screen reader",()=>{
  for(const event of ["accept","left","reader","interrupted","partial","extra","mixed","early"]){
    const {touch,calls,signal}=scene()
    if(event==="reader")signal("inkexplore",true)
    for(const i of [0,1,2])touch("down",i)
    const stroke=event==="left"?left:tick
    for(const p of stroke)for(const i of [0,1,2]){
      if(i===1&&event==="partial")continue
      if(i===1&&event==="early"&&p===stroke.at(-1))continue
      touch("move",i,p)
    }
    if(event==="extra")touch("down",3)
    for(const i of [2,0,1]){
      assert.deepEqual(actions(calls),[])
      touch("up",i,i===1&&event==="mixed"?left.at(-1):stroke.at(-1))
      if(i===2&&event==="interrupted")signal("inkexplore",true)
    }
    assert.deepEqual(actions(calls),event==="accept"?["keep"]:event==="left"?["escape"]:[],event)
  }
})

test("holding only arms a lasso on linked paper, never submits or accepts",t=>{
  let time=0
  t.mock.method(performance,"now",()=>time)
  for(const [join,first,last,x,expected] of [
    [0,150,175,0,["select"]],[0,599,700,0,[]],[20,620,700,0,["line"]],
    [230,830,950,8,["line"]],[231,840,950,0,[]],[0,700,1800,0,[]],
    [0,750,900,9,[]],[0,500,860,0,[]]
  ]){
    time=0
    const {touch,calls}=surface(true)
    touch("down",0)
    time=join;touch("down",1)
    time=first;touch("up",0,[x,0])
    assert.deepEqual(actions(calls),[])
    time=last;touch("up",1)
    assert.deepEqual(actions(calls),[])
    assert.deepEqual(calls.filter(c=>["line","select"].includes(c)),expected)
  }
  for(const linked of [true,false]){
    const {calls,canvas}=surface(linked)
    function middle(type) {
      canvas.dispatchEvent(Object.assign(new Event("pointer"+type),{
        pointerType:"mouse",button:1,pointerId:1,clientX:150,clientY:240
      }))
    }
    middle("down")
    time+=750
    assert.deepEqual(actions(calls),[])
    middle("up")
    assert.equal(calls.includes("line"),linked)
    assert.deepEqual(actions(calls),[])
  }
})
