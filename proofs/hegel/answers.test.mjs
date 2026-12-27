import "../../portable/tests/runtime.mjs"
import test from "node:test"
import assert from "node:assert/strict"
import {setImmediate as settle} from "node:timers/promises"
import {player} from "../../portable/web/answers.js"
import {cases,int,pick,frontend,withFrontend} from "./driver.mjs"

const PLAY=0,STOP=1,LOADED=2,ENDED=3

test(`Hegel compares on-demand answers, replay and delayed callbacks with ${frontend}`,async()=>{
  await withFrontend(oracle=>cases(17354,async tc=>{
    const events=[],observed=[],jobs=[]
    const local={lang:"en-CA",localService:true},online={lang:"en-CA",localService:false}
    let starts=0,audible=false
    globalThis.window={speechSynthesis:{
      getVoices:()=>[online,local],
      speak(message) {
        assert.equal(message.voice,local)
        const job=jobs[Number(message.text)-1]
        assert.ok(!job.signal.aborted)
        job.message=message
        audible=true
        starts++
      },
      cancel(){audible=false}
    }}
    globalThis.document={hidden:false}
    globalThis.SpeechSynthesisUtterance=class {constructor(text){this.text=text}}
    const listener=player((op,args,signal)=>{
      assert.equal(op,"listen")
      assert.deepEqual(args,{id:"the-link",device:true})
      return new Promise((resolve,reject)=>jobs.push({resolve,reject,signal}))
    },()=>{})
    async function run(event,k=0) {
      events.push([event,k])
      const job=jobs[k-1]
      if(event===PLAY)void listener.play("the-link")
      if(event===STOP)listener.stop()
      if(event===LOADED)job?.resolve({text:String(k)})
      if(event===ENDED){
        if(job?.message)job.message.onend()
        else job?.reject(Error("delayed failure"))
      }
      await Promise.resolve()
      observed.push([jobs.length,audible,starts])
    }
    for(const event of [[PLAY],[STOP],[PLAY],[LOADED,1],[LOADED,2],[PLAY],[PLAY],[LOADED,3],[ENDED,2]])await run(...event)
    for(let left=int(tc,5,40);left>0;left--){
      const event=pick(tc,[PLAY,PLAY,PLAY,STOP,LOADED,LOADED,ENDED])
      await run(event,event<LOADED?0:pick(tc,[int(tc,1,jobs.length),jobs.length]))
    }
    await settle()
    const expected=await oracle("playback",events)
    assert.deepEqual(observed,expected)
    listener.close()
  }))
})
