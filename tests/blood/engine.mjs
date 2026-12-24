// Public API differential. Compare the complete structured answers with
// the pinned release engine, then pass every PNG pair to the pixel test.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {once} from "node:events"

const [reference,candidate] = process.argv.slice(2)
globalThis.window = {}
globalThis.location = {hash:"",search:""}
const {engine} = await import("../../portable/web/engine.js")
const baseline = readFileSync(reference), bytes = readFileSync(candidate)
const module = await WebAssembly.compile(bytes)
assert.deepEqual(WebAssembly.Module.imports(module),[])
assert(WebAssembly.Module.exports(module).some(({name})=>name==="paper_run"))
const {legacy} = await import("./legacy.mjs")
const old = await legacy(baseline)
window.inkResources={wasm:bytes.toString("base64")}
const run = await engine()
let count=0, pictures=0, errors=0
function invoke(call,request){
  try {return call(request)}
  catch (error) {
    if (error.constructor !== Error) throw error
    return {error:error.message}
  }
}

async function compare(request, wire=false, pictureCase=request.op) {
  const a=invoke(old,request), b=invoke(run,request)
  count++
  if (wire) {
    assert(a.error && b.error, JSON.stringify({request,a,b}))
    errors++
    return
  }
  if (a?.png && b?.png) {
    assert.deepEqual(b.ink,a.ink)
    const pair = JSON.stringify([pictureCase,a.png,b.png])+"\n"
    if (!process.stdout.write(pair)) await once(process.stdout,"drain")
    pictures++
    return
  }
  assert.deepEqual(b,a,JSON.stringify(request).slice(0,256))
  if (b?.error) errors++
  return b
}

let seed=21038
function int(a,b) {
  seed=(Math.imul(1664525,seed)+1013904223)>>>0
  return a+Math.floor(seed/2**32*(b-a+1))
}
const draw = (points,base=0) => ({id:"π🖋"+base,base,change:{kind:"draw",points}})
const region = [[-14,-31],[87,40]]
const circle = [[-30,-50],[130,-50],[130,54],[-30,54],[-30,-50]]
for(const points of [
  [[0,0]], [[-4e6,4e6],[4e6,-4e6]], [[-4000,120],[6000,250]],
  [[0,0],[0,2],[100,5],[90,-9],[100,5],[90,19]],
  [[100,8],[90,-5],[100,8],[0,0],[0,30],[40,35]],
  [[1,1],[10,1],[20,12],[20,2],[80,0],[90,14],[85,20]],
  [[-500,-40],[100,1],[100,9],[-50,10],[65,30],[240,65]]
]) {
  for (const ps of [points,points.toReversed()]) {
    await compare({op:"load",events:[draw(ps)]})
    await compare({op:"capture"})
    await compare({op:"apply",event:{base:1,id:"motion",change:{kind:"animate_arrow_right",stroke_id:1}}})
    await compare({op:"capture"})
    await compare({op:"capture",region})
    await compare({op:"line",circle,note:[[[230,75],[258,52],[251,82]]]})
  }
}
for(let k=0;k<100;k++){
  const first = Array.from({length:int(2,15)},(_,i)=>[i*8,int(-42,42)])
  const events = [draw(first),draw([[149,200],[170,205]],1),draw([[80,100]],2)]
  await compare({op:"load",events})
  const note = [[[150,190],[161,224],[202,222]],[[234,85],[252,92]]]
  await compare({op:"circle",circle})
  await compare({op:"line",circle,note})
  if (k%5===0) await compare({op:"line",circle,note:[],voice:"explain this"})
  await compare({op:"line",circle,note:[],voice:" "})
  await compare({op:"capture",region})
  await compare({op:"preview_ink",region,points:[[0,0],[int(97,103),70]],revision:3})
  await compare({op:"preview_ink",points:[[0,0],[0,0]],revision:3})
  for (let i=0;i<35;i++){
    const at=[int(-15,118),int(-45,45)],offset=[int(-50,50),int(-40,40)]
    await compare({op:"erase",at,offset,scale:[0,-2,0.5,1,1.3,1.75,4,9][i%8]})
  }
  for (const action of ["animate_left_to_right","animate_arrow_right","unclear","unsupported"]){
    await compare({op:"keep",target:1,proposal:{stroke_id:1,action,revision:3}})
    await compare({op:"keep",target:1,proposal:{stroke_id:3,action,revision:3}})
    await compare({op:"keep",target:1,proposal:{stroke_id:1,action,revision:1}})
  }
  const motion={id:"M",base:3,change:{kind:"animate_arrow_right",stroke_id:1}}
  await compare({op:"apply",event:motion})
  await compare({op:"capture"})
  await compare({op:"capture",region})
  await compare({op:"load",events:[motion]})
  await compare({op:"undo"})
  // The invalid load was atomic, and this retry must still work.
  await compare({op:"apply",event:motion})
}

