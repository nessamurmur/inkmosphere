// All accepted edits and outgoing pixels come from the shared Blood engine.
export async function engine() {
  const bytes = window.inkResources
    ? Uint8Array.from(atob(window.inkResources.wasm),c=>c.charCodeAt(0))
    : await (await fetch("./paper.wasm")).arrayBuffer()
  const {instance} = await WebAssembly.instantiate(bytes)
  if (instance.exports.paper_new) return bloodEngine(instance.exports)
  const {memory,input,output,run} = instance.exports
  const encoder = new TextEncoder(), decoder = new TextDecoder()
  return command => {
    const bytes = encoder.encode(JSON.stringify(command))
    const start = input(bytes.length)
    new Uint8Array(memory.buffer,start,bytes.length).set(bytes)
    const length = run()
    const answer = JSON.parse(decoder.decode(new Uint8Array(memory.buffer,output(),length)))
    if (answer?.error) throw Error(answer.error)
    return answer
  }
}

// A call may grow memory. Build each view after allocation and copy the
// reply before releasing scratch space, including when parsing throws.
function bloodEngine(e) {
  e.__wasm_call_ctors?.()
  const session = e.paper_new()
  const encoder = new TextEncoder(), decoder = new TextDecoder("utf-8", {fatal:true})
  function scratch(n, use) {
    const ptr = e.blood_alloc(n,16) >>> 0
    if (!ptr) throw Error("Cannot allocate paper buffer")
    try { return use(ptr) }
    finally { e.blood_free(ptr,n) }
  }
  function run(command) {
    const bytes = encoder.encode(JSON.stringify(command))
    const n = scratch(bytes.length, ptr => {
      new Uint8Array(e.memory.buffer, ptr, bytes.length).set(bytes)
      return e.paper_run(session,ptr,bytes.length) >>> 0
    })
    if (!n) throw Error("No response from paper")
    const answer = scratch(n, ptr => {
      if ((e.paper_copy(session,ptr,n) >>> 0) !== n) throw Error("Incomplete paper response")
      return JSON.parse(decoder.decode(new Uint8Array(e.memory.buffer,ptr,n)))
    })
    if (answer?.error) throw Error(answer.error)
    return answer
  }
  run.close = () => e.paper_drop(session)
  return run
}

export function newID() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes,n=>n.toString(16).padStart(2,"0")).join("")
}

export const android = window.InkAndroid
export const apple = window.webkit?.messageHandlers?.ink
export const mobile = Boolean(android || apple)
export const touchHost = mobile || location.search.includes("touch")
export const linkedPhone = android?.linked?.() === true
const phoneReady=linkedPhone && new Promise(resolve=>{
  window.addEventListener("message",function receive(event){
    if(event.data!=="paper"||event.ports.length!==1)return
    window.removeEventListener("message",receive)
    const port=event.ports[0]
    const pendingPhoneReplies=[]
    port.onmessage=reply=>pendingPhoneReplies.shift()(reply.data)
    resolve(body=>new Promise(done=>{
      pendingPhoneReplies.push(done)
      port.postMessage(body)
    }))
  })
})
const fragment = location.hash.slice(1)
if (fragment && !mobile) {
  sessionStorage.setItem("paperKey",fragment)
  history.replaceState(null,"",location.pathname + location.search)
}
let tab, store, sample
export let connected=false
export async function api(op,fields = {},signal) {
  const body=JSON.stringify({op,tab,...fields})
  if(linkedPhone){
    const request=await phoneReady
    const data=JSON.parse(await request(body))
    if(data.error)throw Error(data.error)
    return data
  }
  const response = await fetch("/paper",{
    method:"POST",cache:"no-store",keepalive:op==="withdraw"||op==="close"||(op==="save"&&body.length<48000),
    headers:{"Content-Type":"application/json",
      "X-Inkmosphere":sessionStorage.getItem("paperKey") || ""},
    body,signal
  })
  const data = await response.json()
  if (!response.ok || data.error) throw Error(data.error || "Paper unavailable")
  return data
}

