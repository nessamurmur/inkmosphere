import assert from "node:assert/strict"
import test from "node:test"
import {cases,int,pick,frontend,withFrontend} from "./driver.mjs"
import {page} from "./voice-surface.mjs"

test(`Hegel compares linked paper to ${frontend} through failed, delayed and interrupted push-to-talk`, async () => {
  const ui=await page(true)
  const outcomes=new Set()
  await withFrontend(oracle=>cases(7110, async tc=>{
    const actions=["Start","Stop","Talk","Share","Blur","ChangeScope","Cancel","latest","oldest","fail"]
    const trace=["Start","Talk","Stop","latest","Talk",pick(tc,["latest","Blur","ChangeScope","Cancel","fail"]),"latest"]
    for(let i=int(tc,3,21);i>0;--i)trace.push(pick(tc,actions))
    const expected=await oracle("voice",trace)
    await ui.reset()
    try {
      for(const [i,action] of trace.entries()){
        const count=ui.sent.length
        const result=await ui.act(action)
        assert.deepEqual(result,expected[i],JSON.stringify(trace.slice(0,i+1)))
        if(i===6){
          const outcome=result[1]?"sent":"cancelled or empty"
          outcomes.add(outcome)
          tc.event(outcome)
        }
        if(count!==ui.sent.length){
          assert.ok(["Share","oldest","latest"].includes(action))
          assert.equal(ui.sent.length,count+1)
          assert.equal(ui.sent.at(-1),expected[i][2])
          if(action!=="Share")assert.ok(ui.sent.at(-1)>0)
        }
      }
    } finally { await ui.reset() }
  }))
  assert.equal(outcomes.size,2)
})
