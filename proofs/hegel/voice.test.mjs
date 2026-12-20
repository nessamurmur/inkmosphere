import assert from "node:assert/strict"
import test from "node:test"
import {setImmediate as settle} from "node:timers/promises"
import {cases,int,pick,frontend,withFrontend} from "./driver.mjs"
import {page} from "./voice-surface.mjs"

test(`Hegel replays recording, late completion, blur, scope changes and explicit sharing against ${frontend}`, async t => {
  // Exercise a slow first load without relying on CPU speed or a timed sleep.
  const compile = WebAssembly.instantiate
  t.mock.method(WebAssembly,"instantiate",async (...args) => {
    for (let i=0;i<200;i++) await settle()
    return compile(...args)
  },{times:1})
  const ui = await page()
  const covered = new Set()
  await withFrontend(oracle => cases(7103, async tc => {
    const actions = ["Start","Stop","Share","Cancel","Blur","ChangeScope","oldest","latest","fail"]
    const trace = ["Start", "Share", "Stop", pick(tc,actions)]
    for (let n = int(tc, 4, 19); n > 0; n--) trace.push(pick(tc,actions))
    trace.push("Share")
    const model = await oracle("voice",trace)
    await ui.reset()
    try {
      let count = 0
      for (const [i,action] of trace.entries()) {
        const result = await ui.act(action)
        assert.deepEqual(result,model[i],JSON.stringify(trace.slice(0,i+1)))
        if (result[1] > count) {
          assert.equal(action,"Share")
          assert.equal(ui.sent.at(-1),model[i][2])
          const event = result[2] ? "dictated" : "ink only"
          tc.event(event)
          covered.add(event)
          count++
        }
      }
    } finally {
      await ui.reset()
    }
  }))
  assert.deepEqual(covered,new Set(["dictated","ink only"]))
})
