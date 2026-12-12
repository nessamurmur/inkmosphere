import test from "node:test"
import assert from "node:assert/strict"
import {permutations} from "@hegeldev/hegel/generators"
import {surface} from "../../portable/tests/surface.mjs"
import {cases,int,pick} from "./driver.mjs"

test("Hegel probes shape, timing, cancellations and screen-reader handover at the gesture thresholds", async t => {
  let time = 0
  t.mock.method(performance,"now",()=>time)
  const covered = new Set()
  await cases(7106,tc => {
    time = 0
    const {calls,signal,touch} = surface()
    const n = pick(tc,[1,2,3,3,3,3,4,5])
    const direction = pick(tc,[-1,1])
    const moves = Array.from({length:n},()=>[int(tc,-46,46),direction*int(tc,73,155)])
    const release = tc.draw(permutations(moves.map((_,i)=>i)))
    const join = pick(tc,[0,50,230,231,int(tc,0,280)])
    const end = pick(tc,[300,1239,1240,int(tc,300,1600)])
    const interrupt = pick(tc,["none","none","none","none","blur","cancel","reader","hidden"])
    const explore = int(tc,0,10) === 1
    if (explore) signal("inkexplore",true)
    calls.length = 0
    for (let i=0; i<n; i++) {
      if (i===2) time = join
      assert.equal(touch("down",i),!explore)
    }
    time = end
    moves.forEach((p,i)=>touch("move",i,p))
    if (interrupt === "cancel") touch("cancel",release[0])
    if (interrupt === "reader") signal("inkexplore",true)
    if (interrupt === "blur") signal("blur")
    if (interrupt === "hidden") {
      document.hidden = true
      document.dispatchEvent(new Event("visibilitychange"))
    }
    for (const i of release) touch("up",i,moves[i])
    const trace = calls.filter(x=>["share","copy","keep","startVoice","stopVoice"].includes(x))
    const valid = !explore && n===3 && join<=230 && end<1240 &&
      moves.every(([x,y])=>Math.abs(x)<=42 && Math.abs(y)>=76)
    const start = valid && direction===1
    const sent = valid && direction===-1 && interrupt==="none"
    const expected = start ? (interrupt==="none" ? ["startVoice","stopVoice"] : ["startVoice"]) :
      sent ? ["share"] : []
    assert.deepEqual(trace,expected)
    if (start && interrupt!=="none") assert.ok(calls.includes("cancelVoice"))
    if (explore) assert.ok(!calls.includes("begin"))
    for (const action of trace) {
      tc.event(action)
      covered.add(action)
    }
  })
  assert.deepEqual(covered,new Set(["share","startVoice","stopVoice"]))
})
