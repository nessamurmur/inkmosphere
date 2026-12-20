import assert from "node:assert/strict"
import test from "node:test"
import {cases,int,pick,wasm,withFrontend} from "./driver.mjs"

globalThis.window = {inkResources:{wasm:wasm()}}
globalThis.location = {search:"",hash:""}
const {engine} = await import("../../portable/web/engine.js")

test("Hegel compares region clipping with exact Quint intersections in both pen directions", async () => {
  const run = await engine()
  await withFrontend(oracle => cases(7108, async tc => {
    const x = int(tc,-3900000,3900000), y = int(tc,-3900000,3900000)
    const w = int(tc,4,250), h = int(tc,4,250)
    const region = [[x,y],[x+w,y+h]]
    const point = () => [x+int(tc,-450,450),y+int(tc,-450,450)]
    const half = int(tc,0,2) === 0
    const rise = int(tc,1,4096)
    const pts = half ? [[x-1,y],[x-1+2*rise,y+rise]] : [point(),point()]
    if (half) tc.event("half-unit intersection")
    const expected = await oracle("crop",pts,[x,y,x+w,y+h])
    if (!expected.length) tc.event("no intersection")
    if (pick(tc,[true,false])) region.reverse()
    for (const reverse of [false,true]) {
      const points = reverse ? pts.toReversed() : pts
      const event = {id:"line",base:0,change:{kind:"draw",points}}
      run({op:"load",events:[event]})
      const capture = () => run({op:"capture",region})
      if (!expected.length) {
        assert.throws(capture,/No ink in this area/)
      } else {
        assert.deepEqual(capture().ink.strokes,[{id:1,points:reverse?expected.toReversed():expected}],
          JSON.stringify({points,region}))
      }
    }
  }))
})
