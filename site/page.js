// The page builder adds the application's motion functions and sample ink.
const $ = selector => document.querySelector(selector)
const canvas = $("#practice")
const ctx = canvas.getContext("2d", {alpha: false})
const run = $("#run")
const undo = $("#undo-stroke")
const blank = $("#blank")
const restore = $("#restore")
const save = $("#save")
const hint = $("#paper-tip")
const initialHint = hint.textContent
const stroke = (points, color) => ({points, color, shaft: arrow(points)})
const diagram = sample.map(points => stroke(points, "#202d3b"))
let ink = diagram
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
  if (draft) path(ctx, draft.points, "#244bdd")
}

function update(message) {
  hint.textContent = message
  undo.disabled = !history.length
  save.disabled = blank.disabled = !ink.length
  restore.disabled = ink === diagram
  canvas.setAttribute("aria-label", ink === diagram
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
  if (!draft) return
  draft = null
  paint()
}

canvas.addEventListener("pointerdown", event => {
  if (!event.isPrimary || event.button !== 0 || draft) return
  stop()
  canvas.setPointerCapture(event.pointerId)
  draft = {id: event.pointerId, points: [at(event)]}
  paint()
})
function extend(event) {
  if (event.pointerId !== draft?.id) return
  const point = at(event)
  if (draft.points.length < 16384 && distance(point, draft.points.at(-1))) {
    draft.points.push(point)
    paint()
  }
}
canvas.addEventListener("pointermove", extend)
canvas.addEventListener("pointerup", event => {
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
  if (event.key === "Escape") { cancel(); stop() }
})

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

$("#copy").addEventListener("click", async () => {
  const block = $("#commands")
  try {
    await navigator.clipboard.writeText(block.textContent)
    $("#copy-note").textContent = "Commands copied. Review them before running."
  } catch {
    const range = document.createRange()
    range.selectNodeContents(block)
    const selection = getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
    $("#copy-note").textContent = "Commands selected. Use your device’s Copy command."
  }
})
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
