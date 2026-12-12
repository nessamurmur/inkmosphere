import {always} from "@antithesishq/bombadil"
import {actions, extract, registerCustomAction, weighted} from "@antithesishq/bombadil/browser"
export {noHttpErrorCodes, noUncaughtExceptions, noUnhandledPromiseRejections}
  from "@antithesishq/bombadil/browser/defaults"

// Explore ordinary drawing, viewport changes and playback, never Share or
// Keep. No private URL, image content or text is returned by this extractor.
const page = extract(({document,window}) => {
  const canvas = document.querySelector("canvas")
  const title = document.title.split(" · ")[0]
  const ready = title !== "Inkmosphere"
  const entries = window.performance.getEntriesByType("resource")
  return {
    ready,
    paperCalls: entries.filter(e => e.name.endsWith("/paper")).length,
    local: entries.every(e => e.name.startsWith(window.location.origin+"/")),
    playing: title === "Playing the arrows",
    paperOnly: document.body?.children.length === 1 && !!canvas &&
      canvas.clientWidth === window.innerWidth && canvas.clientHeight === window.innerHeight,
    passive: title.startsWith("Paper ready. Shift+V") ||
      ["Paper ready","Playing the arrows","Playback stopped","Draw an arrow in a single stroke"].includes(title)
  }
})

export const paperOnly = always(() => !page.current.ready || page.current.paperOnly)
export const noSubmission = always(() => !page.current.ready || page.current.passive)
export const staysLocal = always(() => page.current.local)

// The lost-modifier case used to be easy to miss with mouse-only actions.
// A stale Control flag from another window must never submit this drawing.
const interrupted = registerCustomAction("lostFocus",async (_document,window) => {
  const input = (type:string,key:string) => window.dispatchEvent(
    new KeyboardEvent(type,{key,ctrlKey:true,bubbles:true,cancelable:true}))
  input("keydown","Control")
  window.dispatchEvent(new Event("blur"))
  input("keydown","Enter")
  input("keyup","Control")
})

const released = registerCustomAction("lostShift",async (_document,window) => {
  const input = (type:string,key:string) => window.dispatchEvent(
    new KeyboardEvent(type,{key,shiftKey:true,bubbles:true,cancelable:true}))
  input("keydown","Shift")
  window.dispatchEvent(new Event("blur"))
  input("keydown","V")
  input("keyup","V")
  input("keyup","Shift")
})

// Stop adding strokes before the driver stops. This lets pending saves
// drain so the request count can be checked exactly against the journal.
export const loading = actions(() => ["Wait"]).when(() => !page.current.ready)
export const draw = weighted([
  [8,{MouseDrag:{from:{x:120,y:180},to:{x:650,y:390},steps:[3,18],delayMillis:2}}],
  [5,{MouseDrag:{from:{x:550,y:90},to:{x:140,y:470},steps:[3,18],delayMillis:2}}]
]).when(() => page.current.ready && page.current.paperCalls < 110)
export const navigate = weighted([
  [2,{SetViewport:{width:[780,1210],height:[540,840]}}],
  [1,{ScrollUp:{origin:{x:365,y:277},distance:[20,120]}}],
  [1,{ScrollDown:{origin:{x:400,y:180},distance:[20,120]}}],
  [2,{PressKey:{code:32}}],
  [2,interrupted()],
  [2,released()],
  [1,{PressKey:{code:70}}],
  [1,{PressKey:{code:65}}],
  [1,"Wait"]
]).when(() => page.current.ready)
