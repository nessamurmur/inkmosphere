"""Replay Chromium touch input on assets taken from a signed Android APK.

The Android bridge and microphone are simulated. The drawing, media recorder,
recognizer, event storage, gesture code, playback and exported PNGs run here.
No emulator or remote page. Every resource is fulfilled from the APK.
"""
import argparse
import base64
import json
from pathlib import Path
import re
import shutil
import zipfile
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ORIGIN = "https://appassets.androidplatform.net"
POLICY = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self' blob: data:; "
          "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
TYPES = dict(js="text/javascript", html="text/html", wasm="application/wasm",
             gz="application/gzip", bin="application/octet-stream", css="text/css", json="application/json")
BRIDGE = """
window.files = []
window.spoken = []
window.tracks = []
window.InkAndroid = {
  offer(data){files.push(data);return true},
  readBack(){throw Error("Unexpected fallback to device voice")}
}
const post=Worker.prototype.postMessage
Worker.prototype.postMessage=function(message,...args){
  if(typeof message?.text==="string")spoken.push(message.text)
  return post.call(this,message,...args)
}
window.readbacks=0
const start=AudioBufferSourceNode.prototype.start
AudioBufferSourceNode.prototype.start=function(...args){
  if(this.buffer.sampleRate===24000&&this.buffer.getChannelData(0).some(n=>Math.abs(n)>.01))readbacks++
  return start.apply(this,args)
}
const get = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
navigator.mediaDevices.getUserMedia = async constraints => {
  const mic = await get(constraints)
  tracks.push(...mic.getTracks())
  return mic
}
"""


def title(page, message, timeout=5000):
    expect(page).to_have_title(re.compile("^" + re.escape(message)), timeout=timeout)


class Fingers:
    def __init__(self, page):
        self.page = page
        self.device = page.context.new_cdp_session(page)
        self.positions = []

    def event(self, kind, points):
        self.device.send("Input.dispatchTouchEvent", {
            "type": "touch" + kind,
            "touchPoints": [dict(id=i+1, x=x, y=y) for i, (x, y) in enumerate(points)],
        })

    def down(self, points):
        self.positions = points
        self.event("Start", points)

    def move(self, points):
        self.positions = points
        self.event("Move", points)

    def up(self):
        self.event("End", [])
        self.page.wait_for_timeout(85)

    def stroke(self, points):
        self.down(points[:1])
        for point in points[1:]:
            self.move([point])
        self.up()

    def chord(self, count, dx=0, dy=0, hold=False):
        base = [(154 + i*44, 400) for i in range(count)]
        self.down(base)
        if dx or dy:
            for i in range(1, 5):
                self.move([(x+dx*i/4, y+dy*i/4) for x, y in base])
        if not hold:
            self.up()

    def share(self, path):
        calls = self.page.evaluate("files.length")
        self.chord(3, dy=-120)
        title(self.page, "Choose where to attach")
        assert self.page.evaluate("files.length") == calls+1
        path.write_bytes(base64.b64decode(self.page.evaluate("files.at(-1)")))


def readback(page, count=1):
    title(page, "Reading voice note", 35000)
    assert page.evaluate("readbacks") == count
    return page.evaluate("spoken.at(-1)")


def schedule(page, wav):
    """Feed one WAV to a real MediaRecorder on the Web Audio clock."""
    if wav is None:
        return None
    return page.evaluate_handle("""async encoded => {
        const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0))
        const context = new AudioContext({sampleRate: 48000})
        const source = context.createBufferSource()
        source.buffer = await context.decodeAudioData(bytes.buffer)
        const output = context.createMediaStreamDestination()
        output.channelCount = 1
        source.connect(output)
        const clip = {complete: false, stopped: false}
        source.onended = () => { clip.complete = true }
        const Recorder = window.MediaRecorder
        window.MediaRecorder = class extends Recorder {
            constructor(mic, ...options) {
                window.MediaRecorder = Recorder
                super(output.stream, ...options)
                clip.device = mic.getAudioTracks()[0]
                if (clip.device.readyState !== "live") throw Error("Inactive test microphone")
                this.addEventListener("stop", async () => {
                    output.stream.getTracks().forEach(t => t.stop())
                    await context.close()
                    clip.stopped = true
                }, {once: true})
            }
            start(...args) {
                super.start(...args)
                context.resume()
                source.start(context.currentTime + 0.032)
            }
        }
        return clip
    }""", base64.b64encode(wav.read_bytes()).decode("ascii"))


