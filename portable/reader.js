// Runs in a dedicated worker. WebView can only read packaged files on
// the page, so the page transfers the model and runtime once, on demand.
import * as ort from "./ort.wasm.bundle.min.mjs"
import {session as bridge} from "./abi.mjs"

let session,reader,styles
async function load(files) {
  ort.env.wasm.numThreads=1
  ort.env.wasm.wasmBinary=files.runtime
  const json=bytes=>JSON.parse(new TextDecoder().decode(bytes))
  const {instance}=await WebAssembly.instantiate(files.paper)
  reader=bridge(instance.exports,"paper_english")
  const setup=reader({op:"load",words:json(files.words),vocab:json(files.vocab)})
  if(setup.error)throw Error(setup.error)
  styles=new Float32Array(files.style)
  session=await ort.InferenceSession.create(new Uint8Array(files.english),{executionProviders:["wasm"]})
}

self.onmessage=async({data:{files,text}})=>{
  try{
    if(files)await load(files)
    const speech=reader({op:"spoken",text})
    const clean=speech.text.normalize("NFKD").replace(/\p{M}/gu,"")
    const {ids,style,error}=reader({op:"pronounce",clean})
    if(error)throw Error(error)
    const output=await session.run({
      input_ids:new ort.Tensor("int64",BigInt64Array.from(ids,BigInt),[1,ids.length]),
      style:new ort.Tensor("float32",styles.subarray(style,style+256),[1,256]),
      speed:new ort.Tensor("float32",[1],[1])
    })
    const samples=output[session.outputNames[0]].data
    // Grace measured 7–9 dB louder than Ming and Kokoro on the same reply.
    // Trim 8 dB so a host outage doesn't cause a sudden jump in volume.
    for(let i=0;i<samples.length;i++)samples[i]*=.4
    self.postMessage(samples,[samples.buffer])
  }catch{
    self.postMessage(null)
  }
}
