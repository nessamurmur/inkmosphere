"""Drive the linked paper launched by a real OpenCode plugin command.

The browser, existing test histories and model responses are disposable.
No clipboard transfer, external service, real chat or human recording is used.
"""
import argparse
import base64
import difflib
import json
import math
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time

from desktop import clocked_audio, gesture, speak, sync_playwright, title, wait_for_audio
from phone import Fingers


def secondary(page,points,interrupt=False):
    page.mouse.move(330,365)
    page.mouse.down(button="right")
    for x,y in points:
        page.mouse.move(330+x,365+y,steps=6)
    if interrupt:
        page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.mouse.up(button="right")


def touch_review(fingers,complete=True):
    base=[(240+65*i,300) for i in range(3)]
    fingers.down(base)
    for dx,dy in [(28,30),(55,58),(80,37),(110,0),(172,-60)]:
        fingers.move([(x+dx,y+dy) if complete or i!=2 else (x,y)
                      for i,(x,y) in enumerate(base)])
    fingers.up()


def listen(page,folder):
    # The bundled CPU voice must work even if the only system voice is online.
    question=(folder/"question.txt").read_text()
    assert question=="After three retries, should the worker send the failure back to the API?"
    page.evaluate("""()=>{
      window.samples=[]
      window.online=0
      const synth=window.speechSynthesis
      synth.getVoices=()=>[{lang:'en-US',localService:false}]
      synth.speak=()=>{window.online++}
      const start=AudioBufferSourceNode.prototype.start
      AudioBufferSourceNode.prototype.start=function(...args) {
        samples.push(this.buffer)
        return start.apply(this,args)
      }
    }""")
    matches=lambda r: r.request.method=="POST" and r.url.endswith("/paper") and r.request.post_data_json["op"]=="listen"
    page.keyboard.press("Control+k")
    page.wait_for_timeout(425)
    assert page.evaluate("samples.length+online")==0
    with page.expect_response(matches) as heard:
        page.keyboard.press("a")
    title(page,"Playing reply",35000)
    assert heard.value.json()=={"text":question}
    pcm=base64.b64decode(page.evaluate("""()=>{
      const [buffer]=samples
      if(buffer.sampleRate!==24000||buffer.numberOfChannels!==1)throw Error("Unexpected voice format")
      const body=Int16Array.from(buffer.getChannelData(0),x=>Math.min(1,Math.max(-1,x))*32767)
      const raw=new Uint8Array(body.buffer)
      let data=""
      for(let i=0;i<raw.length;i+=8192)data+=String.fromCharCode(...raw.subarray(i,i+8192))
      return btoa(data)
    }"""),validate=True)
    assert len(pcm)>48000
    # This exact line measured -26.5 and -23.7 dBFS RMS on the two host voices.
    level=page.evaluate("""()=>{
      const data=samples[0].getChannelData(0)
      return 10*Math.log10(data.reduce((sum,x)=>sum+x*x,0)/data.length)
    }""")
    assert -29<level<-21, f"Unexpected readback level {level} dBFS RMS"
    print(f"PASS reference reply level {level:.1f} dBFS RMS")
    page.keyboard.press("Escape")
    title(page,"Reply stopped")
    import wave
    with wave.open(str(folder/"question.wav"),"wb") as audio:
        audio.setparams((1,2,24000,0,"NONE",""))
        audio.writeframes(pcm)
    page.mouse.move(700,415)
    page.mouse.down(button="right")
    page.mouse.move(700,299,steps=6)
    page.mouse.up(button="right")
    title(page,"Playing reply",35000)
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    title(page,"Reply stopped")
    assert page.evaluate("samples.length===2 && samples.every(b=>b.length>24000) && !online")
    print("PASS local 24 kHz readback for one question. Key and mouse request playback. Escape and simulated focus loss stop.")


