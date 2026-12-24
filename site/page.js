// Blood owns the practice sheet, controls and review. The browser owns
// pointer capture, scheduling, canvas drawing, focus and PNG downloads.
const $ = selector => document.querySelector(selector)
// Follow the reader’s system preference until they choose a paper color.
// Keep this preference in the current document only, including offline.
const theme = $("#theme")
const dark = matchMedia("(prefers-color-scheme: dark)")
function setTheme() {
  const on = (document.documentElement.dataset.theme || (dark.matches ? "dark" : "light")) === "dark"
  theme.setAttribute("aria-pressed", String(on))
  theme.title = on ? "Use light paper" : "Use dark paper"
  theme.querySelector("use").setAttribute("href", on ? "#sun" : "#moon")
  for (const meta of document.querySelectorAll('meta[name="theme-color"]')) {
    meta.content = on ? "#101015" : "#f7f6f9"
  }
}
theme.addEventListener("click", () => {
  document.documentElement.dataset.theme = theme.getAttribute("aria-pressed") === "true" ? "light" : "dark"
  setTheme()
})
dark.addEventListener("change", setTheme)
setTheme()
theme.hidden = false
let practice
try {
  practice = openPractice()
  $("#practice-unavailable").hidden = true
} catch (err) {
  // Some browsers disable WebAssembly. Keep the film and guides available.
  console.warn("Drawing pad unavailable", err)
}
document.documentElement.classList.remove("static")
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
  if (!practice) return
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
    const next = {ArrowUp: (i + n - 1) % n, ArrowDown: (i + 1) % n,
                  ArrowLeft: (i + n - 1) % n, ArrowRight: (i + 1) % n, Home: 0, End: n - 1}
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
  for (const id of ["#ask-note", "#copy-note", "#checkout-note"]) $(id).textContent = ""
  const desktop = $("#desktop")
  const client = $("#client").selectedOptions[0]
  $("#setup").hidden = !client.value
  $("#setup-hint").hidden = !!client.value
  if (!client.value) {
    $("#connection").textContent = ""
    $("#launch").textContent = ""
    $("#commands code").textContent = ""
    $("#source-command code").textContent = ""
    $("#coverage").textContent = ""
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
  const native = desktop.value === "linux"
  const windows = desktop.value === "windows"
  const path = windows ? ' "C:\\path\\to\\project"' : ' "/path/to/project"'
  // Wrap before an option on small screens. Copy the exact command,
  // including the two ordinary hyphens and spaces.
  function command(selector, base) {
    const block = $(selector)
    block.textContent = base
    if (!base || !(flag || project)) return
    const option = document.createElement("span")
    option.textContent = flag || "--project"
    block.append(" ", option)
    if (project) block.append(path)
  }
  const exe = {
    linux: "./inkmosphere", portable: "./inkmosphere",
    windows: ".\\inkmosphere.exe", mac: "./Inkmosphere.app/Contents/MacOS/inkmosphere"
  }[desktop.value]
  command("#commands code", exe + " install")
  $("#checkout").hidden = !native
  command("#source-command code", native ? "python3 -IB scripts/install.py" : "")
  $("#coverage").textContent = {
    local: "The app works on its own. Skip the prompt and use the manual steps if you prefer.",
    codex: "Experimental · Native Linux x64 only. Local tool checks passed. Requires a local workspace. Each request waits for one send.",
    "claude-code": "Experimental · Native Linux x64 only. Tested with a scripted provider. Each request waits for one send.",
    "claude-desktop": "Experimental · Native Linux x64 only. Configuration checks only. Close Claude Desktop before installing.",
    opencode: "Experimental · The paper stays linked to one project chat. Linux tests used OpenCode 2.5.1 and a local provider."
  }[client.value]
  $("#requirements").textContent = {
    linux: "Native Linux x64 uses GTK 3 on X11 or Wayland. Check ./inkmosphere --version first.",
    portable: "Requires a Chromium-compatible browser. Only x64 had a local browser test. The other Linux launchers ran under emulation.",
    windows: "Experimental. Requires a Chromium-compatible browser. Tested under Wine only.",
    mac: "Experimental. Requires a Chromium-compatible browser. Cross-built, unsigned and untested on macOS."
  }[desktop.value]
}
$("#desktop").addEventListener("change", desktopSetup)
$("#client").addEventListener("change", desktopSetup)
window.addEventListener("pageshow", desktopSetup)
desktopSetup()
copyFrom("#copy","#commands","#copy-note","Command copied. Review it before running it.")
copyFrom("#checkout-copy","#source-command","#checkout-note","Command copied. Review it before running it.")
copyFrom("#ask-copy","#ask","#ask-note","Prompt copied. Review it in your project chat.")
function reveal(id) {
  const panel = document.getElementById(id.slice(1))
  if (panel?.tagName === "DETAILS") panel.open = true
  if (panel?.tagName === "DIALOG" && !panel.open) {
    dispatch("hide")
    panel.showModal()
  }
}
for (const link of document.querySelectorAll(".bottom nav a, a[href='#film']")) {
  link.addEventListener("click", event => {
    if (link.hash === "#film" || link.hash === "#licenses") event.preventDefault()
    reveal(link.hash)
    if (link.hash === "#film") {
      const video = $("#film video")
      video.play().catch(() => video.focus())
    }
  })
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
window.addEventListener("hashchange", () => reveal(location.hash))
reveal(location.hash)
const film = $("#film")
if (film) {
  const video = film.querySelector("video")
  $("#download-film").href = video.querySelector("source").getAttribute("src")
  const track = video.querySelector("track")
  $("#download-captions").href = track.getAttribute("src")
  // Some players start with captions disabled even on a default track.
  // Respect that choice and keep this button in sync with native controls.
  const captions = $("#captions")
  function updateCaptions() {
    const visible = track.track.mode === "showing"
    captions.setAttribute("aria-pressed", String(visible))
    captions.title = visible ? "Hide English captions" : "Show English captions"
  }
  if (track.track && video.textTracks) {
    captions.addEventListener("click", () => {
      track.track.mode = track.track.mode === "showing" ? "disabled" : "showing"
      updateCaptions()
    })
    video.textTracks.addEventListener("change", updateCaptions)
    updateCaptions()
    captions.hidden = false
  }
  film.addEventListener("close", () => video.pause())
}
