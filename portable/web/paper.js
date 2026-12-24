import {engine,newID,open,save,api,offer,mobile,apple,touchHost,connected,linkedPhone} from "./engine.js"
import {drawPath} from "./motion.js"
import {bind} from "./input.js"
import * as voice from "./voice.js"
import {player} from "./answers.js"

// DOM handles and asynchronous I/O stay here. The Blood board owns edits,
// recording tickets, pending saves, offers, approvals, and frame geometry.
const canvas = document.querySelector("canvas")
let context
const banner = document.getElementById("paper-status")
const status = linkedPhone && document.createElement("output")
const answer = player(api,notify)
let board, epoch, unsaved, painted, dpi, paintID, clearStatus

// The initial notice also works if the module itself cannot be parsed.
// A storage error must stay visible on hosts with no browser title bar.
function showBlocker(text) {
  if (!text) {
    if (banner.isConnected) banner.remove()
    return
  }
  if (banner.textContent !== text) banner.textContent = text
  if (!banner.isConnected) document.body.append(banner)
}

function notify(text, warning=false) {
  document.title = text+" · Inkmosphere"
  if (status) {
    status.textContent = text
    document.body.append(status)
    clearTimeout(clearStatus)
    clearStatus = setTimeout(()=>status.remove(),3000)
  }
  window.InkAndroid?.announce?.(text)
  window.webkit?.messageHandlers?.announce?.postMessage(text)
  if (warning) voice.tone(175)
}

const size = () => ({x:innerWidth,y:innerHeight})
function resize() {
  painted = 0
  dpi = Math.min(devicePixelRatio||1,3)
  canvas.width = Math.round(innerWidth*dpi)
  canvas.height = Math.round(innerHeight*dpi)
  send({op:"resize",size:size()})
}

function refresh() {
  if (!paintID) paintID = requestAnimationFrame(draw)
}
function draw(now) {
  paintID = 0
  const {frame} = send({op:"paint"},now)
  context.setTransform(dpi,0,0,dpi,0,0)
  context.fillStyle = "#fdfcf8"
  context.fillRect(0,0,innerWidth,innerHeight)
  context.lineJoin = context.lineCap = "round"
  context.translate(frame.offset.x,frame.offset.y)
  context.scale(frame.scale,frame.scale)
  for (const line of frame.paths) drawPath(context,line)
  painted = frame.visible
  if (frame.again) refresh()
}

function send(event, now=performance.now()) {
  const reply = board({event,now,hidden:Boolean(document.hidden)})
  epoch = reply.epoch
  unsaved = reply.unsaved
  showBlocker(reply.blocker)
  if (reply.refresh) refresh()
  for (const task of reply.effects) perform(task)
  return reply
}

function input(action) {
  return send({op:"act",action,nonce:newID(),speaking:answer.playing()}).admitted
}

async function perform(task) {
  const {op,job,id,picture,ticket,epoch:key} = task
  switch (op) {
    case "notify": return notify(task.text,task.warning)
    case "tone": return voice.tone(task.hz)
    case "stop_audio": return answer.stop(task.announce)
    case "listen": return answer.play(id)
    case "speak": return answer.read(task.text)
    case "record": return voice.start(job,send)
    case "transcribe": return voice.stop(job,send)
    case "abort_voice": return voice.cancel(job)
    case "withdraw": return api(op,{id,ticket}).catch(()=>notify("Could not confirm withdrawal",true))
    case "close": return api(op).catch(()=>{})
    case "later": return setTimeout(()=>send({op:"wake",epoch:key}),task.ms)
    case "replace":
    case "save": {
      const revision = task.revision ?? task.event.base+1
      let ok = false, lost = false
      try { await save(task); ok = true }
      catch (err) { lost = err instanceof TypeError }
      return send({op:"saved",revision,ok,lost})
    }
  }
  let result
  try {
    if (op === "poll") result = {op,reply:await api(op,{id})}
    if (op === "ask" || op === "share") result = {op:"offered",id:(await api(op,{picture,ticket})).id}
    if (op === "copy" && await offer(picture,()=>key===epoch)) result = {op:"copied"}
    if (op === "clipboard") {
      await navigator.clipboard.writeText(task.text)
      result = {op:"copied"}
    }
  } catch (err) {
    result = {op:"failed",message:err.message||"",lost:err instanceof TypeError}
  }
  if (result) send({...result,epoch:key})
}

async function start() {
  board = await engine("paper_board")
  const {events,seed} = await open()
  const host = {mobile,connected,phone:linkedPhone,touch:touchHost,apple:Boolean(apple)}
  send({op:"open",events,seed,host,size:size()})
  // An opaque context starts black. Keep the paper background until the
  // editor and history are both available to paint the first frame.
  context = canvas.getContext("2d",{alpha:false})
  resize()
  bind(canvas,input,connected,()=>painted===epoch?painted:0)
  addEventListener("resize",resize)
  addEventListener("beforeunload",e=>{
    if (unsaved) { e.preventDefault(); e.returnValue=true }
  })
  addEventListener("pagehide",()=>send({op:"close"}))
}

start().catch(e=>{
  console.error(e)
  const text = board ? "Could not open this drawing. Keep the original and try reopening the paper."
    : apple ? "The editor could not start. Check for system updates and try again."
    : mobile ? "The editor could not start. Please update Android System WebView and reopen Inkmosphere."
    : "The editor could not start. Check the launcher and update your browser."
  showBlocker(text)
  notify(text,true)
})
