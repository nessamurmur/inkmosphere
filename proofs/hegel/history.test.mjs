import test from "node:test"
import assert from "node:assert/strict"
import {readdirSync} from "node:fs"
import {cases, int, pick, wasm, withOracle} from "./driver.mjs"

globalThis.window = {inkResources:{wasm:wasm()}}
globalThis.location = {search:"",hash:""}
const {engine} = await import("../../portable/web/engine.js")

const draw = points => ({kind:"draw",points})
const ink = (base,points) => ({id:"stroke-"+base,base,change:draw(points)})
const editID = change => change?.edit ?? change?.animation ?? null

function withSheet(testCase) {
  const root = "sheet/build/erlang-shipment"
  const beams = readdirSync(root,{withFileTypes:true}).filter(d => d.isDirectory()).map(d=>root+"/"+d.name+"/ebin")
  const args = ["-noshell","-pa",process.env.INK_EBIN,...beams,"-s","history_oracle","main","-s","init","stop"]
  return withOracle("erl",args,testCase)
}

test("Hegel cuts a native journal and retries every event through the supervised Gleam actor", async () => {
  await withSheet(oracle => cases(7109, async tc => {
    const events = Array.from({length:int(tc,2,5)},(_,i) => {
      const x = int(tc,-3999000,3999000), y = int(tc,-3999000,3999000)
      return ink(i,[[x,y],[x+int(tc,1,200),y+5]])
    })
    const add = change => events.push({id:"edit"+events.length,base:events.length,change})
    const target = int(tc,1,events.length)
    const kind = pick(tc,["animate_arrow_right","animate_left_to_right"])
    add({kind,stroke_id:target})
    const kept = events.length
    add({kind:"undo",animation:kept})
    if (pick(tc,[true,false])) add({kind:"redo",edit:kept})
    add({kind:"erase",stroke_id:target})
    add({kind:"undo_ink",edit:events.length})
    const cut = pick(tc,[0,1000,int(tc,1,999),int(tc,1,999)])
    const count = await oracle("recover",events,cut)
    if (cut === 0) assert.equal(count,0)
    if (cut === 1000) assert.equal(count,events.length)
    tc.event(!count ? "empty" : count === events.length ? "all synced" : "partial")
  }))
})

test("Hegel compares compiled Gleam and Rust Wasm after every operation, including rejection and retry", async () => {
  const run = await engine()
  const apply = event => run({op:"apply",event})
  const observed = new Set()
  await withSheet(oracle => cases(7104, async tc => {
    const first = ink(0,[[-42,0],[65,0]])
    let view = run({op:"load",events:[]})
    const accepted = [], trace = [], rust = []
    function step(event) {
      trace.push(event)
      const before = view
      let got
      try {
        got = apply(event)
      } catch (error) {
        assert.match(error.message,/Stale or invalid edit/)
        assert.deepEqual(apply(first),before)
      }
      const appended = got && got.revision !== before.revision
      const result = !got ? "rejected" : appended ? "append" : event.base+1
      if (appended) {
        accepted.push(event)
        view = got
        observed.add(event.change.kind)
      } else if (got) assert.deepEqual(got,before)
      rust.push({result,revision:view.revision,visible:view.strokes.map(s=>s.id),
        undo:editID(run({op:"undo"})),redo:editID(run({op:"redo"}))})
    }
    step(first)
    step({...first,base:1})
    for (let i = int(tc, 6, 34); i > 0; i--) {
      const base = view.revision
      const old = pick(tc,accepted)
      const id = "step-"+i
      const target = pick(tc,[1,old.base+1,base+1,...view.strokes.map(s=>s.id)])
      const op = pick(tc,["draw","draw","erase","animate_arrow_right","animate_left_to_right",
        "undo","undo","redo","rebase","retry","stale","replace","invalid"])
      let change
      switch (op) {
      case "retry": step(old); continue
      case "rebase": step({...old,base}); continue
      case "stale": step({...old,id}); continue
      case "replace": step({...old,change:draw([[1,1]])}); continue
      case "draw": {
        const x = int(tc,-3999900,3999900)
        change = draw([[x,0],[x+int(tc,0,100),int(tc,-4000000,4000000)]])
        break
      }
      case "invalid": change = draw(pick(tc,[[],[[4000001,0]],[[0,-4000001]]])); break
      case "undo": case "redo":
        change = run({op}) ?? {kind:op==="redo"?"redo":"undo_ink",edit:base+1}
        break
      default: change = {kind:op,stroke_id:target}
      }
      step({id,base,change})
    }
    step(first)
    assert.deepEqual(await oracle(trace),rust)
    assert.deepEqual(run({op:"load",events:accepted}),view)
    if (view.animation) tc.event("active motion")
    if (view.strokes.length === 0) tc.event("empty after edits")
  }))
  assert.deepEqual(observed,new Set(["draw","erase","animate_arrow_right","animate_left_to_right","undo","undo_ink","redo"]))
})

test("Hegel checks region PNG and structured ink noninterference even with a crossing stroke", async () => {
  const run = await engine()
  await cases(7105, tc => {
    const x = int(tc,-3900000,3900000), y = int(tc,-3900000,3900000)
    const w = int(tc,16,250), h = int(tc,16,190)
    const offset = int(tc,2,h-2)
    const region = [[x,y],[x+w,y+h]]
    if (pick(tc,[true,false])) {
      region.reverse()
      tc.event("reversed drag")
    }
    const crossing = ink(0,[[x-int(tc,1,9999),y+offset],[x+w+int(tc,1,9999),y+offset]])
    function capture(dy) {
      const outside = ink(1,[[x+1,y+dy],[x+w-1,y+dy]])
      run({op:"load",events:[crossing,outside]})
      return run({op:"capture",region})
    }
    const a = capture(-int(tc,1,9000))
    const b = capture(h+int(tc,1,9000))
    assert.equal(a.png,b.png)
    assert.deepEqual(a.ink,b.ink)
    assert.deepEqual(a.ink,{scope:"region",revision:2,size:[w,h],
      strokes:[{id:1,points:[[0,offset],[w,offset]]}]})
    assert.throws(()=>run({op:"capture",region:[[x,y],[x+3,y+h]]}))
    assert.throws(()=>run({op:"capture",region:[[x,y-10],[x+w,y-1]]}))
    assert.deepEqual(run({op:"capture",region:null}).ink.strokes.map(s=>s.id),[1,2])
  })
})
