import {distance} from "./motion.js"
import {mark,trace,verdict} from "./review.js"

// Gestures are decided from a single group of contacts. A cancelled or mixed
// gesture cannot turn into a click when the last finger leaves.
export function bind(canvas,paper,connected=false,shown=()=>null) {
  let contacts=new Map(), mode="", start=0, base, typing=false, command=false
  let exploring=false, shift=false, direct=false
  let reviewing=null, joined=0, lineHold=false
  const all=()=>[...contacts.values()]
  const chord=()=> {
    const [a,b]=all().map(p=>p.now)
    return {center:[(a[0]+b[0])/2,(a[1]+b[1])/2],span:distance(a,b)}
  }
  const point=e=>[e.clientX,e.clientY]
  const direction=(axis,sign)=>all().every(p=>sign*(p.now[axis]-p.down[axis])>=76 &&
    Math.abs(p.now[1-axis]-p.down[1-axis])<=42)
  const valid=()=>performance.now()-start<1240
  function cancel() {
    paper.cancelVoice()
    contacts.clear()
    mode="";command=false;typing=false;shift=false;direct=false;reviewing=null
    paper.cancelStroke()
  }
  function screenReader(enabled) {
    exploring=Boolean(enabled)
    if(exploring)cancel()
    canvas.style.touchAction=document.body.style.touchAction=
      document.documentElement.style.touchAction=exploring?"auto":"none"
  }
  screenReader(window.InkAndroid?.screenReader?.()||window.inkScreenReader)
  window.addEventListener("inkexplore",e=>screenReader(e.detail))
  // Native accessibility actions have no gesture dependency. Stopping a
  // recording only starts transcription. A separate action offers the PNG.
  window.addEventListener("inkcommand",e=>{
    if(document.hidden)return
    if(e.detail==="cancel"){cancel();return}
    if(e.detail==="stop"){typing=false;direct=false;paper.stopVoice();return}
    if(contacts.size)return
    if(e.detail==="start")paper.startVoice()
    else if(e.detail==="share")paper.share()
    else if(e.detail==="read")paper.readBack(connected)
    else if(e.detail==="play")paper.play()
    else if(connected&&shown()){
      if(e.detail==="keep")paper.keep()
      else if(e.detail==="dismiss")paper.escape()
    }
  })
  function down(e) {
    if(exploring && e.pointerType==="touch")return
    if(direct)cancel()
    if(e.pointerType==="touch"&&mode==="pen")return
    if(e.pointerType==="pen"&&contacts.size)cancel()
    const p=point(e)
    if(!contacts.size){
      start=performance.now()
      joined=0;lineHold=false
      reviewing=shown()
    }
    const record={down:p,now:p,moved:0,up:false,kind:e.pointerType}
    contacts.set(e.pointerId,record)
    canvas.setPointerCapture(e.pointerId)
    if(contacts.size===1){
      mode=e.pointerType==="mouse"&&e.button===2&&!e.shiftKey&&!e.ctrlKey?"secondary":
        e.button===1?"pan":e.button===5||e.shiftKey?"erase":
        e.button===0?(e.pointerType==="pen"?"pen":"draw"):"cancel"
      if(mode==="draw"||mode==="pen")paper.begin(p)
    }else{
      paper.cancelStroke()
      if(mode==="talk")paper.cancelVoice()
      if(all().some(q=>q.kind!=="touch"||q.up)||mode==="cancel"||mode==="review")mode="cancel"
      else if(contacts.size===2){mode="pinch";base=chord();joined=performance.now()-start}
      else if(contacts.size>4||performance.now()-start>230||all().some(q=>q.moved>12))mode="cancel"
      else mode=contacts.size===3?"three":"four"
    }
    // A review is bound to the same rendered object for the whole chord.
    // Once in review, never fall through to Share, voice, Undo or Redo.
    if(reviewing && (mode==="secondary"||mode==="three")){
      mode=e.ctrlKey||e.shiftKey||e.altKey||e.metaKey?"cancel":"review"
      for(const q of all())q.mark=mark()
    }
    e.preventDefault()
  }
  function move(e,ending=false) {
    const item=contacts.get(e.pointerId)
    if(!item||item.up)return
    const last=item.now
    item.now=point(e);item.moved=Math.max(item.moved,distance(item.now,item.down))
    if((mode==="secondary"||mode==="three")&&shown()!==reviewing){
      mode="cancel";return
    }
    if(mode==="review"){
      if(shown()!==reviewing||document.hidden||e.altKey||e.metaKey||e.shiftKey||e.ctrlKey||
        (item.kind==="mouse"&&(ending?e.button!==2:e.buttons!==2))){
        mode="cancel";return
      }
      const x=item.now[0]-item.down[0],y=item.now[1]-item.down[1]
      trace(item.mark,x,y)
      item.decision=verdict(item.mark,x,y)
      return
    }
    if(mode==="draw"||mode==="pen")paper.extend(item.now)
    if(mode==="pan")paper.pinch(last,item.now,1)
    if(mode==="pinch"&&!all().some(p=>p.up)){
      const next=chord()
      if(base.span>4&&next.span>4)paper.pinch(base.center,next.center,next.span/base.span)
      base=next
    }
    if(!ending&&(mode==="three"||mode==="secondary")&&valid()&&all().every(q=>!q.up)&&direction(1,1)){
      mode=paper.startVoice()?"talk":"cancel"
    }
  }
  function up(e) {
    const item=contacts.get(e.pointerId)
    if(!item||item.up)return
    move(e,true)
    if(!all().some(q=>q.up)){
      lineHold=connected&&!reviewing&&joined<=230&&performance.now()-start-joined>=600
    }
    item.up=true
    // All contacts must have finished the mark before the first lift.
    if(mode==="review"&&(!item.decision||all().some(p=>p.decision!==item.decision)))mode="cancel"
    if(mode==="talk"){
      mode="cancel"
      // On connected paper only, finish a downward hold with a deliberate
      // turn to the right. A simple lift remains private dictation.
      const send=connected && all().every(q=>q.now[0]-q.down[0]>=116 && q.now[1]-q.down[1]>=76)
      paper.stopVoice(send)
    }
    if(all().some(q=>!q.up))return
    const tap=performance.now()-start<350&&all().every(p=>p.moved<=10)
    if(mode==="review"){
      if(performance.now()-start<1800 && reviewing===shown() && !document.hidden){
        if(all().every(p=>p.decision==="keep"))paper.keep()
        else if(all().every(p=>p.decision==="discard"))paper.escape()
      }
    }
    else if(mode==="draw"||mode==="pen")paper.end()
    else if(mode==="secondary"&&valid()){
      if(tap&&item.moved<=5)paper.share()
      else if(connected&&direction(1,-1))paper.listen()
      else if(direction(0,1))paper.play()
      else if(direction(0,-1))paper.select()
    }
    else if(mode==="erase")paper.erase(item.down)
    else if(mode==="pinch"&&tap)paper.select()
    // A stationary two-contact or middle-button hold only arms the lasso.
    // Decide on lift, never from a timer or a pause in ordinary ink.
    else if(lineHold&&(mode==="pinch"||mode==="pan")&&!shown()&&!document.hidden&&
            performance.now()-start<1800&&all().every(p=>p.moved<=8))paper.line()
    else if(mode==="four"&&tap)paper.readBack(connected)
    else if(mode==="three"&&valid()){
      if(direction(1,-1))paper.share()
      else if(direction(0,-1))paper.undo()
      else if(direction(0,1))paper.redo()
      else if(tap)paper.play()
    }
    contacts.clear();mode="";reviewing=null
  }
  canvas.addEventListener("pointerdown",down)
  canvas.addEventListener("pointermove",e=>{
    const events=e.getCoalescedEvents?.()
    if(events?.length)events.forEach(point=>move(point))
    else move(e)
  })
  canvas.addEventListener("pointerup",up)
  canvas.addEventListener("pointercancel",cancel)
  canvas.addEventListener("lostpointercapture",e=>{
    const contact=contacts.get(e.pointerId)
    if(contact&&!contact.up)cancel()
  })
  canvas.addEventListener("contextmenu",e=>e.preventDefault())
  canvas.addEventListener("wheel",e=>{
    e.preventDefault()
    if(!contacts.size)paper.pinch(point(e),point(e),Math.exp(-e.deltaY*.0018))
  },{passive:false})
  window.addEventListener("blur",cancel)
  document.addEventListener("visibilitychange",()=>{if(document.hidden)cancel()})
  window.addEventListener("keydown",e=>{
    if(e.repeat||e.isComposing||document.hidden)return
    if(e.key==="Shift"){shift=true;return}
    if(e.key==="Control"||e.key==="Meta"){command=true;return}
    if(e.key==="Escape"){
      if(!contacts.size)paper.escape()
      cancel();return
    }
    if(contacts.size||e.altKey)return
    const key=e.key.toLowerCase()
    if(e.ctrlKey||e.metaKey){
      if(!command)return
      if(key==="enter"&&!e.shiftKey)paper.share()
      else if((key==="c"||key==="enter")&&e.shiftKey)paper.copy()
      else if(key==="k"&&!e.shiftKey)paper.keep()
      else if(key==="z")e.shiftKey?paper.redo():paper.undo()
      else return
    }else if(connected&&shift&&e.shiftKey&&key==="v"&&!typing){
      direct=typing=paper.startVoice()
    }else if(!e.shiftKey){
      if(key==="r")paper.select()
      else if(key==="l")paper.line()
      else if(key==="v"&&!typing){typing=paper.startVoice()}
      else if(key==="t")paper.readBack()
      else if(connected&&key==="a")paper.listen()
      else if(key===" ")paper.play()
      else if(key==="f")paper.fit()
      else if(key==="home")paper.home()
      else return
    }else return
    e.preventDefault()
  })
  window.addEventListener("keyup",e=>{
    if(e.key==="Control"||e.key==="Meta")command=false
    if(e.key==="Shift"){
      shift=false
      if(direct)cancel()
    }
    if((e.code==="KeyV"||e.key.toLowerCase()==="v")&&typing){
      const send=direct&&e.shiftKey&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!document.hidden
      typing=false;direct=false
      paper.stopVoice(send)
    }
  })
}
