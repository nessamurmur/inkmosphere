import test from "node:test"
import assert from "node:assert/strict"
import {permutations} from "@hegeldev/hegel/generators"
import {surface} from "../../portable/tests/surface.mjs"
import {cases,int,pick} from "./driver.mjs"

test("Hegel keeps lasso arming separate from pan, region, ink and delivery", async t=>{
  let time=0
  t.mock.method(performance,"now",()=>time)
  const seen=new Set()
  await cases(17356,tc=>{
    time=0
    const linked=pick(tc,[true,true,true,false])
    const {touch,calls,signal}=surface(linked)
    const join=pick(tc,[0,230,231,int(tc,5,225)])
    const held=pick(tc,[50,599,600,740,1800-join,int(tc,200,2000)])
    const stagger=pick(tc,[0,17,int(tc,1,390)])
    const drift=pick(tc,[0,8,9,int(tc,0,75)])
    const interrupted=pick(tc,["none","none","none","none","blur","reader","cancel"])
    const first=int(tc,0,1)
    touch("down",0)
    time=join
    touch("down",1)
    touch("move",0,[drift,0])
    time+=held
    touch("up",first,[0,0])
    assert.ok(!calls.includes("line"))
    if(interrupted==="blur")signal("blur")
    if(interrupted==="reader")signal("inkexplore",true)
    if(interrupted==="cancel")touch("cancel",1-first)
    time+=stagger
    touch("up",1-first)
    const expect=interrupted!=="none"?[]:time<350&&drift<=10?["select"]:
      linked&&join<=230&&held>=600&&time<1800&&drift<=8?["line"]:[]
    assert.deepEqual(calls.filter(c=>!["begin","cancelStroke","pinch","cancelVoice"].includes(c)),expect)
    const result=expect[0]||"neither"
    tc.event(result)
    seen.add(result)
  })
  assert.deepEqual(seen,new Set(["neither","line","select"]))
})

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

test("Hegel separates Share, Copy and Keep across focus loss and key repeats", async () => {
  const covered = new Set()
  await cases(7111,tc => {
    const {calls,signal} = surface()
    const dispatch = (type,key,options={}) => window.dispatchEvent(
      Object.assign(new Event(type,{cancelable:true}), {key,...options}))
    const key = (value,opts) => dispatch("keydown",value,opts)
    const command = pick(tc,["Control","Meta"])
    const pressed = command === "Control" ? {ctrlKey:true} : {metaKey:true}
    const dangerous = () => calls.filter(c=>["share","copy","keep"].includes(c))
    const interrupt = () => {
      switch (pick(tc,["blur","hidden","cancel","escape","keyup"])) {
      case "blur": signal("blur"); break
      case "hidden":
        document.hidden = true
        document.dispatchEvent(new Event("visibilitychange"))
        signal("inkcommand","share")
        document.hidden = false
        document.dispatchEvent(new Event("visibilitychange"))
        break
      case "cancel": signal("inkcommand","cancel"); break
      case "escape": key("Escape"); break
      case "keyup": dispatch("keyup",command); break
      }
    }
    // No deliberate action in the prefix, even if stale modifier bits or
    // repeat events survive a trip to another app.
    for (let n=int(tc,1,12); n>0; n--) {
      key(command,pressed)
      key(pick(tc,["a","f","r","q","t","v"," ","ArrowDown"]),pressed)
      const shortcut = pick(tc,["Enter","k","K","c"])
      const blocked = pick(tc,[{repeat:true},{altKey:true},{isComposing:true}])
      key(shortcut,{...pressed,...blocked,shiftKey:shortcut==="c"})
      interrupt()
      key(command,{...pressed,repeat:true})
      key(shortcut,{...pressed,shiftKey:shortcut==="c"})
      key("Enter")
      assert.deepEqual(dangerous(),[])
    }
    // Regain focus and use exactly one of the real routes. Repeating a key
    // while held must never repeat the consent or promote Copy to Share.
    const [value,shiftKey,action] = pick(tc,[
      ["Enter",false,"share"],["Enter",true,"copy"],["c",true,"copy"],
      ["k",false,"keep"],["named",false,"share"]
    ])
    if (value==="named") signal("inkcommand","share")
    else {
      key(command,pressed)
      key(value,{...pressed,shiftKey})
      key(value,{...pressed,shiftKey,repeat:true})
      dispatch("keyup",value,pressed)
      dispatch("keyup",command)
    }
    assert.deepEqual(dangerous(),[action])
    tc.event(action)
    covered.add(action)
  })
  assert.deepEqual(covered,new Set(["share","copy","keep"]))
})