def job(folder, *command):
    return subprocess.run([sys.executable,"-B",*command],cwd=folder,timeout=90,
                          capture_output=True,text=True)


def worker(opts, home):
    # Start with a copy that retries once too often and too soon. Only the
    # client edits worker.py. The independent checks stay outside its project.
    reference=Path(__file__).resolve().parents[2]/"examples/worker"
    checkdir=home/"review"
    checkdir.mkdir()
    for file in reference.glob("*.py"):
        assert (opts.package/"example"/file.name).read_bytes()==file.read_bytes()
        shutil.copyfile(file,checkdir/file.name)
    original=(reference/"worker.py").read_text()
    before=original.replace("RETRIES = 3\nDELAY_NS = 2_000_000_000","RETRIES = 4\nDELAY_NS = 1_000_000_000")
    assert original!=before
    target=home/"project"/"worker.py"
    target.write_text(before)
    (checkdir/"worker.py").write_text(before)
    failed=job(checkdir,"-m","unittest")
    assert failed.returncode==1 and "FAIL:" in failed.stderr and "ERROR:" not in failed.stderr
    counterexample=job(checkdir,"check_model.py")
    assert counterexample.returncode==1 and "Shortest failing trace" in counterexample.stderr
    (opts.output/"worker-before.txt").write_text(failed.stderr.strip().splitlines()[-1]+"\n"+
        counterexample.stderr.strip().splitlines()[-1]+"\n")
    print("PASS the broken worker fails tests and has a finite-state counterexample")
    def inspect():
        after=target.read_text()
        assert after==original,"OpenCode edit did not produce the expected worker"
        diff="".join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                                           fromfile="a/worker.py",tofile="b/worker.py"))
        (opts.output/"worker.diff").write_text(diff)
        # Never run arbitrary agent output. Require exact reference bytes
        # above before putting that file beside the independent checks.
        (checkdir/"worker.py").write_text(after)
        log=[]
        suites=[["-m","unittest","-v"],["check_model.py"]]
        if opts.properties:suites.extend([["check_properties.py"],["prove.py"]])
        for suite in suites:
            result=job(checkdir,*suite)
            assert result.returncode==0, "Worker check failed: "+suite[0]
            log.append("$ python3 -B "+" ".join(suite)+"\n"+result.stdout+result.stderr)
        (opts.output/"worker-tests.txt").write_text("\n".join(log))
        print("PASS OpenCode read and edited only the two retry constants, then independent checks passed",len(suites))
    return inspect