for(const points of [[], [[4e6+1,0]], [[-4e6,-4e6]], Array(16384).fill([7,7]), Array(16385).fill([1,1])]){
  await compare({op:"load",events:[draw(points)]})
}
for(const id of ["","🖋".repeat(16),"🖋".repeat(17),"tab\tline\n", "a\0b"]){
  await compare({op:"load",events:[{...draw([[7,8]]),id}]})
}
for(const req of [
  {op:"erase",at:[1,2,3],offset:[0,0],scale:1},
  {op:"capture",region:[[2,5]]}, {op:"capture",region:[[1,2,3],[4,5]]},
  {op:"apply",event:{...draw([[2,3]]),extra:1}},
  {op:"apply",event:draw([[0.5,3]])},
  {op:"keep",target:1,proposal:{stroke_id:1,action:"erase",revision:1}},
  {op:"keep",target:1,proposal:{stroke_id:1,action:"unclear",revision:1,keep:true}},
  {op:"send"}, {op:"load",events:[{...draw([[5,8]]),base:2**32}]}
]) await compare(req,true)
// The old unit variants silently ignored extra fields. Reject them as
// strictly as every other request, keeping the valid Undo and Redo unchanged.
for (const op of ["undo","redo"]) {
  assert(!invoke(old,{op,unexpected:true})?.error)
  assert.throws(()=>run({op,unexpected:true}),/Invalid paper request/)
  await compare({op})
}
// Sample widths on both sides of the one-pixel floor. On the two widest
// sheets the previous engine loses some almost-horizontal paths entirely.
for (const width of [8000000,85000,24000,12500,7355,5600,5200,4400,2000,900,760,15]) {
  const x = Math.round(width/2)
  const offsets = new Set([-1,0,0.00001,.13,.15,.25,.3,.5,.75,.9,1].map(slope=>Math.round(slope*x)))
  for (const y of offsets) {
    await compare({op:"load",events:[draw([[-x,-y],[x,y]])]})
    const blank = width >= 85000 && Math.abs(y) <= 40
    await compare({op:"capture"},false,blank ? "lost-horizontal" : "thin")
  }
}
// Sample smooth curves both sparsely and much more
// often than one point per output pixel. Exercise both axes, directions,
// large canvases and the handoff between the wide and one-pixel brushes.
const waves = [800000,72000,16000,5600,5400,4800,4000,2300,1750,1050,760,570,343,183,28]
// Preserve the original corpus first. The additional seeds include flat
// sampled waves on both axes, even when the ideal curve is not flat.
const seeds = [21038,0,1,17,20261224,314159265,338033112,12543,65535,1234567890,4294967295,983041,21039]
for (const start of seeds) {
  seed = start
  for (const width of waves) {
    for (const n of [2,3,8,15,51,110,320,800,1600,4800]) {
      const pts = []
      const amp=width*.05, phase=int(0,1000)/1000, cycles=int(1,4)
      for (let i=0;i<=n;i++) {
        const t = i/n
        const x = Math.round(t*width)
        const y = Math.round(amp*(Math.sin((phase+t*cycles)*2*Math.PI)+.21*Math.cos((phase+t*3)*4*Math.PI)))
        if (!pts.length || pts.at(-1)[0]!==x || pts.at(-1)[1]!==y) pts.push([x,y])
      }
      const flat = width>=72000 && pts.every(([,y])=>y===pts[0][1])
      const horizontal = int(0,1)
      const a = horizontal ? pts : pts.map(p=>p.toReversed())
      if (int(0,1)) a.reverse()
      const desc = flat ? (horizontal ? "lost-horizontal" : "lost-vertical") : `wave.${start}.${width}.${n}`
      await compare({op:"load",events:[draw(a)]})
      await compare({op:"capture"},false,desc)
    }
  }
  if (start===21038) assert(pictures===735 && count===6663)
}
assert(pictures===2535 && errors===1360 && count===10263)
console.error("PASS",count,"comparisons including",pictures,"pictures and",errors,"rejected requests")
run.close()
