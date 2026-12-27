import argparse
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from phone import Fingers, ORIGIN, POLICY, TYPES, title

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"portable"))
from sample import example_events

BRIDGE = """
window.accept=true
window.full=false
window.offers=[]
window.asked=[]
window.recorders=0
window.sounding=false
window.InkAndroid={
  offer(data){offers.push(data);return accept},
  readBack(text,job){asked.push({text,job});return accept}
}
window.Vosk={createModel:async()=>({KaldiRecognizer:class {
  on(name,run){this[name]=run}
  acceptWaveformFloat(){}
  retrieveFinalResult(){this.result({result:{text:"a simulated voice note"}})}
  remove(){}
}})}
window.MediaRecorder=class extends MediaRecorder {
  constructor(...options){
    super(...options)
    recorders++
    this.addEventListener("start",()=>{sounding=true})
  }
}
const add=IDBObjectStore.prototype.add
IDBObjectStore.prototype.add=function(row){
  const request=add.call(this,row)
  if(full)this.transaction.abort()
  return request
}
"""
ROWS = """async()=>{
  const db=await new Promise((resolve,reject)=>{
    const opening=indexedDB.open("paper-v1")
    opening.onsuccess=()=>resolve(opening.result)
    opening.onerror=()=>reject(opening.error)
  })
  const count=name=>new Promise((resolve,reject)=>{
    const rows=db.transaction(name).objectStore(name).count()
    rows.onsuccess=()=>resolve(rows.result)
    rows.onerror=()=>reject(rows.error)
  })
  try{return [await count("drawing"),await count("sample")]}
  finally{db.close()}
}"""


def assets():
    files = {path.name: path.read_bytes() for path in (ROOT/"portable/web").iterdir()}
    files["runtime.js"] = files["runtime.js"].replace(b"../../scripts/opencode/abi.mjs", b"./abi.js")
    files["abi.js"] = (ROOT/"scripts/opencode/abi.mjs").read_bytes()
    files["paper.wasm"] = Path(os.environ.get("INK_WASM", ROOT/"target/blood/paper.wasm")).read_bytes()
    files["sample.json"] = json.dumps(example_events()).encode()
    files["vosk.js"] = files["model.tar.gz"] = b""
    return files


def stored(page, *want):
    deadline = time.monotonic()+5
    while (rows := page.evaluate(ROWS)) != list(want):
        assert time.monotonic() < deadline, rows
        page.wait_for_timeout(50)


def command(page, name):
    page.evaluate("name=>window.dispatchEvent(new CustomEvent('inkcommand',{detail:name}))", name)


def journals(page):
    page.goto(ORIGIN+"/index.html")
    title(page, "Paper ready")
    Fingers(page).stroke([(100, 200), (200, 230), (300, 200)])
    stored(page, 1, 0)
    command(page, "share")
    title(page, "Choose where to attach")
    before = page.evaluate("offers")
    page.reload()
    title(page, "Paper ready")
    command(page, "share")
    title(page, "Choose where to attach")
    assert len(before) == 1 and page.evaluate("offers") == before
    print("PASS a drawing reopens from IndexedDB with the same picture")
    page.goto(ORIGIN+"/index.html?sample")
    title(page, "Paper ready")
    stored(page, 1, 44)
    Fingers(page).stroke([(100, 700), (200, 730), (300, 700)])
    stored(page, 1, 45)
    print("PASS the sample and the drawing keep separate journals")


def failed_save(page):
    page.goto(ORIGIN+"/index.html")
    title(page, "Paper ready")
    page.evaluate("full=true")
    Fingers(page).stroke([(100, 200), (200, 230), (300, 200)])
    title(page, "Save failed. Recent ink may be missing on disk.")
    stored(page, 0, 0)
    print("PASS an aborted transaction reports the failed save")


def note(page):
    page.goto(ORIGIN+"/index.html")
    title(page, "Paper ready")
    command(page, "start")
    title(page, "Listening")
    page.wait_for_function("()=>sounding", timeout=15000)
    command(page, "stop")
    title(page, "Voice note ready")
    assert page.evaluate("recorders") == 1
    print("PASS a MediaRecorder recording becomes a voice note")
    page.evaluate("accept=false")
    command(page, "read")
    title(page, "No offline voice available")
    page.evaluate("accept=true")
    command(page, "read")
    title(page, "Reading voice note")
    page.wait_for_function("()=>asked.length===2", timeout=5000)
    assert page.evaluate("asked.map(({text})=>text)") == ["a simulated voice note"]*2
    page.evaluate("""window.dispatchEvent(new CustomEvent("inkreadend",
        {detail:{job:asked[1].job,warning:false}}))""")
    title(page, "Voice note ready")
    print("PASS a refused readback ends and an accepted one ends with its voice")


def handoff(page):
    page.goto(ORIGIN+"/index.html?sample")
    title(page, "Paper ready")
    page.evaluate("accept=false")
    command(page, "share")
    title(page, "Cannot attach the picture")
    page.evaluate("accept=true")
    command(page, "share")
    title(page, "Choose where to attach")
    assert page.evaluate("offers.length") == 2
    print("PASS a refused share is reported and can be tried again")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    args = parser.parse_args()
    files, problems = assets(), []

    def local(route):
        url = route.request.url
        if not url.startswith(ORIGIN+"/"):
            problems.append("nonlocal request")
            route.abort()
            return
        name = urlsplit(url).path[1:]
        if name not in files:
            route.fulfill(status=404)
            return
        route.fulfill(content_type=TYPES[name.split(".")[-1]], body=files[name],
                      headers={"Content-Security-Policy": POLICY, "Cache-Control": "no-store"})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=args.chromium, chromium_sandbox=True,
                                     args=["--disable-background-networking",
                                           "--use-fake-device-for-media-stream"])
        try:
            for check in (journals, failed_save, note, handoff):
                context = browser.new_context(viewport=dict(width=412, height=845), has_touch=True,
                                              is_mobile=True, service_workers="block")
                context.grant_permissions(["microphone"], origin=ORIGIN)
                context.route("**/*", local)
                context.add_init_script(BRIDGE)
                page = context.new_page()
                page.on("pageerror", lambda error: problems.append(str(error)[:160]))
                check(page)
                context.close()
            assert not problems, problems
        finally:
            browser.close()


if __name__ == "__main__":
    main()