def wait_for_clip(page, clip, milliseconds):
    if clip is None:
        page.wait_for_timeout(milliseconds)
    else:
        page.wait_for_function("c => c.complete", arg=clip, polling=50, timeout=15000)


def recorded(page, clip):
    try:
        title(page, "Voice note ready", 65000)
        if clip is not None:
            page.wait_for_function("c => c.stopped && c.device.readyState === 'ended'",
                                   arg=clip, timeout=5000)
    finally:
        if clip is not None:
            clip.dispose()


def run(page, output, voice, clocked=None):
    page.goto(ORIGIN+"/index.html?sample")
    title(page, "Paper ready")
    tap = Fingers(page)
    assert page.locator("body > *").count() == page.locator("canvas").count() == 1
    page.screenshot(path=output/"sample.png")
    tap.chord(3)
    title(page, "Playing")
    page.wait_for_timeout(550)
    page.screenshot(path=output/"playing.png")
    tap.chord(3)
    title(page, "Playback stopped")
    tap.chord(3, dy=-42)
    tap.chord(3, dx=75, dy=-115)
    page.wait_for_timeout(1300)
    assert page.evaluate("files.length + tracks.length") == 0
    print("PASS touch play, stop, partial and diagonal gestures, pause. No recording or share.")
    if voice:
        clip = schedule(page, clocked)
        tap.chord(3, dy=116, hold=True)
        title(page, "Listening")
        wait_for_clip(page, clip, 4300)
        assert page.evaluate("tracks.length===1 && tracks[0].readyState==='live'")
        tap.up()
        recorded(page, clip)
        assert page.evaluate("tracks[0].readyState==='ended' && files.length===0")
        with page.expect_request("**/reader.js"):
            tap.chord(4)
        title(page, "Preparing voice note")
        tap.chord(4)
        title(page, "Voice note stopped")
        assert page.evaluate("!readbacks && !files.length")
        tap.chord(4)
        note = readback(page)
        assert note == "please implement the retry policy and run the tests", note
        tap.chord(4)
        title(page, "Voice note stopped")
        assert page.evaluate("readbacks===1")
        print("PASS four fingers cancelled preparation, replayed once and stopped the voice.")
        print("PASS deliberate talk, local recognition, stopped microphone, audible offline readback. No share.")
    tap.share(output/"whole.png")
    tap.chord(2)
    title(page, "Drag a rectangle")
    tap.stroke([(12, 330), (112, 411), (116, 418)])
    title(page, "Region selected")
    tap.share(output/"region.png")
    page.wait_for_timeout(100)
    tap.share(output/"retry.png")
    assert (output/"region.png").read_bytes() == (output/"retry.png").read_bytes()
    assert page.evaluate("files.length") == 3
    print("PASS explicit share once each, identical region retry.")
    if voice:
        tap.chord(3, dy=110, hold=True)
        title(page, "Listening")
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        tap.up()
        assert page.evaluate("tracks.every(t=>t.readyState==='ended') && files.length===3")
        print("PASS interrupted recording stopped on focus loss, no further dispatch.")
    page.goto(ORIGIN+"/index.html")
    title(page, "Paper ready")
    page.screenshot(path=output/"blank.png")
    tap.stroke([(40, 246), (170, 247), (323, 247), (293, 228), (323, 247), (293, 266)])
    page.wait_for_timeout(400)
    page.screenshot(path=output/"first.png")
    tap.chord(3)
    title(page, "Playing")
    tap.chord(3)
    for _ in range(3):
        tap.down([(95, 620), (218, 620)])
        tap.move([(95, 410), (218, 410)])
        tap.move([(95, 195), (218, 195)])
        tap.up()
    page.screenshot(path=output/"panned.png")
    assert (output/"panned.png").read_bytes() == (output/"blank.png").read_bytes()
    tap.stroke([(100, 140), (185, 140), (185, 195), (100, 195), (100, 140)])
    page.wait_for_timeout(1300)
    assert page.evaluate("files.length+tracks.length") == 0
    page.screenshot(path=output/"second.png")
    tap.chord(3, dx=-106)
    page.screenshot(path=output/"undo.png")
    assert (output/"undo.png").read_bytes() == (output/"blank.png").read_bytes()
    tap.chord(3, dx=105)
    page.screenshot(path=output/"redo.png")
    assert (output/"redo.png").read_bytes() == (output/"second.png").read_bytes()
    tap.share(output/"distance.png")
    page.reload()
    title(page, "Paper ready")
    page.screenshot(path=output/"reopen.png")
    assert page.evaluate("files.length+tracks.length") == 0
    tap.share(output/"reopened.png")
    assert (output/"distance.png").read_bytes() == (output/"reopened.png").read_bytes()
    print("PASS separate blank sheet, hand arrow, three pans beyond viewport, undo/redo, exact reopen.")


