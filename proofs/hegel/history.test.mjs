import test from "node:test"
import assert from "node:assert/strict"
import {cases, int, pick, wasm, withOracle} from "./driver.mjs"

globalThis.window = {inkResources:{wasm:wasm()}}
globalThis.location = {search:"",hash:""}
const {engine} = await import("../../portable/web/engine.js")

const draw = points => ({kind:"draw",points})
const editID = change => change?.edit ?? change?.animation ?? null

test("Hegel compares the Blood history model with Wasm after every operation, including rejection and retry", async () => {
  const run = await engine()
  const apply = event => run({op:"apply",event})
  const observed = new Set()
  await withOracle(process.env.INK_HISTORY ?? "target/blood/oracle", [], oracle => cases(7104, async tc => {
    const first = {id:"stroke-0",base:0,change:draw([[-42,0],[65,0]])}
    let view = run({op:"load",events:[]})
    const accepted = [], trace = [], actual = []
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
      const result = !got ? "rejected" : appended ? "append" : String(event.base+1)
      if (appended) {
        accepted.push(event)
        view = got
        observed.add(event.change.kind)
      } else if (got) assert.deepEqual(got,before)
      actual.push({result,revision:view.revision,visible:view.strokes.map(s=>s.id),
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
    assert.deepEqual(await oracle(trace),actual)
    assert.deepEqual(run({op:"load",events:accepted}),view)
    if (view.animation) tc.event("active motion")
    if (view.strokes.length === 0) tc.event("empty after edits")
  }))
  assert.deepEqual(observed,new Set(["draw","erase","animate_arrow_right","animate_left_to_right","undo","undo_ink","redo"]))
})