def check(opts, home, pw):
    (home/"project").mkdir()
    if not opts.switch:
        inspect=worker(opts,home)
    (home/"node_modules").symlink_to(opts.tools.resolve()/"node_modules", target_is_directory=True)
    shutil.copyfile(Path(__file__).resolve().parents[2]/"proofs/opencode/check.mjs", home/"check.mjs")
    env = {k: os.environ[k] for k in ("PATH","LANG","DISPLAY","XAUTHORITY") if k in os.environ}
    env.update(HOME=str(home), TMPDIR=str(home), OPENCODE_DISABLE_AUTOUPDATE="1",
               OPENCODE_DISABLE_MODELS_FETCH="1", XDG_CURRENT_DESKTOP="X-Generic")
    for key in ("CONFIG_HOME","DATA_HOME","CACHE_HOME","STATE_HOME","RUNTIME_DIR"):
        path=home/key
        path.mkdir(mode=0o700)
        env["XDG_"+key]=str(path)
    # Capture only this disposable launch for an instrumented browser. The
    # production process, browser page, session, prompt and MCP tools are real.
    entry = home/"open"
    entry.write_text('#!/bin/sh\numask 077\nprintf "%s\\n" "$1" >"$HOME/browser-url"\n')
    entry.chmod(0o700)
    env.update(XDG_DATA_DIRS=env["XDG_DATA_HOME"], XDG_CONFIG_DIRS=env["XDG_CONFIG_HOME"],
               BROWSER=str(entry)+" %s")
    discovery=[]
    if opts.installed:
        args=[opts.package.resolve()/"inkmosphere","install","--project",home/"project"]
        for _ in range(2):
            result=subprocess.run(args,env=env,check=True,timeout=25,text=True,capture_output=True)
            assert "Verified the package" in result.stdout
        installation,=(home/".inkmosphere"/"versions").iterdir()
        assert (installation/"inkmosphere").is_file()
        assert not (home/"project"/"opencode.json").exists()
        discovery=["--installed"]
        print("PASS fresh install, installed stdio tools and repeat install. OpenCode must discover the project plugin.")
    if opts.switch:
        discovery.append("--switch")
    audio=home/"test.wav"
    shutil.copyfile(opts.audio/"voice.wav",audio)
    # Each turn can replace the contents of the same file.
    fixture=audio if opts.recorder_clock else None
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium", chromium_sandbox=True, headless=False,
        args=["--disable-background-networking", "--use-fake-device-for-media-stream",
              "--use-file-for-fake-audio-capture="+str(audio)+"%noloop"])
    web=browser.new_context(viewport={"width":1024,"height":720},has_touch=True)
    web.grant_permissions(["microphone","clipboard-read","clipboard-write"],origin="http://127.0.0.1:49837")
    page=web.new_page()
    fingers=Fingers(page)
    errors=[]
    reads=[]
    page.on("request",lambda r:reads.append(1) if r.method=="POST" and r.url.endswith("/paper") and
            r.post_data_json["op"]=="listen" else None)
    page.on("pageerror",lambda e:errors.append(type(e).__name__))
    host=subprocess.Popen(["node",home/"check.mjs",opts.package.resolve(),"-",opts.output.resolve(),"connected",*discovery],
        cwd=home/"project",env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    seen=[]
    sheets=home/"CONFIG_HOME"/"Inkmosphere"/"sheets"
    def reload():
        page.reload()
        title(page,"Paper ready. Shift",16000)
        page.wait_for_timeout(180)
    def frame(label):
        page.wait_for_timeout(80)
        return page.screenshot(path=opts.output/(label+".png"))
    def undo():
        page.keyboard.press("Control+z")
        page.wait_for_timeout(250)
        reload()
    def open_link():
        opened=home/"browser-url"
        for _ in range(100):
            if opened.is_file() and opened.stat().st_size:break
            time.sleep(.1)
        url=opened.read_text().strip()
        opened.unlink()
        assert url.startswith("http://127.0.0.1:49837/#")
        page.goto(url)
        title(page,"Paper ready. Shift",16000)
        assert page.locator("body > *").count()==page.locator("canvas").count()==1
    try:
        for line in host.stdout:
            if line.startswith("PASS"):
                print(line.strip())
            if not line.startswith("READY "):
                continue
            step=line.strip().split()[-1]
            seen.append(step)
            if opts.switch:
                open_link()
                if step=="original":
                    blank=frame("blank")
                    gesture(page,[(185,292),(420,292),(392,274),(420,292),(392,310)])
                    reload()
                    first=frame("original")
                    assert first!=blank
                elif step=="other":
                    assert frame("other-before")==blank,"A second chat inherited the first chat's drawing"
                    gesture(page,[(628,504),(629,346),(610,377),(629,346),(650,377)])
                    reload()
                    second=frame("other")
                    assert second not in (blank,first)
                elif step=="resume":
                    assert frame("original-return")==first
                elif step=="resume-other":
                    assert frame("other-return")==second
                else:
                    raise ValueError("Unexpected opening")
                page.goto("about:blank")
            elif step=="private":
                open_link()
                book,=sheets.rglob("sample.paper")
                page.evaluate("navigator.clipboard.writeText('no transfer')")
                plain=frame("paper")
                original=book.read_bytes()
                assert original.count(b"\n")==44
                page.keyboard.down("Shift")
                page.keyboard.down("v")
                title(page,"Listening")
                page.keyboard.press("Escape")
                page.keyboard.up("v")
                page.keyboard.up("Shift")
                title(page,"Recording cancelled")
                speak(page,fixture)
                page.wait_for_timeout(400)
            elif step=="speak":
                clip=clocked_audio(page,fixture)
                page.keyboard.down("Shift")
                page.keyboard.down("v")
                title(page,"Listening")
                wait_for_audio(page,clip)
                page.keyboard.up("v")
                page.keyboard.up("Shift")
                title(page,"Queued in the linked chat",65000)
            elif step=="repair":
                inspect()
            elif step in ("offline","region-offline","retry"):
                page.keyboard.press("Control+Enter")
                title(page,"Not sent" if step.endswith("offline") else "Reply ready",14000)
            elif step=="listen":
                assert not reads
                listen(page,opts.output)
                assert len(reads)==2 and book.read_bytes()==original
                assert frame("question")==plain
                print("PASS no playback on receipt, no automatic share or Keep, identical ink and journal")
            elif step=="draw":
                fingers.chord(2)
                fingers.chord(4)
                assert len(reads)==2
                fingers.stroke([(393,155),(981,585)])
                title(page,"Region selected")
                shutil.copyfile(opts.audio/"return.wav",audio)
                clip=clocked_audio(page,fixture)
                page.mouse.move(294,388)
                page.mouse.down(button="right")
                page.mouse.move(294,492,steps=6)
                title(page,"Listening")
                wait_for_audio(page,clip)
                page.mouse.move(436,492,steps=6)
                page.mouse.up(button="right")
                title(page,"Ink preview",65000)
                preview=frame("preview")
                assert preview!=plain and book.read_bytes()==original
            elif step=="discard":
                secondary(page,[(50,60),(175,-65)],interrupt=True)
                secondary(page,[(175,-65)])
                touch_review(fingers,complete=False)
                assert frame("interrupted-review")==preview and book.read_bytes()==original
                secondary(page,[(-112,0)])
                title(page,"Ink preview discarded")
                assert frame("discarded")==plain and book.read_bytes()==original
                print("PASS interrupted check, no bend and partial chord did nothing, a left drag discarded only the preview")
            elif step=="again":
                page.mouse.click(220,390,button="right")
                title(page,"Ink preview",16000)
                assert frame("second-preview")==preview and book.read_bytes()==original
            elif step=="keep":
                touch_review(fingers)
                title(page,"Ink kept")
                kept=frame("kept")
                saved=book.read_bytes()
                assert kept not in (plain,preview) and saved.startswith(original) and saved.count(b"\n")==45
                change=json.loads(saved.splitlines()[-1].split(b"\t")[-1])["change"]
                assert change["kind"]=="draw" and change["points"][0]==[610,461] and change["points"][-4]==[777,321]
                reload()
                assert frame("reopened")==kept
                fingers.chord(3,dx=-120)
                page.wait_for_timeout(250)
                reload()
                assert frame("restored")==plain
                assert book.read_bytes().count(b"\n")==46
                print("PASS private preview, discard and fresh retry, exactly one Keep, reopen and pixel-exact Undo")
                print("PASS simulated touch-only Keep and Undo, identical sheet after restart")
            elif step=="stale":
                page.keyboard.press("r")
                gesture(page,[(393,155),(981,585)])
                title(page,"Region selected")
                speak(page,fixture)
                page.keyboard.press("Control+Enter")
                title(page,"Queued in the linked chat")
            elif step=="correct":
                gesture(page,[(795,475),(846,475)])
                corrected=frame("correction")
                revised=book.read_bytes()
                assert corrected!=plain and revised.count(b"\n")==47
            elif step=="fresh":
                page.keyboard.press("Control+k")
                assert frame("after-late-reply")==corrected and book.read_bytes()==revised
                speak(page,fixture)
                page.keyboard.press("Control+Enter")
                title(page,"Ink preview",16000)
                assert frame("corrected-preview") not in (preview,corrected)
                assert book.read_bytes()==revised
            elif step=="restore":
                page.keyboard.press("Escape")
                title(page,"Ink preview discarded")
                assert frame("corrected-discard")==corrected
                undo()
                assert frame("underline-undone")==plain
            elif step=="line":
                shutil.copyfile(opts.audio/"line.wav",audio)
                fingers.chord(2,hold=True)
                page.wait_for_timeout(750)
                fingers.up()
                title(page,"Circle a connector")
                fingers.stroke([(681+53*math.cos(i*math.pi/18),239+37*math.sin(i*math.pi/18)) for i in range(37)])
                title(page,"Write or dictate")
                clip=clocked_audio(page,fixture)
                fingers.chord(3,dy=100,hold=True)
                title(page,"Listening")
                wait_for_audio(page,clip)
                fingers.move([(x+144,y) for x,y in fingers.positions])
                fingers.up()
                title(page,"Preview only",65000)
                assert book.read_bytes().count(b"\n")==48
                frame("moving-preview")
                print("PASS simulated two-finger hold, circle and three-finger spoken turn, no keyboard or saved edit")
            elif step=="finish":
                secondary(page,[(50,60),(175,-65)])
                title(page,"Motion kept")
                reload()
                motion=json.loads(book.read_bytes().splitlines()[-1].split(b"\t")[-1])["change"]
                assert motion["stroke_id"]==18
                assert frame("motion-reopened")!=plain
                undo()
                assert frame("motion-restored")==plain
                print("PASS agent proposal, Keep and reopen for just the circled arrow, Undo restores the exact page")
                assert page.evaluate("navigator.clipboard.readText()")=="no transfer"
                print("PASS real foreground browser, synthetic mic, unchanged clipboard, only canvas in the page")
            else:
                raise ValueError("Unexpected stage")
            print(step,file=host.stdin,flush=True)
        assert host.wait(timeout=15)==0
        if opts.switch:
            assert seen==["original","other","resume","resume-other"] and not errors
            journals=list(sheets.rglob("page.paper"))
            assert len(journals)==2 and all(p.read_bytes().count(b"\n")==1 for p in journals)
            print("PASS each chat opened a blank page, recovered its exact drawing and wrote its own journal")
            return
        assert seen==["private","speak","repair","offline","retry","listen","draw","discard","region-offline","again",
                      "keep","stale","correct","fresh","restore","line","finish"] and not errors
        if opts.installed:
            saved=book.read_bytes()
            settings=home/"project"/"opencode.json"
            before=settings.read_bytes()
            subprocess.run([installation/"inkmosphere","unlink","--project",home/"project"],
                           env=env,check=True,capture_output=True,timeout=15)
            assert not (home/"project"/".opencode"/"plugins"/"inkmosphere.js").exists()
            assert book.read_bytes()==saved and settings.read_bytes()==before
            print("PASS unlink left the journal and the project settings byte-identical")
    finally:
        browser.close()
        if host.poll() is None:
            host.terminate()
            host.wait(timeout=15)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    parser=argparse.ArgumentParser()
    parser.add_argument("--switch",action="store_true",help="Switch between two conversations without sending")
    parser.add_argument("--installed",action="store_true",help="Test automatic project discovery from a fresh native installation")
    parser.add_argument("--properties",action="store_true",help="Also run the worker's Hypothesis and Z3 checks")
    parser.add_argument("--recorder-clock",action="store_true",help="Schedule each WAV on the recorder's Web Audio clock")
    for name in ("package","tools","audio","output"):
        parser.add_argument(name,type=Path)
    opts=parser.parse_args()
    opts.output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as engine:
        check(opts,Path(tmp),engine)
