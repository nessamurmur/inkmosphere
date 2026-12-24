"""Drive the packaged browser sheet and its real stdio entry point.

MCPorter (if provided) reads the project handoff. Canvas replies are deterministic
test inputs. No account, model service or agent credentials are used.
"""
import argparse
import base64
import contextlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from playwright.sync_api import expect, sync_playwright


def title(page, prefix, timeout=5500):
    expect(page).to_have_title(re.compile("^"+re.escape(prefix)), timeout=timeout)


def request(page):
    page.keyboard.press("Control+Enter")
    title(page, "Request copied")
    page.wait_for_timeout(150)
    text = page.evaluate("navigator.clipboard.readText()")
    token, = re.findall(r"share_id=([a-f0-9-]{36})", text)
    return token, text.replace(token, "[withheld]")


def copy_image(page, path):
    page.keyboard.press("Control+Shift+Enter")
    title(page, "Picture copied")
    data = page.evaluate("""async()=>{
        const [i]=await navigator.clipboard.read()
        const image=await i.getType("image/png")
        return Array.from(new Uint8Array(await image.arrayBuffer()))
    }""")
    path.write_bytes(bytes(data))


def gesture(page, points):
    page.mouse.move(*points[0])
    page.mouse.down()
    for point in points[1:]:
        page.mouse.move(*point)
    page.mouse.up()
    page.wait_for_timeout(95)


def circle(page, mid=230, radius=68):
    points = [(370+239*math.cos(i*math.pi/18), mid+radius*math.sin(i*math.pi/18))
              for i in range(37)]
    gesture(page, points)


def clocked_audio(page, wav):
    if wav is None:
        return None
    # On a busy host Chromium can skip 10 ms frames between its file-backed
    # input and the worklet. Give each comparison identical sample timing.
    # Keep the worklet, samples, Vosk and the application's result handling.
    encoded = base64.b64encode(wav.read_bytes()).decode("ascii")
    return page.evaluate_handle("""async encoded => {
        const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0))
        const offline = new OfflineAudioContext(1, 1, 16000)
        const audio = await offline.decodeAudioData(bytes.buffer)
        const original = AudioContext.prototype.createMediaStreamSource
        const clip = {complete: false}
        AudioContext.prototype.createMediaStreamSource = function(stream) {
            // Apply to one capture only. Future turns need the real device,
            // and an earlier completion must never release a later keypress.
            AudioContext.prototype.createMediaStreamSource = original
            const device = original.call(this, stream)
            if (device.mediaStream.getAudioTracks()[0].readyState !== "live")
                throw Error("microphone not active")
            const replay = this.createBufferSource()
            replay.buffer = audio
            replay.onended = () => { clip.complete = true }
            replay.start(this.currentTime + 0.032)
            return replay
        }
        return clip
    }""", encoded)


def wait_for_audio(page, clip):
    if clip is None:
        page.wait_for_timeout(4250)
        return
    try:
        page.wait_for_function("clip => clip.complete", arg=clip, polling=50, timeout=15000)
    finally:
        clip.dispose()


def speak(page, wav=None):
    clip = clocked_audio(page, wav)
    page.keyboard.down("v")
    title(page, "Listening")
    wait_for_audio(page, clip)
    page.keyboard.up("v")
    title(page, "Voice note ready", 65000)


@contextlib.contextmanager
def opened(opts, browser, sample, audio):
    folder = opts.output / ("example" if sample else "drawing")
    folder.mkdir(exist_ok=True)
    flags = ["--disable-background-networking", "--use-fake-device-for-media-stream"]
    if audio:
        flags.append("--use-file-for-fake-audio-capture=" + str(audio.resolve()) + "%noloop")
    with tempfile.TemporaryDirectory() as home:
        env = dict(PATH=os.environ["PATH"], HOME=home, TMPDIR=home)
        args = opts.program + ["--no-open", "--data", str(folder)]
        process = subprocess.Popen(args+(["--sample"] if sample else []), cwd=opts.binary.parent,
                                   env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for line in process.stdout:
                if "http://127.0.0.1" in line:
                    url = line.split()[-1]
                    break
            else:
                raise RuntimeError(process.stderr.read()[:200])
            engine = browser.chromium.launch(executable_path=opts.chromium, headless=not opts.headful,
                                             chromium_sandbox=True, args=flags)
            try:
                ctx = engine.new_context(viewport={"width": 1024, "height": 720})
                ctx.grant_permissions(["clipboard-read", "clipboard-write", "microphone"],
                                      origin="http://127.0.0.1:49837")
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)[:150]))
                page.goto(url)
                title(page, "Paper ready", 15000)
                assert page.locator("body > *").count() == page.locator("canvas").count() == 1
                yield page, folder, process
                assert not errors, errors
            finally:
                engine.close()
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)


