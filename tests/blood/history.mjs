// Compare every transition with the observable projection of History.qnt.
// Works against either Wasm engine. The public API is used for rejected edits,
// stack reads, non-mutating previews, successful changes and exact retries.
import assert from "node:assert/strict"
import {readFileSync, readdirSync} from "node:fs"
import {join} from "node:path"

const [binary, directory] = process.argv.slice(2)
globalThis.window = {inkResources: {wasm: readFileSync(binary, "base64")}}
globalThis.location = {hash:"", search:""}
const {engine} = await import("../../portable/web/engine.js")
const bytes = readFileSync(binary)
const run = WebAssembly.Module.exports(new WebAssembly.Module(bytes)).some(e=>e.name === "paper_new")
  ? await engine() : await (await import("./legacy.mjs")).legacy(bytes)
const names = {Draw:"draw", Erase:"erase", Animate:"animate_left_to_right",
  AnimateArrowRight:"animate_arrow_right", Undo:"undo", UndoInk:"undo_ink", Redo:"redo"}
const points = shape => [[-8,2],[9,2]].slice(0,shape)
function change(kind, arg) {
  if (!kind) return null
  const key = kind === "Undo" ? "animation" :
    kind === "Redo" || kind === "UndoInk" ? "edit" : "stroke_id"
  return kind === "Draw" ? {kind:"draw", points:points(arg)} : {kind:names[kind], [key]:arg}
}
function projected(v) {
  return {revision:v.revision, animation:v.animation ? {stroke_id:v.target,action:names[v.motion]} : null,
    strokes:v.strokes.map(({id,shape})=>({id,points:points(shape)})).sort((a,b)=>a.id-b.id)}
}

let transitions=0, traces=0
const coverage = new Set()
for (const path of readdirSync(directory).filter(p => /^History-\d+\.itf\.json$/.test(p)).sort()) {
  const trace = JSON.parse(readFileSync(join(directory,path)), (_,v) =>
    v?.["#bigint"] !== undefined ? Number(v["#bigint"]) : v?.["#set"] ?? v)
  let accepted
  for (const [i,{last,view}] of trace.states.entries()) {
    try {
      let actual
      if (i === 0) actual = run({op:"load", events:[]})
      else {
        const event = {id:last.id ? String(last.id) : "",base:last.base,change:change(last.kind,last.arg)}
        const apply = () => run({op:"apply",event})
        coverage.add(last.kind)
        if (view.reply < 0) {
          assert.throws(apply, /Stale or invalid edit/)
          coverage.add(view.reply)
          // An exact replay exposes the state without changing its revision.
          actual = accepted ? run({op:"apply",event:accepted}) : {revision:0,strokes:[],animation:null}
        } else {
          if (accepted && event.base < view.revision-1) coverage.add("retry")
          actual = apply()
          accepted = event
        }
        transitions++
      }
      assert.deepEqual(actual, projected(view))
      assert.deepEqual(run({op:"undo"}), change(view.undoKind, view.undo))
      assert.deepEqual(run({op:"redo"}), view.redo ? change("Redo",view.redo) : null)
    } catch (cause) {
      throw Error(path+" step "+i+": "+JSON.stringify(last), {cause})
    }
  }
  traces++
}
assert(traces >= 100 && transitions >= 2000)
for (const kind of [...Object.keys(names),-1,-2,-3,"retry"]) assert(coverage.has(kind),"missing "+kind)
console.log(binary, traces, "Quint History traces,", transitions, "transitions, all operations and rejection classes exercised")