def named_commands(page, output, clocked=None):
    page.goto(ORIGIN+"/index.html?sample")
    title(page, "Paper ready")
    touch = Fingers(page)
    command = lambda name: page.evaluate(
        "name=>window.dispatchEvent(new CustomEvent('inkcommand',{detail:name}))",name)
    page.evaluate("window.dispatchEvent(new CustomEvent('inkexplore',{detail:true}))")
    page.evaluate("""window.prevented=0
    window.addEventListener('pointerdown',e=>{if(e.defaultPrevented)window.prevented++})""")
    touch.chord(3, dy=120)
    touch.chord(3, dy=-120)
    page.wait_for_timeout(200)
    assert page.evaluate("!prevented && !files.length && !tracks.length")
    print("PASS simulated exploration active, neither three-finger gesture intercepted.")
    clip = schedule(page, clocked)
    command("start")
    title(page, "Listening")
    wait_for_clip(page, clip, 4250)
    command("share")
    title(page, "Wait until")
    assert page.evaluate("!files.length && tracks.at(-1).readyState==='live'")
    command("stop")
    command("share")
    assert page.evaluate("!files.length && tracks.at(-1).readyState==='ended'")
    recorded(page, clip)
    command("read")
    note = readback(page)
    assert note == "please implement the retry policy and run the tests", note
    assert page.evaluate("!files.length")
    command("share")
    title(page, "Choose where to attach")
    assert page.evaluate("files.length") == 1
    result = base64.b64decode(page.evaluate("files.at(-1)"))
    (output/"accessible.png").write_bytes(result)
    assert result == (output/"whole.png").read_bytes()
    print("PASS named start, stop and readback. Share blocked while recording or transcribing. One explicit handoff.")
    for stop in ("cancel","blur"):
        command("start")
        title(page, "Listening")
        if stop == "cancel":
            command("cancel")
        else:
            page.evaluate("window.dispatchEvent(new Event('blur'))")
        title(page, "Recording cancelled")
        assert page.evaluate("tracks.every(t=>t.readyState==='ended') && files.length===1")
    print("PASS separate cancellation and focus loss with no new offers or active microphones.")


def follow_up(page, output, clocked=None):
    page.goto(ORIGIN+"/index.html?sample")
    title(page, "Paper ready")
    touch = Fingers(page)
    touch.chord(2)
    title(page, "Drag a rectangle")
    touch.stroke([(154, 338), (294, 410), (401, 512)])
    title(page, "Region selected")
    clip = schedule(page, clocked)
    touch.chord(3, dy=120, hold=True)
    title(page, "Listening")
    wait_for_clip(page, clip, 4400)
    touch.up()
    recorded(page, clip)
    assert page.evaluate("tracks[0].readyState==='ended' && !files.length")
    touch.chord(4)
    note = readback(page)
    (output/"dictation.txt").write_text(note)
    touch.share(output/"follow-up.png")
    print("PASS one cropped, dictated follow-up delivered to the simulated chooser")


