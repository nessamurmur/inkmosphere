// The page builder adds the application's motion functions and sample ink.
const $ = selector => document.querySelector(selector)
const canvas = $("#practice")
const ctx = canvas.getContext("2d", {alpha: false})
const run = $("#run")
const undo = $("#undo-stroke")
const blank = $("#blank")
const restore = $("#restore")
const save = $("#save")
const suggest = $("#suggest")
const discard = $("#discard")
const hint = $("#paper-tip")
const initialHint = hint.textContent
const stroke = (points, color) => ({points, color, shaft: arrow(points)})
const diagram = sample.map(points => stroke(points, "#202d3b"))
// Playback of the public example. The same single-stroke return route as
// the SDK check, placed in this site's example coordinates. No client call.
const reply = stroke([[610,389],[587,385],[571,378],[558,364],[554,346],
  [558,333],[568,323],[583,317],[610,314],[725,312],[749,306],[765,296],
  [775,277],[777,249],[764,265],[777,249],[789,267]],"#202d3b")
let ink = diagram
let reviewing = false
let check = null
let draft = null
let frame = 0
const history = []

function paint(active = null, progress = 0) {
  ctx.setTransform(2, 0, 0, 2, 0, 0)
  ctx.fillStyle = "#fdfcf8"
  ctx.fillRect(0, 0, 1024, 600)
  ctx.lineCap = ctx.lineJoin = "round"
  for (const item of ink) {
    if (item === active) travel(ctx, item.shaft, progress)
    else path(ctx, item.points, item.color)
  }
  if (reviewing) path(ctx,reply.points,"#0d756c",4)
  if (draft) path(ctx, draft.points, "#244bdd")
}

function update(message) {
  hint.textContent = message
  run.disabled = reviewing
  undo.disabled = reviewing || !history.length
  save.disabled = blank.disabled = reviewing || !ink.length
  restore.disabled = ink === diagram || reviewing
  suggest.hidden = ink !== diagram
  suggest.textContent = reviewing ? "Keep arrow" : "Try a reply"
  discard.hidden = !reviewing
  canvas.setAttribute("aria-label", reviewing
    ? "Preview of an arrow leading from retry back to the worker. Still unsaved."
    : ink === diagram
    ? "Practice drawing of Client to API to Worker. Retry three times, wait two seconds."
    : ink.length ? "Practice drawing with " + ink.length + " strokes" : "Blank practice sheet")
  paint()
}

function stop() {
  if (!frame) return
  cancelAnimationFrame(frame)
  frame = 0
  run.querySelector("span").textContent = "Play arrows"
  run.querySelector("use").setAttribute("href", "#play")
  update(initialHint)
}

function play() {
  if (reviewing || draft) return
  if (frame) return stop()
  const routes = ink.filter(s => s.shaft)
  if (!routes.length) {
    hint.textContent = "Try drawing an arrow in one stroke. Go from tail to tip, draw one wing, return to the tip and draw the other."
    return
  }
  const start = performance.now()
  function animate(now) {
    const phase = Math.max(0, (now - start) / 1550)
    if (phase >= routes.length) return stop()
    paint(routes[Math.floor(phase)], (phase % 1) * 1.15)
    frame = requestAnimationFrame(animate)
  }
  run.querySelector("span").textContent = "Stop playback"
  run.querySelector("use").setAttribute("href", "#stop")
  hint.textContent = "Playing " + routes.length + (routes.length === 1 ? " arrow." : " arrows in drawing order.")
  frame = requestAnimationFrame(animate)
}

function edit(next, message) {
  stop()
  history.push(ink)
  if (history.length > 100) history.shift()
  ink = next
  update(message)
}

function at(event) {
  const rect = canvas.getBoundingClientRect()
  return [Math.round((event.clientX - rect.left) * 1024 / rect.width),
          Math.round((event.clientY - rect.top) * 600 / rect.height)]
}

function cancel() {
  check = null
  if (!draft) return
  draft = null
  paint()
}

