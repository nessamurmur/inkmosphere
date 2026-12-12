// A reply uses a one-time share, never the transcript. Only a user gesture
// can fetch it. A cancelled request must stay quiet even if playback was
// still being prepared when the page lost focus.
export function player(api, notify) {
  let active=null
  function stop() {
    const run=active
    if(!run)return false
    active=null
    run.abort.abort()
    if(run.voice)window.speechSynthesis.cancel()
    if(run.audio)run.audio.close().catch(()=>{})
    return true
  }
  async function play(id) {
    if(stop()){notify("Reply stopped. A plays it again");return}
    if(!id||document.hidden)return
    const run=active={abort:new AbortController()}
    const ready=()=>active===run&&!document.hidden
    function finish(warning=false){
      if(active!==run)return
      stop()
      if(!document.hidden)notify(warning?"Read the reply in the original chat":"Reply ready. A plays it again",warning)
    }
    try {
      const synth=window.speechSynthesis
      const voice=synth?.getVoices().find(v=>v.localService===true&&/^en(-|$)/i.test(v.lang))
      if(!voice) {
        // Resume in the original gesture. A separate output never opens
        // the microphone or touches the recorder's audio graph.
        run.audio=new AudioContext()
        await run.audio.resume()
        if(!ready())return
      }
      const reply=await api("listen",{id,device:Boolean(voice)},run.abort.signal)
      if(!ready())return
      if(voice) {
        if(!reply.text||!synth.getVoices().includes(voice)||!voice.localService)throw Error()
        const msg=new SpeechSynthesisUtterance(reply.text)
        msg.voice=voice
        msg.lang=voice.lang
        msg.onend=()=>finish()
        msg.onerror=()=>finish(true)
        run.voice=msg
        synth.speak(msg)
      }else{
        const pcm=Uint8Array.from(atob(reply.pcm),c=>c.charCodeAt(0))
        if(!pcm.length||pcm.length%2||pcm.length>=960000)throw Error()
        const view=new DataView(pcm.buffer)
        const buffer=run.audio.createBuffer(1,pcm.length/2,16000)
        const data=buffer.getChannelData(0)
        for(let i=0;i<data.length;i++)data[i]=view.getInt16(2*i,true)/32768
        const src=run.audio.createBufferSource()
        src.buffer=buffer
        src.connect(run.audio.destination)
        src.onended=()=>finish()
        src.start()
      }
      if(ready())notify("Playing reply. Esc stops")
    }catch{finish(true)}
  }
  return {stop,play}
}
