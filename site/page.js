// Blood owns the practice sheet, controls and review. The browser owns
// pointer capture, scheduling, canvas drawing, focus and PNG downloads.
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
let frame = 0
let view

function paint(paths) {
  ctx.setTransform(2, 0, 0, 2, 0, 0)
  ctx.fillStyle = "#fdfcf8"
  ctx.fillRect(0, 0, 1024, 600)
  ctx.lineCap = ctx.lineJoin = "round"
  for (const {points, color, width} of paths) {
    if (!points.length) continue
    const [first] = points
    ctx.strokeStyle = color
    ctx.lineWidth = width
    ctx.beginPath()
    ctx.moveTo(first.x, first.y)
    if (points.length === 1) ctx.lineTo(first.x + .01, first.y)
    for (let i = 1; i < points.length; i++) ctx.lineTo(points[i].x, points[i].y)
    ctx.stroke()
  }
}

function dispatch(op, data) {
  view = practice({op, now: performance.now(), ...data})
  if (view.error) throw Error(view.error)
  paint(view.paths)
  if (frame) cancelAnimationFrame(frame)
  frame = view.playing ? requestAnimationFrame(now => dispatch("frame", {now})) : 0
  if (op === "frame" && view.playing) return
  hint.textContent = view.hint || initialHint
  run.disabled = !view.can_play
  run.querySelector("span").textContent = view.playing ? "Stop playback" : "Play arrows"
  run.querySelector("use").setAttribute("href", view.playing ? "#stop" : "#play")
  undo.disabled = !view.can_undo
  save.disabled = blank.disabled = !view.can_edit
  restore.disabled = !view.can_reset
  suggest.hidden = !view.can_suggest
  suggest.textContent = view.preview ? "Keep arrow" : "Try a reply"
  discard.hidden = !view.preview
  canvas.setAttribute("aria-label", view.label)
  if (view.capture) canvas.setPointerCapture(data.id)
  if (view.focus) document.getElementById(view.focus).focus({preventScroll: true})
  if (view.download) {
    const link = document.createElement("a")
    link.download = "Inkmosphere-sketch.png"
    link.href = canvas.toDataURL("image/png")
    link.click()
  }
}

for (const op of ["down", "move", "up"]) {
  canvas.addEventListener("pointer" + op, event => {
    if (op === "move" && !canvas.hasPointerCapture(event.pointerId) && !event.buttons) return
    const rect = canvas.getBoundingClientRect()
    const {clientX: x, clientY: y, button, buttons, pointerId: id, isPrimary: primary} = event
    dispatch(op, {
      x, y, id, button, buttons, primary, mouse: event.pointerType === "mouse",
      modified: event.ctrlKey || event.shiftKey || event.altKey || event.metaKey,
      hidden: document.hidden,
      local: [Math.round((x - rect.left) * 1024 / rect.width),
              Math.round((y - rect.top) * 600 / rect.height)]
    })
  })
}
canvas.addEventListener("contextmenu", e => { if (view.preview) e.preventDefault() })
for (const name of ["pointercancel", "lostpointercapture"]) {
  canvas.addEventListener(name, () => dispatch("cancel"))
}
window.addEventListener("blur", () => dispatch("cancel"))
document.addEventListener("visibilitychange", () => { if (document.hidden) dispatch("hide") })
window.addEventListener("keydown", event => {
  if (event.key === "Escape" && !document.querySelector("dialog[open]")) dispatch("escape")
})
for (const [button, op] of [[run, "play"], [undo, "undo"], [blank, "clear"], [restore, "reset"],
                            [save, "save"], [suggest, "suggest"], [discard, "discard"]]) {
  button.addEventListener("click", () => dispatch(op))
}
dispatch("load", {example: sample})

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
    ? "On Linux x64 use Python 3.12, Blood 0.0.20, Clang, wasm-ld and GTK 3."
    : "For the browser edition use Python 3.12, Blood 0.0.20, Clang, wasm-ld, Zig 0.15.2, esbuild and Chromium."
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
    dispatch("hide")
    film.showModal()
    video.play().catch(() => video.focus())
  })
  film.addEventListener("close", () => video.pause())
}
