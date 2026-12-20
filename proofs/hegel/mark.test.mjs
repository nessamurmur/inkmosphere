import assert from "node:assert/strict"
import test from "node:test"
import {permutations} from "@hegeldev/hegel/generators"
import {surface} from "../../portable/tests/surface.mjs"
import {cases,int,pick,frontend,withFrontend} from "./driver.mjs"

// Exercise the actual DOM binding. The oracle sees relative contact traces,
// elapsed time and proposal identities, never the recognizer's decisions.
test(`Hegel compares review marks, mixed contacts and changed proposals with ${frontend}`,async t=>{
  let elapsed=0
  t.mock.method(performance,"now",()=>elapsed)
  const observed=new Set()
  await withFrontend(oracle=>cases(17355,async tc=>{
    elapsed=0
    const n=pick(tc,[1,3])
    let current={}
    const {calls,touch,signal,canvas}=surface(true,true,()=>current)
    const move=(type,id,point=[0,0])=>{
      if(n===3)return touch(type,id,point)
      canvas.dispatchEvent(Object.assign(new Event("pointer"+type),{
        pointerId:1,pointerType:"mouse",button:2,buttons:type==="up"?0:2,
        clientX:230+point[0],clientY:270+point[1]
      }))
    }
    const tick=[[50,60],[99,0],[166,-54]]
    const path=pick(tc,[tick,tick,[[0,97],[141,97]],[[-63,5],[-110,3]],
      [[50,60],[151,-55]],[[50,60],[170,-47]],[[166,-54]],
      [[int(tc,32,102),int(tc,36,106)],[int(tc,140,162),int(tc,-62,-36)]],
      Array.from({length:int(tc,1,9)},()=>[int(tc,-115,170),int(tc,-58,110)])])
    const paths=Array.from({length:n},()=>path)
    if(n===3&&int(tc,0,5)===0)paths[int(tc,0,2)]=pick(tc,[tick,[[-112,2]],[[1,5]]])
    const order=tc.draw(permutations(paths.map((_,i)=>i)))
    const event=pick(tc,["none","none","none","none","swap","blur","cancel","reader","hide"])
    for(let i=0;i<n;i++)move("down",i)
    for(let i=0;i<n;i++)for(const sample of paths[i])move("move",i,sample)
    elapsed=pick(tc,[300,1100,1799,1800,int(tc,1000,2300)])
    if(event==="swap")current={}
    if(event==="blur")signal("blur")
    if(event==="reader")signal("inkexplore",true)
    if(event==="cancel")move("cancel",0)
    if(event==="hide")document.hidden=true
    const decisions=()=>calls.filter(c=>["keep","escape","share","startVoice","talkToChat","undo","redo","copy"].includes(c))
    for(const i of order){
      assert.deepEqual(decisions(),[])
      move("up",i,paths[i].at(-1))
    }
    const want=await oracle("mark",paths,elapsed,event!=="swap",["none","swap"].includes(event))
    assert.deepEqual(decisions(),[[],["keep"],["escape"]][want],`Mark disagrees with ${frontend}`)
    const result=["ignored","kept","discarded"][want]
    tc.event(result)
    observed.add(result)
  }))
  assert.deepEqual(observed,new Set(["ignored","kept","discarded"]))
})