def conversation(page, args, mic):
    from PIL import Image
    from sketches import late, undo

    page.goto(ORIGIN+"/index.html")
    title(page, "Paper ready")
    tap = Fingers(page)
    first, more, region = {"late":late, "undo":undo}[args.case]()
    received = json.loads((args.compare/"dialogue.json").read_text())["turns"]
    for i, label in enumerate(["ask","clarify"]):
        for stroke in (more if i else first):
            tap.stroke(stroke)
        if i:
            tap.chord(2)
            title(page, "Drag a rectangle")
            tap.stroke(region)
            title(page, "Region selected")
            shutil.copyfile(args.reply, mic)
        page.wait_for_timeout(450)
        assert page.evaluate("files.length") == i
        clip = schedule(page, mic if args.recorder_clock else None)
        tap.chord(3, dy=116, hold=True)
        title(page, "Listening")
        wait_for_clip(page, clip, 4300)
        tap.up()
        recorded(page, clip)
        tap.chord(4)
        assert page.evaluate("tracks.every(t=>t.readyState==='ended')")
        assert page.evaluate("files.length") == i
        text = readback(page, i+1)
        (args.output/(label+".txt")).write_text(text)
        tap.share(args.output/(label+".png"))
        with Image.open(args.output/(label+".png")) as offered, Image.open(args.compare/(label+".png")) as mcp:
            # Android centers the image above an additional voice caption.
            left = (offered.width - mcp.width)//2
            assert left >= 0 and offered.height > mcp.height
            ink = offered.crop((left,0,left+mcp.width,mcp.height))
            assert ink.convert("RGB").tobytes() == mcp.convert("RGB").tobytes()
        assert text == received[i]["voice_note"], (text, received[i]["voice_note"])
        print("PASS simulated tablet", label, "matches OpenCode ink pixels and dictated words")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("apk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--wav", type=Path, help="Synthetic test voice named in the instructions")
    parser.add_argument("--recorder-clock", action="store_true",
                        help="Schedule each test WAV into MediaRecorder using Web Audio")
    parser.add_argument("--follow-up", action="store_true", help="Replay a second, scoped request")
    parser.add_argument("--case", choices=["late","undo"])
    parser.add_argument("--reply", type=Path)
    parser.add_argument("--compare", type=Path, help="Desktop dialogue capture for this case")
    args = parser.parse_args()
    if args.recorder_clock and not args.wav:
        parser.error("--recorder-clock requires --wav")
    clocked = args.wav if args.recorder_clock else None
    if args.case and (args.follow_up or not all([args.wav, args.reply, args.compare])):
        parser.error("Use --case with --wav, --reply and --compare")
    args.output.mkdir(exist_ok=False)
    flags = ["--disable-background-networking", "--use-fake-device-for-media-stream"]
    mic = args.wav
    if args.case:
        mic = args.output/"synthetic.wav"
        shutil.copyfile(args.wav, mic)
    if mic:
        flags.append("--use-file-for-fake-audio-capture=" + str(mic.resolve()) + "%noloop")
    violations = []
    with zipfile.ZipFile(args.apk) as source, sync_playwright() as pw:
        def local(route):
            request = route.request
            if not request.url.startswith(ORIGIN+"/") or request.method != "GET":
                violations.append("nonlocal request")
                route.abort()
                return
            name = "assets"+urlsplit(request.url).path
            if name not in source.namelist():
                route.fulfill(status=404)
                return
            route.fulfill(content_type=TYPES[name.split(".")[-1]],
                          headers={"Content-Security-Policy": POLICY, "Cache-Control": "no-store"},
                          body=source.read(name))

        browser = pw.chromium.launch(headless=True, executable_path=args.chromium,
                                     chromium_sandbox=True, args=flags)
        try:
            viewport = {"width":1024, "height":720} if args.case else {"width":412, "height":845}
            ctx = browser.new_context(viewport=viewport, has_touch=True,
                                      is_mobile=True, service_workers="block")
            ctx.grant_permissions(["microphone"], origin=ORIGIN)
            ctx.route("**/*", local)
            ctx.add_init_script(BRIDGE)
            page = ctx.new_page()
            page.on("pageerror", lambda err: violations.append(str(err)[:160]))
            if args.case:
                conversation(page, args, mic)
            elif args.follow_up:
                if not args.wav:
                    parser.error("A follow-up needs a synthetic WAV")
                follow_up(page, args.output, clocked)
            else:
                run(page, args.output, args.wav, clocked)
                if args.wav:
                    named_commands(page, args.output, clocked)
            assert not violations, violations
            print("PASS APK resource replay with no nonlocal request or unhandled page error.")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
