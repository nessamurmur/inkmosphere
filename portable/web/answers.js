import {narrate} from "./narrator.js"

// Replies require a current share. A private note only enters the local player.
export function player(api, notify) {
  let active=null
  function stop(announce=false) {
    const run=active
    if(!run)return false
    active=null
    run.abort.abort()
    run.cancel?.()
    run.audio?.close().catch(()=>{})
    if(announce)notify(run.id?"Reply stopped":"Voice note stopped")
    return true
  }
  function device(text,run,finish) {
    const apple=window.webkit?.messageHandlers?.offlineSpeech
    if(apple){
      run.cancel=()=>apple.postMessage("cancel").catch(()=>{})
      apple.postMessage({read:text}).catch(()=>finish(true))
      return
    }
    if(window.InkAndroid?.readBack){
      run.cancel=()=>window.InkAndroid.stopReadBack?.()
      window.InkAndroid.readBack(text)
      return
    }
    const synth=window.speechSynthesis
    const choices=synth?.getVoices().filter(v=>v.localService===true&&/^en(-|$)/i.test(v.lang))
    const voice=choices?.find(v=>v.default)||choices?.[0]
    if(!voice)throw Error("No installed voice")
    const msg=new SpeechSynthesisUtterance(text)
    msg.voice=voice
    msg.lang=voice.lang
    msg.onend=()=>finish()
    msg.onerror=()=>finish(true)
    run.cancel=()=>synth.cancel()
    synth.speak(msg)
  }
  async function speak(id,note) {
    const run=active={id,abort:new AbortController()}
    const signal=run.abort.signal
    const ready=()=>active===run&&!document.hidden
    function finish(warning=false){
      if(active!==run)return
      stop()
      if(document.hidden)return
      if(id)notify(warning?"Read the reply in the original chat":"Reply ready",warning)
      else notify(warning?"No offline voice available":"Voice note ready",warning)
    }
    try {
      if(note&&window.webkit?.messageHandlers?.offlineSpeech){
        device(note,run,finish)
        return
      }
      if(window.AudioContext){
        // Resume in the user gesture, before waiting on a reply or the model.
        try{
          run.audio=new AudioContext()
          await run.audio.resume()
        }catch{
          run.audio?.close().catch(()=>{})
          run.audio=null
        }
        if(!ready())return
      }
      notify(id?"Preparing reply":"Preparing voice note")
      const reply=id?await api("listen",{id,device:!run.audio},signal):{text:note}
      if(!ready())return
      let buffer
      if(reply.wav){
        const wav=Uint8Array.from(atob(reply.wav),c=>c.charCodeAt(0))
        buffer=await run.audio.decodeAudioData(wav.buffer)
      }else{
        if(!reply.text)throw Error("Empty reply")
        if(run.audio&&window.Worker){
          try {
            const samples=await narrate(reply.text,signal)
            if(!ready())return
            buffer=run.audio.createBuffer(1,samples.length,24000)
            buffer.copyToChannel(samples,0)
          }catch{
            if(!ready())return
          }
        }
        if(!buffer)device(reply.text,run,finish)
      }
      if(!ready())return
      if(buffer){
        const src=run.audio.createBufferSource()
        src.buffer=buffer
        src.connect(run.audio.destination)
        src.onended=()=>finish()
        src.start()
      }
      notify(id?"Playing reply":"Reading voice note")
    }catch{finish(true)}
  }
  function play(id) {
    if(stop(true))return
    if(id&&!document.hidden)return speak(id)
  }
  function read(note) {
    if(active?.audio&&!active.id&&!active.cancel){stop(true);return}
    stop()
    if(note&&!document.hidden)return speak(null,note)
    notify("Record a voice note first",true)
  }
  return {stop,play,read}
}