def stdio(opts, tool, uid, **extra):
    cmd = [
        dict(id=1, method="initialize", params={"protocolVersion": "2025-06-18"}),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/call", params=dict(name=tool, arguments=dict(share_id=uid, **extra))),
    ]
    data = "".join(json.dumps(dict(jsonrpc="2.0", **r))+"\n" for r in cmd)
    result = subprocess.run(opts.program + ["mcp"], input=data, text=True, timeout=20,
                            capture_output=True, check=True, cwd=opts.binary.parent)
    init, reply = map(json.loads, result.stdout.splitlines())
    assert init["id"] == 1 and reply["id"] == 2
    return reply["result"]


def project(opts, page, folder, process):
    book = folder/"sample.paper"
    original = book.read_bytes()
    assert original.count(b"\n") == 44
    page.evaluate("navigator.clipboard.writeText('unchanged')")
    page.screenshot(path=folder/"sample.png")
    page.mouse.move(310,432)
    page.mouse.down(button="right")
    page.mouse.move(435,431,steps=6)
    page.mouse.up(button="right")
    title(page, "Playing")
    start = time.monotonic()
    for i, t in enumerate([.35, 1, 2.36, 4.08]):
        page.wait_for_timeout(max((t-time.monotonic()+start)*1000, 0))
        page.screenshot(path=folder/f"flow-{i}.png")
    page.keyboard.press("Space")
    if opts.wav:
        clip = clocked_audio(page, opts.wav if opts.recorder_clock else None)
        page.mouse.move(300,263)
        page.mouse.down(button="right")
        page.mouse.move(300,380,steps=6)
        title(page,"Listening")
        wait_for_audio(page, clip)
        page.mouse.up(button="right")
        title(page,"Voice note ready",65000)
    assert page.evaluate("navigator.clipboard.readText()") == "unchanged"
    assert book.read_bytes() == original
    print("PASS playback and optional voice with zero automatic clipboard writes or saves")
    uid, prompt = request(page)
    (folder/"request.txt").write_text(prompt)
    for word in ("worker", "client", "datastore", "retry 3"):
        assert word not in prompt.lower()
    result = stdio(opts, "read_sheet", uid)
    info = result["structuredContent"]
    if opts.wav:
        assert info["voice_note"] == "please implement the retry policy and run the tests", repr(info["voice_note"])
        assert info["voice_note"] in prompt
    (folder/"metadata.json").write_text(json.dumps(info, indent=2))
    png = base64.b64decode(result["content"][1]["data"])
    (folder/"drawing.png").write_bytes(png)
    ink = stdio(opts, "read_ink", uid)["structuredContent"]
    assert ink["scope"] == "sheet" and ink["revision"] == len(ink["strokes"]) == 44
    assert sum(len(s["points"]) for s in ink["strokes"]) == 491
    (folder/"ink.json").write_text(json.dumps(ink))
    if opts.mcporter:
        args = [opts.mcporter, "--config", "./mcporter.json", "call", "inkmosphere.read_sheet",
                "--no-oauth", "--args", json.dumps({"share_id": uid}), "--output", "json",
                "--save-images", str(folder/"received")]
        res = subprocess.run(args, capture_output=True, cwd=opts.binary.parent, timeout=40)
        assert res.returncode == 0 and json.loads(res.stdout) == info
        received, = (folder/"received").glob("*.png")
        assert received.read_bytes() == png
        print("PASS MCPorter independently read identical PNG and metadata through packaged stdio")
    copy_image(page, folder/"attachment.png")
    assert stdio(opts, "read_sheet", uid)["isError"]
    print("PASS all 44 paths and 491 points, attachment copied separately, old request revoked")
    page.mouse.move(565,410)
    page.mouse.down(button="right")
    page.mouse.move(430,410,steps=6)
    page.mouse.up(button="right")
    title(page,"Drag a rectangle")
    page.keyboard.press("Control+Enter")
    title(page, "Finish selecting")
    gesture(page, [(40,160), (295,320)])
    title(page, "Region selected")
    page.mouse.down(button="right")
    page.keyboard.press("Escape")
    page.mouse.up(button="right")
    page.wait_for_timeout(130)
    old, selected = request(page)
    assert "retry policy" not in selected
    cropped = stdio(opts, "read_ink", old)["structuredContent"]
    assert cropped["scope"] == "region" and len(cropped["strokes"]) == 9
    assert sum(len(s["points"]) for s in cropped["strokes"]) == 126
    image = stdio(opts, "read_sheet", old)
    assert "voice_note" not in image["structuredContent"]
    (folder/"region.png").write_bytes(base64.b64decode(image["content"][1]["data"]))
    fresh, _ = request(page)
    assert fresh != old and stdio(opts, "read_sheet", old)["isError"]
    assert stdio(opts, "read_ink", fresh)["structuredContent"] == cropped
    assert book.read_bytes() == original
    page.keyboard.press("Escape")
    page.wait_for_timeout(150)
    assert stdio(opts, "read_sheet", fresh)["isError"]
    print("PASS no stale voice, nine Client paths, retry exact, prior IDs revoked")
    if opts.recorder_clock and opts.wav and opts.line_wav:
        # Same page and recorder, new recording and a smaller selection.
        speak(page, opts.line_wav)
        follow, text = request(page)
        reply = stdio(opts, "read_sheet", follow)["structuredContent"]
        note = reply["voice_note"]
        assert note == "move this arrow to the right", note
        assert note in text and "retry policy" not in text
        assert stdio(opts, "read_ink", follow)["structuredContent"] == cropped
        assert book.read_bytes() == original
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        assert stdio(opts, "read_sheet", follow)["isError"]
        print("PASS second recording on the same page sent only the new words and selected ink")
    last, _ = request(page)
    assert stdio(opts, "read_ink", last)["structuredContent"] == cropped
    page.close()
    time.sleep(.25)
    assert stdio(opts, "read_sheet", last)["isError"]
    # The MCP subprocess must fail closed with no launcher.
    process.terminate()
    process.wait(timeout=5)
    assert stdio(opts, "read_sheet", last)["isError"]
    print("PASS closing the paper revoked the share. Unavailable launcher returned no image.")


