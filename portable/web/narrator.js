// The Android asset loader handles requests from the page, not its worker.
// Transfer the bundled files once and keep the session warm for replay.
let reader
export async function narrate(text,signal) {
  let files
  if(!reader){
    const assets=["reader.js","paper.wasm","runtime.wasm","english.bin","style.bin","words.json","vocab.json"]
    files=Object.fromEntries(await Promise.all(assets.map(async name=>{
      const response=await fetch("./"+name,{signal})
      if(!response.ok)throw Error("Missing voice file")
      return [name.split(".")[0],await response.arrayBuffer()]
    })))
    signal.throwIfAborted()
    const url=URL.createObjectURL(new Blob([files.reader],{type:"text/javascript"}))
    try{reader=new Worker(url,{type:"module"})}
    finally{URL.revokeObjectURL(url)}
    delete files.reader
  }
  return new Promise((resolve,reject)=>{
    const current=reader
    function done(samples) {
      clearTimeout(timer)
      signal.removeEventListener("abort",cancel)
      current.onmessage=current.onerror=null
      if(samples instanceof Float32Array&&samples.length>0){
        resolve(samples)
      }else{
        current.terminate()
        reader=null
        reject(Error("Local speech unavailable"))
      }
    }
    const cancel=()=>done(null)
    const timer=setTimeout(cancel,30000)
    current.onerror=cancel
    current.onmessage=event=>done(event.data)
    signal.addEventListener("abort",cancel,{once:true})
    current.postMessage({text,files},files?Object.values(files):[])
  })
}