function request(req) {
  return new Promise((resolve,reject)=>{
    req.onsuccess=()=>resolve(req.result)
    req.onerror=()=>reject(req.error)
  })
}
async function phoneOpen() {
  const conn=indexedDB.open("paper-v1",1)
  conn.onupgradeneeded=()=> {
    for (const name of ["sample","drawing"])
      conn.result.createObjectStore(name,{keyPath:"base"})
  }
  const db=await request(conn)
  const name=sample?"sample":"drawing"
  store=mode=>db.transaction(name,mode)
  const events=await request(store("readonly").objectStore(name).getAll())
  return events
}
export async function save(event) {
  if(apple) return window.webkit.messageHandlers.journal.postMessage({op:"save",sample,event})
  if(linkedPhone)return api("save",{event})
  if (!mobile) {
    try{return await api("save",{event})}
    catch(err){
      // A dropped transport acknowledgement must use the same event ID.
      if(!(err instanceof TypeError))throw err
      return api("save",{event})
    }
  }
  const tx=store("readwrite")
  return new Promise((resolve,reject)=>{
    tx.oncomplete=resolve
    tx.onabort=()=>reject(tx.error || Error("Save failed"))
    tx.objectStore(sample?"sample":"drawing").add(event)
  })
}

export async function open() {
  let events
  if (apple) {
    sample=Boolean(window.inkExample)
    events=await window.webkit.messageHandlers.journal.postMessage({op:"open",sample})
  } else if (mobile && !linkedPhone) {
    sample=new URLSearchParams(location.search).has("sample")
    events=await phoneOpen()
  } else {
    const initial=await api("open")
    tab=initial.tab
    connected=initial.connected===true
    events=initial.events
    sample=initial.sample
  }
  if (sample) {
    const seed=window.inkResources?.example || await (await fetch("./sample.json")).json()
    // An interrupted first launch can only resume an exact sample prefix.
    if (events.length<seed.length && events.every((e,i)=>e.id===seed[i].id)) {
      for (const event of seed.slice(events.length)) {
        await save(event)
        events.push(event)
      }
    }
  }
  return events
}

export async function imageWithNote(picture) {
  const bytes=Uint8Array.from(atob(picture.png),b=>b.charCodeAt(0))
  const png=new Blob([bytes],{type:"image/png"})
  if (!picture.voice) return png
  const image=await createImageBitmap(png)
  const canvas=document.createElement("canvas")
  canvas.width=Math.max(image.width,740)
  const c=canvas.getContext("2d")
  c.font="30px sans-serif"
  const lines=[]
  for(const word of picture.voice.split(/\s+/)) {
    if(!lines.length || c.measureText(lines.at(-1)+" "+word).width>canvas.width-72) lines.push(word)
    else lines[lines.length-1]+=" "+word
  }
  canvas.height=image.height+108+42*lines.length
  c.fillStyle="white"
  c.fillRect(0,0,canvas.width,canvas.height)
  c.drawImage(image,(canvas.width-image.width)/2,0)
  image.close()
  const y=canvas.height-108-lines.length*42
  c.fillStyle="#0d756c";c.font="bold 22px sans-serif"
  c.fillText("VOICE NOTE",36,y+48)
  c.font="30px sans-serif";c.fillStyle="#202d3b"
  lines.forEach((line,i)=>c.fillText(line,36,y+92+i*42))
  return new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error("No image")),"image/png"))
}

export async function offer(picture,stillCurrent) {
  const file=await imageWithNote(picture)
  if(!stillCurrent()) return false
  if (mobile) {
    const reader=new FileReader()
    const data=await new Promise((resolve,reject)=>{
      reader.onload=()=>resolve(reader.result.split(",")[1])
      reader.onerror=reject
      reader.readAsDataURL(file)
    })
    if(!stillCurrent()) return false
    if(android) {
      if (!android.offer(data)) throw Error("Cannot attach the picture")
    }
    else await apple.postMessage(data)
  } else {
    await navigator.clipboard.write([new ClipboardItem({"image/png":file})])
  }
  return true
}