def line_flow(opts, page, folder, process):
    book = folder/"page.paper"
    page.keyboard.type("quiet")
    page.evaluate("navigator.clipboard.writeText('unchanged')")
    gesture(page, [(182,230), (333,229), (461,233), (558,230)])
    gesture(page, [(182,470), (333,469), (461,473), (558,470)])
    page.wait_for_timeout(550)
    initial = book.read_bytes()
    assert initial.count(b"\n") == 2
    page.keyboard.press("l")
    circle(page, 350, 180)
    title(page, "Circle one complete line")
    page.keyboard.press("Control+Enter")
    title(page, "Finish selecting")
    assert page.evaluate("navigator.clipboard.readText()") == "unchanged"
    circle(page)
    title(page, "Write or dictate")
    page.keyboard.press("Control+Enter")
    title(page, "Write or dictate")
    assert page.evaluate("navigator.clipboard.readText()") == "unchanged"
    if opts.line_wav:
        speak(page, opts.line_wav if opts.recorder_clock else None)
    else:
        gesture(page, [(230,350),(380,350),(359,334),(380,350),(359,366)])
    old, prompt = request(page)
    first = stdio(opts, "read_sheet", old)
    info = first["structuredContent"]
    assert info["scope"] == "line" and info["stroke_id"] == 1
    if opts.line_wav:
        assert "right" in info["voice_note"], info["voice_note"]
        (folder/"dictation.txt").write_text(info["voice_note"])
    assert stdio(opts, "read_ink", old)["isError"]
    (folder/"selection.png").write_bytes(base64.b64decode(first["content"][1]["data"]))
    print("PASS ambiguous lasso and bare circle blocked. Deliberate line read excludes unrelated ink.")
    # Editing before the reply cancels the draft and revokes the old lease.
    gesture(page, [(710,380), (750,330), (810,390)])
    prior = dict(stroke_id=1, revision=2, read_id=info["read_id"], action="animate_arrow_right")
    assert stdio(opts, "propose_edit", old, **prior)["isError"]
    page.wait_for_timeout(300)
    assert book.read_bytes().count(b"\n") == 3
    page.keyboard.press("l")
    circle(page)
    gesture(page, [(230,350),(380,350),(359,334),(380,350),(359,366)])
    fresh, _ = request(page)
    meta = stdio(opts, "read_sheet", fresh)["structuredContent"]
    assert meta["stroke_id"] == 1 and meta["revision"] == 3
    proposal = dict(stroke_id=1, revision=3, read_id=meta["read_id"], action="animate_arrow_right")
    for wrong in [prior, {**proposal,"stroke_id":2}, {**proposal,"keep":True}]:
        assert stdio(opts, "propose_edit", fresh, **wrong)["isError"]
    before = book.read_bytes()
    assert not stdio(opts,"propose_edit",fresh,**proposal)["isError"]
    title(page,"Preview only")
    page.wait_for_timeout(660)
    page.screenshot(path=folder/"preview.png")
    assert book.read_bytes() == before
    print("PASS late, wrong-target and unsolicited Keep rejected. Deterministic preview saved nothing.")
    attempts = []
    def drop_first_ack(route):
        body = route.request.post_data_json
        if body.get("op") == "save" and body["event"]["change"]["kind"] == "animate_arrow_right":
            attempts.append(body["event"])
            if len(attempts) == 1:
                assert route.fetch().ok
                route.abort()
                return
        route.continue_()
    page.route("**/paper", drop_first_ack)
    page.keyboard.press("Control+k")
    title(page, "Motion kept")
    page.wait_for_timeout(300)
    after = book.read_bytes()
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert after.count(b"\n") == 4 and after.count(b"animate_arrow_right") == 1
    process.kill()
    process.wait(timeout=5)
    print("PASS explicit Keep retried the same event after a dropped response. One animation before forced restart.")


