import assert from "node:assert/strict"
import test from "node:test"
import {page} from "../../proofs/hegel/voice-surface.mjs"

test("a recording left open stops thirty seconds after it starts to listen and is never sent",async t=>{
  const ui=await page(true)
  t.mock.timers.enable({apis:["setTimeout"]})
  const recording=[1,0,0,true,false], privateNote=[1,0,1,false,false]
  assert.deepEqual(await ui.act("Start"),recording)
  t.mock.timers.tick(29999)
  assert.deepEqual(await ui.act("latest"),recording)
  t.mock.timers.tick(1)
  assert.deepEqual(await ui.act("latest"),privateNote)
})