canvas.addEventListener("pointerdown", event => {
  if (check) { cancel(); return }
  if (reviewing && event.pointerType==="mouse" && event.button===2 && !modified(event)) {
    canvas.setPointerCapture(event.pointerId)
    check={id:event.pointerId, x:event.clientX, y:event.clientY, start:performance.now(), mark:mark()}
    return
  }
  if (!event.isPrimary || event.button !== 0 || draft) return
  if (reviewing) dismiss()
  stop()
  canvas.setPointerCapture(event.pointerId)
  draft = {id: event.pointerId, points: [at(event)]}
  paint()
})
function modified(event) {
  return event.ctrlKey || event.shiftKey || event.altKey || event.metaKey
}
function reviewPoint(event, ending) {
  if (!reviewing || event.pointerId!==check.id || modified(event) || document.hidden ||
      performance.now()-check.start>=1800 || (ending?event.button!==2:event.buttons!==2)) {
    check=null
    return
  }
  const x=event.clientX-check.x, y=event.clientY-check.y
  trace(check.mark,x,y)
  if (ending) {
    const choice=verdict(check.mark,x,y)
    check=null
    if (choice==="keep") suggest.click()
    if (choice==="discard") discard.click()
  }
}
canvas.addEventListener("contextmenu", e=>{if(reviewing || check)e.preventDefault()})
function extend(event) {
  if (check) { reviewPoint(event,false); return }
  if (event.pointerId !== draft?.id) return
  const point = at(event)
  if (draft.points.length < 16384 && distance(point, draft.points.at(-1))) {
    draft.points.push(point)
    paint()
  }
}
canvas.addEventListener("pointermove", extend)
canvas.addEventListener("pointerup", event => {
  if (check) { reviewPoint(event,true); return }
  if (event.pointerId !== draft?.id) return
  extend(event)
  const item = stroke(draft.points, "#244bdd")
  draft = null
  edit([...ink, item], item.shaft ? "Arrow added. Press play to follow it." : initialHint)
})
for (const name of ["pointercancel", "lostpointercapture"]) canvas.addEventListener(name, cancel)
window.addEventListener("blur", cancel)
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { cancel(); stop() }
})
window.addEventListener("keydown", event => {
  if (event.key === "Escape" && !document.querySelector("dialog[open]")) {
    cancel(); stop()
    if (reviewing) {dismiss();suggest.focus({preventScroll:true})}
  }
})

function dismiss() {
  check=null
  reviewing=false
  update("Preview discarded. The drawing is unchanged.")
}
suggest.addEventListener("click",()=>{
  if (ink!==diagram || draft) return
  stop()
  if (!reviewing) {
    reviewing=true
    update("The teal arrow returns to Worker. Use Keep arrow or draw a large ✓ with the right mouse button.")
  } else {
    check=null
    reviewing=false
    edit([...ink,reply],"Return arrow kept. Play the four arrows or undo that change.")
    run.focus({preventScroll:true})
  }
})
discard.addEventListener("click",()=>{dismiss();suggest.focus({preventScroll:true})})
run.addEventListener("click", play)
undo.addEventListener("click", () => {
  stop()
  if (history.length) {
    ink = history.pop()
    update("Undid your last change.")
  }
})
blank.addEventListener("click", () => edit([], "An empty sheet. Use Reset to bring back the example."))
restore.addEventListener("click", () => edit(diagram, initialHint))
save.addEventListener("click", () => {
  stop()
  const link = document.createElement("a")
  link.download = "Inkmosphere-sketch.png"
  link.href = canvas.toDataURL("image/png")
  link.click()
})
update(initialHint)

// Arrow keys move between all three parts of the worked example.
const tabs = Array.from(document.querySelectorAll('[role="tab"]'))
function select(tab) {
  for (const button of tabs) {
    const active = button === tab
    button.setAttribute("aria-selected", String(active))
    button.tabIndex = active ? 0 : -1
    document.getElementById(button.getAttribute("aria-controls")).hidden = !active
  }
}
for (const [i, tab] of tabs.entries()) {
  tab.addEventListener("click", () => select(tab))
  tab.addEventListener("keydown", event => {
    const n = tabs.length
    const next = {ArrowUp: (i + n - 1) % n, ArrowDown: (i + 1) % n, Home: 0, End: n - 1}
    if (!Object.hasOwn(next, event.key)) return
    event.preventDefault()
    const target = tabs[next[event.key]]
    select(target)
    target.focus()
  })
}

