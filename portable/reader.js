// Runs in a dedicated worker. WebView can only read packaged files on
// the page, so the page transfers the model and runtime once, on demand.
import * as ort from "./ort.wasm.bundle.min.mjs"
import {pronounce} from "./english.js"

let session,words,vocab,styles
async function load(files) {
  ort.env.wasm.numThreads=1
  ort.env.wasm.wasmBinary=files.runtime
  const json=bytes=>JSON.parse(new TextDecoder().decode(bytes))
  words=json(files.words)
  vocab=json(files.vocab)
  styles=new Float32Array(files.style)
  Object.assign(words,{
    inkmosphere:"ˈɪŋkməsfˌɪɹ",opencode:"ˈOpən kˈOd",datastore:"dˈAtə stˌɔɹ",
    to:"tə",and:"ənd",of:"əv"
  })
  session=await ort.InferenceSession.create(new Uint8Array(files.english),{executionProviders:["wasm"]})
}

self.onmessage=async({data:{files,text}})=>{
  try{
    if(files)await load(files)
    const phones=pronounce(text,words)
    const ids=[0,...Array.from(phones,c=>vocab[c]),10,0]
    // One 256-float voice vector per sequence length, including pause tokens.
    const end=ids.length*256
    if(!phones||end>styles.length)throw Error("Unsupported utterance")
    const output=await session.run({
      input_ids:new ort.Tensor("int64",BigInt64Array.from(ids,BigInt),[1,ids.length]),
      style:new ort.Tensor("float32",styles.subarray(end-256,end),[1,256]),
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
