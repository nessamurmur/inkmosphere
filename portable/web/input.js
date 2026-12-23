import {service} from "./runtime.js"

// Normalize a DOM event, keeping object identity for the painted proposal.
// All gestures and their timing are interpreted by the Blood state machine.
export function bind(canvas, paper, connected=false, shown=()=>null) {
  const decide = service("paper_gesture")
  const listeners = new AbortController()
  function listen(target, type, handler, options={}) {
    target.addEventListener(type, handler, {...options, signal:listeners.signal})
  }
  const ids = new WeakMap()
  let serial = 0
  function visible() {
    const preview = shown()
    if (!preview) return 0
    if (!ids.has(preview)) ids.set(preview, ++serial)
    return ids.get(preview)
  }
  const point = e => ({x:e.clientX, y:e.clientY})
  const xy = p => [p.x, p.y]
  function dispatch(event, e={}) {
    const mods = {ctrl:Boolean(e.ctrlKey), meta:Boolean(e.metaKey), shift:Boolean(e.shiftKey), alt:Boolean(e.altKey)}
    const result = decide({now:performance.now(), shown:visible(), hidden:Boolean(document.hidden),
      connected, mods, event})
    if (result.prevent) e.preventDefault()
    if (result.explore != null) {
      canvas.style.touchAction = document.body.style.touchAction =
        document.documentElement.style.touchAction = result.explore ? "auto" : "none"
    }
    for (const action of result.actions) {
      if (action.op === "capture") { canvas.setPointerCapture(action.id); continue }
      const args = action.at ? [xy(action.at)] :
        action.origin ? [xy(action.origin), xy(action.target), action.scale] :
        "send" in action ? [action.send] : "prefer" in action ? [action.prefer] : []
      const reply = paper[action.op](...args)
      if (action.op === "startVoice" && !reply) dispatch({type:"refused"})
    }
  }
  const cancel = () => dispatch({type:"cancel"})
  const move = e => dispatch({type:"motion", id:e.pointerId, buttons:e.buttons ?? 0, at:point(e)}, e)
  const key = (e, down) => dispatch({type:"key", key:e.key, down, repeat:Boolean(e.repeat),
    composing:Boolean(e.isComposing), v:e.code === "KeyV"}, e)
  const explore = enabled => dispatch({type:"explore", enabled:Boolean(enabled)})
  explore(window.InkAndroid?.screenReader?.() || window.inkScreenReader)
  listen(window, "inkexplore", e => explore(e.detail))
  listen(window, "inkcommand", e => dispatch({type:"command", name:String(e.detail)}))
  listen(canvas, "pointerdown", e => dispatch({type:"down", device:e.pointerType, id:e.pointerId,
    button:e.button, at:point(e)}, e))
  listen(canvas, "pointermove", e => {
    const events = e.getCoalescedEvents?.()
    if (events?.length) events.forEach(move)
    else move(e)
  })
  listen(canvas, "pointerup", e => dispatch({type:"up", id:e.pointerId, button:e.button, at:point(e)}, e))
  listen(canvas, "pointercancel", cancel)
  listen(canvas, "lostpointercapture", e => dispatch({type:"lost", id:e.pointerId}, e))
  listen(canvas, "contextmenu", e => e.preventDefault())
  listen(canvas, "wheel", e => dispatch({type:"wheel", at:point(e), delta:e.deltaY}, e), {passive:false})
  listen(window, "blur", cancel)
  listen(document, "visibilitychange", () => { if (document.hidden) cancel() })
  listen(window, "keydown", e => key(e,true))
  listen(window, "keyup", e => key(e,false))
  return () => { listeners.abort(); decide.close() }
}
