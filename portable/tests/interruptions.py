"""Trigger late mic setup and decoding in a private, sandboxed browser.

Each request uses Chromium's fake microphone. For the late transcript,
schedule the WAV on the recorder's own Web Audio clock. The separate
desktop replay uses the Chromium capture clock end to end.
"""
import argparse
import base64
from pathlib import Path
from time import monotonic

from desktop import gesture, opened, request, stdio, sync_playwright, title


def clocked_audio(page, wav):
    # On a busy host Chromium can skip 10 ms frames between its file-backed
    # input and the worklet. Isolate the cancellation race from those gaps.
    # Keep the worklet, samples, Vosk and the application's result handling.
    encoded = base64.b64encode(wav.read_bytes()).decode("ascii")
    page.evaluate("""async encoded => {
        const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0))
        const offline = new OfflineAudioContext(1, 1, 16000)
        const audio = await offline.decodeAudioData(bytes.buffer)
        const original = AudioContext.prototype.createMediaStreamSource
        AudioContext.prototype.createMediaStreamSource = function(stream) {
            const device = original.call(this, stream)
            if (device.mediaStream.getAudioTracks()[0].readyState !== "live")
                throw Error("microphone not active")
            const replay = this.createBufferSource()
            replay.buffer = audio
            replay.onended = () => { window.fixtureComplete = true }
            replay.start(this.currentTime + 0.032)
            return replay
        }
    }""", encoded)


def exercise(args, browser):
    with opened(args, browser, True, args.wav) as (page, folder, _):
        original = (folder/"sample.paper").read_bytes()
        page.keyboard.press("r")
        gesture(page, [(40,160),(295,320)])
        title(page,"Region selected")
        page.evaluate("""async()=>{
            await navigator.clipboard.writeText("unchanged")
            window.tracks=[]
            const acquire=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
            navigator.mediaDevices.getUserMedia = async opts => {
                if(window.deny)throw new DOMException("Test denied","NotAllowedError")
                if(window.delay)await new Promise(resolve=>window.complete=resolve)
                const stream=await acquire(opts)
                tracks.push(...stream.getTracks())
                return stream
            }
            window.deny=true
            // Observe the real decoder finishing after cancellation without
            // injecting a speech result or relying on a fixed sleep.
            const load=Vosk.createModel
            Vosk.createModel=async (...args)=>{
                const engine=await load(...args)
                const Reader=engine.KaldiRecognizer
                Object.defineProperty(engine,"KaldiRecognizer",{value:class extends Reader {
                    on(name,receive){
                        if(name!=="result")return super.on(name,receive)
                        const queued=[]
                        window.finishLate=()=>{
                            window.released=true
                            queued.splice(0).forEach(receive)
                        }
                        return super.on(name,packet=>{
                            if(packet.result?.text)window.lateTranscript=packet.result.text
                            if(window.released)receive(packet)
                            else queued.push(packet)
                        })
                    }
                    remove(){
                        super.remove()
                        window.finished=true
                    }
                }})
                return engine
            }
        }""")

        def idle():
            assert page.evaluate("navigator.clipboard.readText()") == "unchanged"
            assert (folder/"sample.paper").read_bytes() == original
            assert page.evaluate("tracks.every(t=>t.readyState==='ended')")

        def until(predicate):
            deadline = monotonic() + 65
            while not page.evaluate(predicate):
                assert monotonic() < deadline, predicate
                page.wait_for_timeout(50)

        page.keyboard.press("v")
        title(page,"Microphone unavailable")
        idle()
        print("PASS simulated denial makes no clipboard, ink or audio change")
        for i, stop in enumerate(["Escape","release","blur"]):
            page.evaluate("()=>{window.deny=false;window.delay=true;window.complete=null}")
            page.keyboard.down("v")
            until("!!window.complete")
            if stop=="Escape":
                page.keyboard.press("Escape")
            elif stop=="blur":
                page.evaluate("window.dispatchEvent(new Event('blur'))")
            page.keyboard.up("v")
            page.evaluate("complete()")
            until(f"tracks.length==={i+1} && tracks.every(t=>t.readyState==='ended')")
            idle()
        print("PASS late capture after Escape, key release or blur immediately stops the fake device")

        if not args.device_clock:
            clocked_audio(page, args.wav)
        page.evaluate("window.delay=false")
        page.keyboard.down("v")
        title(page,"Listening")
        page.keyboard.press("Control+Enter")
        title(page,"Wait until the voice note")
        if args.device_clock:
            page.wait_for_timeout(4200)
        else:
            until("window.fixtureComplete === true")
        page.keyboard.up("v")
        title(page,"Transcribing locally")
        until("!!window.lateTranscript")
        page.keyboard.press("Control+Shift+Enter")
        title(page,"Wait until the voice note")
        idle()
        page.keyboard.press("Escape")
        title(page,"Recording cancelled")
        page.evaluate("finishLate()")
        until("window.finished")
        late = page.evaluate("window.lateTranscript")
        assert late == "please implement the retry policy and run the tests", repr(late)
        title(page,"Recording cancelled")
        idle()
        print("PASS neither recording nor delayed local transcription can dispatch a request or PNG")
        old, prompt = request(page)
        assert "dictated" not in prompt
        picture = stdio(args,"read_sheet",old)
        assert "voice_note" not in picture["structuredContent"]
        first = stdio(args,"read_ink",old)["structuredContent"]
        assert first["scope"]=="region" and len(first["strokes"])==9
        new, _ = request(page)
        assert old!=new and stdio(args,"read_sheet",old)["isError"]
        assert stdio(args,"read_ink",new)["structuredContent"] == first
        assert (folder/"sample.paper").read_bytes() == original
        print("PASS explicit keyboard retry kept the nine-stroke region, no late voice and no old ID")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("binary",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--wav",required=True,type=Path)
    parser.add_argument("--device-clock",action="store_true",help="Use Chromium's live capture timing throughout")
    args=parser.parse_args()
    args.output.mkdir(exist_ok=False)
    args.binary=args.binary.resolve()
    args.program=[str(args.binary)]
    args.headful=False
    with sync_playwright() as browser:
        exercise(args,browser)
