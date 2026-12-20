import assert from "node:assert/strict"
import test from "node:test"
import {cases, int, pick, wasm, withOracle, frontend, withFrontend} from "./driver.mjs"

globalThis.window = {inkResources:{wasm:wasm()}}
globalThis.location = {search:"", hash:""}
const {engine} = await import("../../portable/web/engine.js")

test(`Hegel compares signed ink, transient review, Keep, duplicate delivery and Undo to ${frontend}`, async () => {
  const run = await engine()
  const checked = new Set()
  await withFrontend(oracle => cases(7101, async tc => {
    const n = int(tc, 2, 9), target = int(tc, 1, n)
    const x = int(tc, -3999000, 3999000), y = int(tc, -3999000, 3999000)
    const strokes = Array.from({length:n}, (_, i) => {
      const line = [[x+15,y+100*i],[x+int(tc, 60, 120),y+100*i+int(tc,-10,10)]]
      return pick(tc, [true,false]) ? line : line.reverse()
    })
    const box = (start,end) => [[x,start],[x+150,start],[x+150,end],[x,end],[x,start]]
    const top = y+100*(target-1)
    const events = strokes.map((points, base) => ({base,id:"ink"+base,change:{kind:"draw",points}}))
    const proposal = {
      revision: pick(tc, [n,n,n,n,n-1,n+1]),
      stroke_id: pick(tc, [target,target,target,target,target%n+1]),
      action: pick(tc, ["animate_arrow_right","animate_left_to_right","unclear","unsupported"])
    }
    const approve = pick(tc, [true,false])
    const expected = await oracle("review",strokes,target,proposal,approve)
    const observe = () => run({op:"apply",event:events[0]}) // exact retry is read-only
    assert.deepEqual(run({op:"load",events}),expected.before)
    assert.throws(() => run({op:"circle",circle:box(y-32,y+n*100)}))
    assert.equal(run({op:"circle",circle:box(top-32,top+32)}),target)
    // The bridge's 'keep' operation only validates and prepares a change.
    // Durability is exclusively an 'apply' followed by a journal write.
    const prepare = () => run({op:"keep",proposal,target})
    if (!expected.preview) {
      assert.throws(prepare)
      assert.deepEqual(observe(), expected.before)
      checked.add("rejected")
      tc.event("rejected")
      return
    }
    const change = prepare()
    assert.deepEqual(observe(),expected.before)
    if (!approve) {
      checked.add("discarded")
      tc.event("discarded")
      assert.deepEqual(observe(),expected.final)
      return
    }
    checked.add(proposal.action)
    tc.event(proposal.action)
    const event = {id:"accept",base:n,change}
    const apply = event => run({op:"apply",event})
    assert.deepEqual(apply(event),expected.final)
    assert.throws(prepare)
    assert.deepEqual(apply(event),expected.retry)
    assert.deepEqual(run({op:"load",events:[...events,event]}),expected.final)
    assert.deepEqual(apply({id:"undo",base:n+1,change:run({op:"undo"})}),expected.undo)
    assert.deepEqual(apply(event),expected.undo)
  }))
  assert.deepEqual(checked,new Set(["rejected","discarded","animate_arrow_right","animate_left_to_right"]))
})

test("Hegel runs the project worker against the independent retry model at nanosecond boundaries", async () => {
  await withOracle("python3", ["-B", "proofs/hegel/worker.py"], oracle => cases(7102, async tc => {
    const steps = [["submit","a"],["retryable",0]]
    for (let i = int(tc, 5, 65); i > 0; i--) {
      const op = pick(tc, ["submit","tick","tick","retryable","retryable","return","fatal"])
      const arg = op === "submit" ? pick(tc, ["a","b","c","d","e"]) :
        op === "tick" ? pick(tc, [1,999999999,1000000000,1999999999,2000000000,2000000001,int(tc,0,8000000000)]) : 0
      steps.push([op,arg])
    }
    const statuses = await oracle(steps)
    for (const status of new Set(statuses)) tc.event(status)
    assert.ok(statuses.length >= 1)
  }))
})
