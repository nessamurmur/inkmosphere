import assert from "node:assert/strict"
import test from "node:test"
import {cases,int,pick,wasm,frontend,withFrontend} from "./driver.mjs"

globalThis.window = {inkResources:{wasm:wasm()}}
globalThis.location = {search:"",hash:""}
const {engine} = await import("../../portable/web/engine.js")

test(`Hegel checks cropped and whole sheet previews, one Keep and Undo against ${frontend}`, async () => {
  const run=await engine()
  const witnessed=new Set()
  await withFrontend(oracle=>cases(7111,async tc=>{
    const x=pick(tc,[-4000000,3999700,int(tc,-3900000,3900000)])
    const y=int(tc,-3900000,3900000)
    const w=int(tc,8,265), h=int(tc,8,265)
    const pair=[[x,y],[x+w,y+h]]
    const full=pick(tc,[true,false])
    const region=full?null:pick(tc,[pair,pair.toReversed()])
    const origin=full?[x-18,y-18]:[x,y]
    const size=full?[w+36,h+36]:[w,h]
    const kind=pick(tc,["stroke","stale","outside","empty","exact edge","one point","stroke"])
    const points=Array.from({length:int(tc,2,11)},()=>[int(tc,0,size[0]),int(tc,0,size[1])])
    const revision=kind==="stale"?2:1
    if(kind==="empty")points.fill(points[0])
    if(kind==="one point")points.length=1
    if(kind==="outside")points[1]=pick(tc,[[-1,0],[1,size[1]+1],[0,-1],[size[0]+1,1]])
    if(kind==="exact edge")points.splice(0,points.length,[0,0],size)
    const expected=await oracle("preview_ink",origin,size,revision,points)
    const stamp=[full?"sheet":"region",expected?"kept":"refused"].join(" ")
    tc.event(stamp)
    witnessed.add(stamp)
    const first={id:"mine",base:0,change:{kind:"draw",points:pair}}
    const start=run({op:"load",events:[first]})
    const offer=()=>run({op:"preview_ink",points,region,revision})
    const snap=()=>run({op:"capture",region}).ink
    const before=snap()
    assert.deepEqual(before.size,size)
    assert.ok(!Object.hasOwn(before,"origin"))
    if(!expected){
      assert.throws(offer,/proposal|picture|paper/)
      assert.deepEqual(snap(),before)
      return
    }
    const change=offer()
    assert.deepEqual(change,{kind:"draw",points:expected})
    assert.deepEqual(snap(),before)
    const event={id:"kept",base:1,change}
    const apply=()=>run({op:"apply",event})
    const kept=apply()
    assert.deepEqual(apply(),kept)
    assert.equal(kept.strokes.length,2)
    assert.deepEqual(kept.strokes[0],start.strokes[0])
    assert.equal(kept.revision,2)
    assert.throws(offer,/Stale/)
    assert.deepEqual(run({op:"load",events:[first,event]}),kept)
    const undone=run({op:"apply",event:{id:"undo",base:2,change:run({op:"undo"})}})
    assert.deepEqual(undone,{...start,revision:3})
    assert.throws(offer,/Stale/)
  }))
  assert.equal(witnessed.size,4)
})
