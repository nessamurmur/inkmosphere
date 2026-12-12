"""Drive the linked paper launched by a real OpenCode plugin command.

The browser, existing test histories and model responses are disposable.
No clipboard transfer, external service, real chat or human recording is used.
"""
import argparse
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import time

from desktop import sync_playwright, title, speak


def check(opts, home, pw):
    (home/"project").mkdir()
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
    audio=home/"test.wav"
    shutil.copyfile(opts.audio/"voice.wav",audio)
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium", chromium_sandbox=True, headless=False,
        args=["--disable-background-networking", "--use-fake-device-for-media-stream",
              "--use-file-for-fake-audio-capture="+str(audio)+"%noloop"])
    web=browser.new_context(viewport={"width":1024,"height":720})
    web.grant_permissions(["microphone","clipboard-read","clipboard-write"],origin="http://127.0.0.1:49837")
    page=web.new_page()
    errors=[]
    page.on("pageerror",lambda e:errors.append(type(e).__name__))
    host=subprocess.Popen(["node",home/"check.mjs",opts.package.resolve(),"-",opts.output.resolve(),"connected"],
        cwd=home/"project",env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    seen=[]
    try:
        for line in host.stdout:
            if line.startswith("PASS"):
                print(line.strip())
            if not line.startswith("READY "):
                continue
            step=line.strip().split()[-1]
            seen.append(step)
            if step=="private":
                opened=home/"browser-url"
                for _ in range(100):
                    if opened.is_file() and opened.stat().st_size:break
                    time.sleep(.1)
                url=opened.read_text().strip()
                assert url.startswith("http://127.0.0.1:49837/#")
                page.goto(url)
                title(page,"Paper ready. Shift",16000)
                assert page.locator("body > *").count()==page.locator("canvas").count()==1
                page.evaluate("navigator.clipboard.writeText('no transfer')")
                page.screenshot(path=opts.output/"paper.png")
                page.keyboard.down("Shift")
                page.keyboard.down("v")
                title(page,"Listening")
                page.keyboard.press("Escape")
                page.keyboard.up("v")
                page.keyboard.up("Shift")
                title(page,"Recording cancelled")
                speak(page)
                page.wait_for_timeout(400)
            elif step=="speak":
                page.keyboard.down("Shift")
                page.keyboard.down("v")
                title(page,"Listening")
                page.wait_for_timeout(4250)
                page.keyboard.up("v")
                page.keyboard.up("Shift")
                title(page,"Queued in the linked chat",65000)
            elif step in ("offline","retry"):
                page.keyboard.press("Control+Enter")
                title(page,"Not sent" if step=="offline" else "Queued in the linked chat",14000)
            elif step=="finish":
                assert page.evaluate("navigator.clipboard.readText()")=="no transfer"
                print("PASS real foreground browser, synthetic mic, unchanged clipboard, only canvas in the page")
            else:
                raise ValueError("Unexpected stage")
            print(step,file=host.stdin,flush=True)
        assert host.wait(timeout=15)==0
        assert seen==["private","speak","offline","retry","finish"] and not errors
    finally:
        browser.close()
        if host.poll() is None:
            host.terminate()
            host.wait(timeout=15)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for name in ("package","tools","audio","output"):
        parser.add_argument(name,type=Path)
    opts=parser.parse_args()
    opts.output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as engine:
        check(opts,Path(tmp),engine)