def reopen(opts, page, folder, process):
    book = folder/"page.paper"
    page.wait_for_timeout(730)
    page.screenshot(path=folder/"kept.png")
    assert book.read_bytes().count(b"animate_arrow_right") == 1
    page.keyboard.press("Control+z")
    page.wait_for_timeout(300)
    assert book.read_bytes().count(b"\n") == 5
    page.screenshot(path=folder/"restored.png")
    uid, _ = request(page)
    doc = stdio(opts, "read_ink", uid)["structuredContent"]
    assert [s["id"] for s in doc["strokes"]] == [1,2,3]
    page.keyboard.press("Escape")
    page.keyboard.press("Control+Shift+z")
    page.wait_for_timeout(300)
    page.keyboard.press("Control+z")
    page.wait_for_timeout(250)
    page.screenshot(path=folder/"restored-again.png")
    assert (folder/"restored.png").read_bytes() == (folder/"restored-again.png").read_bytes()
    print("PASS kept motion reopened, Undo restored three original paths, Redo then Undo restored pixels")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--headful", action="store_true", help="Use a disposable display and clipboard")
    parser.add_argument("--cpu", type=Path, help="Optional QEMU user-mode executable for a Linux target")
    parser.add_argument("--wav", type=Path)
    parser.add_argument("--line-wav", type=Path)
    parser.add_argument("--recorder-clock", action="store_true",
                        help="Schedule WAV samples on the recorder clock for cross-build comparisons")
    parser.add_argument("--mcporter")
    parser.add_argument("--only", choices=["sample","line"])
    opts = parser.parse_args()
    opts.output = opts.output.resolve()
    opts.binary = opts.binary.resolve()
    opts.program = ([str(opts.cpu.resolve())] if opts.cpu else []) + [str(opts.binary)]
    opts.output.mkdir(exist_ok=False)
    with sync_playwright() as browser:
        if opts.only != "line":
            with opened(opts, browser, True, opts.wav) as case:
                project(opts, *case)
        if opts.only != "sample":
            with opened(opts, browser, False, opts.line_wav) as case:
                line_flow(opts, *case)
            with opened(opts, browser, False, None) as case:
                reopen(opts, *case)


if __name__ == "__main__":
    main()
