import {android,mobile} from "./engine.js"
// No microphone is acquired or model opened until a push-to-talk gesture.
let context, model, current
const localSpeech=window.webkit?.messageHandlers?.offlineSpeech
export function tone(hz) {
  try {
    context ||= new AudioContext({sampleRate:16000})
    if (context.state==="suspended") context.resume().catch(()=>{})
    const o=context.createOscillator(), v=context.createGain()
    o.frequency.value=hz
    v.gain.value=.045
    v.gain.exponentialRampToValueAtTime(.0001,context.currentTime+.12)
    o.connect(v).connect(context.destination)
    o.start(); o.stop(context.currentTime+.13)
  } catch { /* Sound is optional for pen and keyboard. */ }
}
function timeout(promise,ms) {
  let timer
  return Promise.race([promise,new Promise((_,reject)=>{
    timer=setTimeout(()=>reject(Error("Local recognition timed out")),ms)
  })]).finally(()=>clearTimeout(timer))
}

async function loadModel() {
  const url=new URL("./model.tar.gz",location.href)
  if(!android)return Vosk.createModel(url.href,-1)
  // WebView intercepts bundled assets for the page, but not the Vosk worker.
  const archive=await fetch(url)
  if(!archive.ok)throw Error("Speech model unavailable")
  const blob=URL.createObjectURL(await archive.blob())
  try{return await Vosk.createModel(blob,-1)}
  finally{URL.revokeObjectURL(blob)}
}

async function decode(chunks,rate) {
  try {
    model ||= loadModel()
    const engine=await timeout(model,45000)
    const recognizer=new engine.KaldiRecognizer(rate)
    try {
      return await timeout(new Promise((resolve,reject)=>{
        const words=[]
        // Submit one buffer. A complete result may precede the final flush.
        let settle
        recognizer.on("error",()=>reject(Error("Could not recognize speech")))
        recognizer.on("result",({result})=>{
          if(result?.text) words.push(result.text)
          clearTimeout(settle)
          settle=setTimeout(()=>resolve(words.join(" ").trim()),160)
        })
        const pcm=new Float32Array(chunks.reduce((n,s)=>n+s.length,0))
        let pos=0
        for(const s of chunks){pcm.set(s,pos);pos+=s.length}
        recognizer.acceptWaveformFloat(pcm,rate)
        recognizer.retrieveFinalResult()
      }),30000)
    } finally {recognizer.remove()}
  } catch(err) { model=undefined; throw err }
}

function close(capture) {
  clearTimeout(capture.limit)
  if(capture.recorder?.state==="recording")capture.recorder.stop()
  capture.node?.disconnect()
  capture.input?.disconnect()
  capture.stream?.getTracks().forEach(track=>track.stop())
}
let worklet
export function listening() {return Boolean(current)}
export async function start(onNote,notify) {
  cancel()
  const capture={chunks:[],onNote,notify}
  current=capture
  try {
    tone(440)
    if(localSpeech) {
      capture.native=true
      await localSpeech.postMessage("start")
      if(current!==capture||capture.done)return
      capture.limit=setTimeout(()=>{if(current===capture)stop()},30000)
      notify("Listening")
      return
    }
    if(!navigator.mediaDevices?.getUserMedia)throw Error("No microphone available")
    const mic=await navigator.mediaDevices.getUserMedia({audio:true,video:false})
    capture.stream=mic
    if(current!==capture){close(capture);return}
    await context.resume()
    if(current!==capture){close(capture);return}
    if(mobile && typeof MediaRecorder!=="undefined") {
      // WebView worklets can load outside a wrapper's asset handler.
      // Keep the compressed clip in memory only until it has been decoded.
      const recorder=capture.recorder=new MediaRecorder(mic)
      capture.clip=new Promise(resolve=>{
        const parts=[]
        recorder.ondataavailable=event=>{if(event.data.size)parts.push(event.data)}
        recorder.onstop=()=>resolve(new Blob(parts,{type:recorder.mimeType}))
        recorder.onerror=()=>resolve(null)
      })
      recorder.start()
    }else{
      worklet ||= context.audioWorklet.addModule("./record.js")
      await worklet
      if(current!==capture){close(capture);return}
      capture.node=new AudioWorkletNode(context,"ink-recorder")
      capture.node.port.onmessage=e=>{if(current===capture && !capture.done)capture.chunks.push(e.data)}
      capture.input=context.createMediaStreamSource(mic)
      capture.input.connect(capture.node).connect(context.destination)
    }
    capture.limit=setTimeout(()=>{if(current===capture)stop()},30000)
    notify("Listening")
  } catch {
    close(capture)
    if(current===capture){current=null;notify("Microphone unavailable. Check permission and try again",true)}
  }
}
export async function stop() {
  const c=current
  if(!c || c.done)return
  c.done=true
  close(c)
  if(!c.native&&!c.clip&&!c.chunks.length) {current=null;c.notify("Hold to talk after permission",true);return}
  c.notify("Transcribing locally")
  try{
    if(c.clip){
      const clip=await timeout(c.clip,5000)
      if(current!==c)return
      if(!clip?.size)throw Error("No recording")
      const sound=await context.decodeAudioData(await clip.arrayBuffer())
      if(current!==c)return
      c.chunks.push(sound.getChannelData(0))
    }
    const words=c.native ? await timeout(localSpeech.postMessage("stop"),10000) :
      await decode(c.chunks,context.sampleRate)
    if(current!==c)return
    if(!words)throw Error("Nothing heard")
    c.onNote(words)
    c.notify("Voice note ready");tone(840)
    return true
  }catch{
    if(current===c)c.notify("No voice note. Try again",true)
  }finally{
    c.chunks.length=0
    if(current===c)current=null
  }
}
export function cancel(){
  if(current?.native)localSpeech.postMessage("cancel").catch(()=>{})
  if(current){close(current);current.chunks.length=0;current=null}
}
export function readBack(note) {
  if(note && localSpeech){localSpeech.postMessage({read:note}).catch(()=>tone(175));return}
  if(note && window.InkAndroid?.readBack){window.InkAndroid.readBack(note);return}
  const synth=window.speechSynthesis
  const speaker=synth?.getVoices().find(v=>v.localService&&v.lang.startsWith("en"))
  if (!speaker||!note){tone(175);return}
  const msg=new SpeechSynthesisUtterance(note)
  msg.voice=speaker
  synth.cancel();synth.speak(msg)
}