let copyAttempt = 0
function copyFrom(trigger,content,status,success) {
  $(trigger).addEventListener("click", async () => {
    desktopSetup()
    if ($("#setup").hidden) return
    const attempt = copyAttempt
    const block = $(content)
    try {
      await navigator.clipboard.writeText(block.textContent)
      if (attempt === copyAttempt) $(status).textContent = success
    } catch {
      if (attempt !== copyAttempt) return
      const range = document.createRange()
      range.selectNodeContents(block)
      const selection = getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      $(status).textContent = "Text selected. Use your device’s Copy command."
    }
  })
}
function desktopSetup() {
  copyAttempt++
  $("#ask-note").textContent = ""
  const desktop = $("#desktop")
  const client = $("#client").selectedOptions[0]
  $("#setup").hidden = !client.value
  if (!client.value) {
    $("#connection").textContent = ""
    $("#launch").textContent = ""
    $("#commands code").textContent = ""
    return
  }
  const flag = client.dataset.flag
  if (flag) desktop.value = "linux"
  desktop.disabled = Boolean(flag)
  const project = client.value === "opencode"
  let setup = "Install just the app without linking a chat."
  if (flag) {
    setup = `Use ${flag} on Linux x64 to link only ${client.label}. Verify that mcp --desktop lists open_paper.`
    if (client.value !== "claude-desktop") setup += " Check that the paper skill is installed."
  } else if (project) {
    setup = "Use --project to link only this OpenCode project or upgrade its verified link. Check MCP and /paper."
  }
  const start = client.dataset.start
  $("#connection").textContent = setup + " Tell me how to " + (flag ? "restart and " : "") + start
  $("#launch").textContent = (flag ? "After restarting, " : "After setup, ") + start
  $("#replace-path").hidden = !project
  const linux = desktop.value === "linux"
  const windows = desktop.value === "windows"
  const command = windows ? "py -3.12" : "python3"
  const path = windows ? ' "C:\\path\\to\\project"' : ' "/path/to/project"'
  const args = flag ? " " + flag : project ? " --project" + path : ""
  $("#commands code").textContent = command + " -IB scripts/install.py" + args
  $("#requirements").textContent = linux
    ? "For Linux x64 use Python 3.12, Rust, Gleam and Erlang/OTP 27 or newer."
    : "For the browser edition use Python 3.12, Go, esbuild, Rust with wasm32-unknown-unknown and Chromium."
  $("#copy-note").textContent = linux
    ? "Tested on Linux x64. See INSTALL.md for the setup check."
    : "Cross-built on Linux. Native installation still needs testing."
}
$("#desktop").addEventListener("change", desktopSetup)
$("#client").addEventListener("change", desktopSetup)
window.addEventListener("pageshow", desktopSetup)
copyFrom("#copy","#commands","#copy-note","Command copied. Review it before running it.")
copyFrom("#ask-copy","#ask","#ask-note","Prompt copied. Review it in your project chat.")
for (const link of document.querySelectorAll(".bottom nav a")) {
  link.addEventListener("click", () => { $(link.hash).open = true })
}
for (const popup of document.querySelectorAll("dialog")) {
  popup.querySelector(".close").addEventListener("click", () => popup.close())
  popup.addEventListener("click", event => {
    if (event.target !== popup) return
    const r = popup.getBoundingClientRect()
    if (event.clientX < r.left || event.clientX > r.right ||
        event.clientY < r.top || event.clientY > r.bottom) popup.close()
  })
}
$("#terms").addEventListener("click", () => $("#licenses").showModal())
const film = $("#film")
if (film) {
  const video = film.querySelector("video")
  $("#watch").addEventListener("click", event => {
    event.preventDefault()
    stop()
    film.showModal()
    video.play().catch(() => video.focus())
  })
  film.addEventListener("close", () => video.pause())
}
