import {narrate} from "./narrator.js"
import {service} from "./runtime.js"

// Browser handles never cross into linear memory. The player in Blood
// decides which job can fetch, synthesize, speak, interrupt or finish.
export function player(api, notify) {
  const jobs = new Map()
  let call
  const apple = () => window.webkit?.messageHandlers?.offlineSpeech
  function step(event) {
    if (!call) call = service("paper_audio")
    return call({hidden:Boolean(document.hidden), audio:Boolean(window.AudioContext),
      worker:Boolean(window.Worker), apple:Boolean(apple()), event})
  }
  function release(job) {
    const run = jobs.get(job)
    if (!run) return
    jobs.delete(job)
    run.abort.abort()
    run.cancel?.()
    run.audio?.close().catch(()=>{})
  }
  function device(text, job, run, finish) {
    function ended(warning) {
      if (run.abort.signal.aborted) return
      // The device already stopped. A second cancel can interrupt a
      // recording that started while its completion was in flight.
      run.cancel = null
      finish(warning)
    }
    const local = apple()
    if (local) {
      run.cancel = () => local.postMessage("cancel").catch(()=>{})
      local.postMessage({read:text}).then(ok=>ended(ok!==true),()=>ended(true))
      return
    }
    if (window.InkAndroid?.readBack) {
      window.addEventListener("inkreadend",event=>{
        if (event.detail?.job === job) ended(event.detail.warning !== false)
      },{signal:run.abort.signal})
      run.cancel = () => window.InkAndroid.stopReadBack?.()
      if (window.InkAndroid.readBack(text,job) === false) ended(true)
      return
    }
    const synth = window.speechSynthesis
    const list = synth?.getVoices() ?? []
    const voices = list.map(v=>({lang:v.lang, local:v.localService===true, preferred:Boolean(v.default)}))
    const voice = list[step({op:"choose", voices}).voice]
    if (!voice) throw Error("No installed voice")
    const msg = new SpeechSynthesisUtterance(text)
    msg.voice = voice
    msg.lang = voice.lang
    msg.onend = () => finish(false)
    msg.onerror = () => finish(true)
    run.cancel = () => synth.cancel()
    synth.speak(msg)
  }
  async function perform(task, data) {
    const {job, op, text} = task
    if (!jobs.has(job)) jobs.set(job, {abort:new AbortController()})
    const run = jobs.get(job)
    const finish = warning => dispatch({op:"finish", job, warning})
    try {
      if (op === "resume") {
        try {
          run.audio = new AudioContext()
          await run.audio.resume()
        } catch {
          run.audio?.close().catch(()=>{})
          run.audio = null
        }
        return dispatch({op:"resumed", job, ok:Boolean(run.audio)})
      }
      if (op === "fetch") {
        const reply = await api("listen", {id:task.id, device:task.device}, run.abort.signal)
        return dispatch({op:"answer", job, text:reply.text ?? "", wav:Boolean(reply.wav)}, reply.wav)
      }
      if (op === "decode" || op === "synthesize") {
        let buffer
        try {
          if (op === "decode") {
            const wav = Uint8Array.from(atob(data),c=>c.charCodeAt(0))
            buffer = await run.audio.decodeAudioData(wav.buffer)
          } else {
            const samples = await narrate(text,run.abort.signal)
            buffer = run.audio.createBuffer(1,samples.length,24000)
            buffer.copyToChannel(samples,0)
          }
        } catch { buffer = null }
        return dispatch({op:"rendered", job, ok:Boolean(buffer)}, buffer)
      }
      if (op === "device") device(text,job,run,finish)
      if (op === "buffer") {
        const src = run.audio.createBufferSource()
        src.buffer = data
        src.connect(run.audio.destination)
        src.onended = () => finish(false)
        src.start()
      }
    } catch { finish(true) }
  }
  function dispatch(event,data) {
    const task = step(event)
    if (task.stop) release(task.stop)
    if (task.notice) notify(task.notice,task.warning)
    if (task.op !== "idle") return perform(task,data)
    return Boolean(task.stop)
  }
  const stop = (announce=false) => dispatch({op:"stop", announce})
  const play = id => dispatch({op:"listen", id:id || ""})
  const read = text => dispatch({op:"read", text:text || ""})
  function close() {
    stop()
    call?.close()
    call = null
  }
  return {stop,play,read,close,playing:()=>jobs.size !== 0}
}
