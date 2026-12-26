import argparse
import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright
from phone import Fingers, title

BRIDGE = """
window.inkScreenReader=true
window.inkExample=true
window.readJobs=[]
window.webkit={messageHandlers:{
    journal:{postMessage:m=>window.storage(m)},
    announce:{postMessage:()=>Promise.resolve()},
    ink:{postMessage:data=>window.offer(data)},
    offlineSpeech:{postMessage:m=>m?.read
        ? new Promise((resolve,reject)=>window.readJobs.push({resolve,reject,text:m.read}))
        : window.speech(m)}
}}
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    page_file = Path(__file__).resolve().parent.parent/"ios/generated/index.html"
    rows, offers, calls, refusals, problems = [], [], [], [], []

    def storage(m):
        assert m["sample"]
        if m["op"] == "open":
            return json.dumps(rows)
        assert m["op"] == "replace" and set(m) == {"op", "sample", "contents"}
        fresh = json.loads(m["contents"])
        assert fresh[:-1] == rows and fresh[-1]["base"] == len(rows)
        rows[:] = fresh
        return True

    def speech(m):
        calls.append(m)
        if m == "start" and refusals:
            raise RuntimeError(refusals.pop())
        return "a simulated voice note" if m == "stop" else True

    with sync_playwright() as pw:
        browser = pw.chromium.launch(chromium_sandbox=True, headless=True, executable_path=args.chromium,
                                     args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 390,"height": 844}, has_touch=True, is_mobile=True)
            page.expose_function("storage", storage)
            page.expose_function("offer", lambda data: offers.append(base64.b64decode(data)))
            page.expose_function("speech", speech)
            origin = "https://paper.test/"
            def local(route):
                name = route.request.url.removeprefix(origin)
                if name not in ("index.html","paper.css","main.js"):
                    problems.append("unexpected request")
                    route.abort()
                    return
                route.fulfill(path=page_file.parent / name)
            page.route("**/*", local)
            page.on("pageerror", lambda e: problems.append(str(e)[:100]))
            page.add_init_script(BRIDGE)
            page.goto(origin+"index.html")
            title(page, "Paper ready")
            tap = Fingers(page)
            tap.chord(3, dy=-106)
            tap.chord(3, dy=105)
            assert not calls and not offers and len(rows) == 44
            print("PASS local bundle, simulated VoiceOver flag suppresses multi-touch commands")

            def command(name):
                page.evaluate("n=>window.dispatchEvent(new CustomEvent('inkcommand',{detail:n}))", name)
                page.wait_for_timeout(120)

            command("start")
            title(page, "Listening")
            command("cancel")
            command("start")
            page.evaluate("window.dispatchEvent(new Event('blur'))")
            page.wait_for_timeout(120)
            assert calls == ["start","cancel","start","cancel"] and not offers
            for reason, message in (("early", "Hold to talk after permission"),
                                    ("No audio input", "Microphone unavailable. Check permission and try again")):
                refusals.append(reason)
                command("start")
                title(page, message)
            print("PASS a first-use prompt asks for another hold and other refusals ask to check permission")
            command("start")
            command("stop")
            title(page, "Voice note ready")
            command("read")
            assert page.evaluate("readJobs[0].text") == "a simulated voice note"
            command("read")
            assert page.evaluate("readJobs.length") == 1
            title(page, "Voice note stopped")
            assert calls[-1] == "cancel"
            count = len(calls)
            command("read")
            page.evaluate("readJobs[0].reject(new Error('late cancellation'))")
            page.evaluate("readJobs[1].resolve(true)")
            title(page, "Voice note ready")
            command("read")
            page.evaluate("readJobs[2].reject(new Error('unavailable'))")
            title(page, "No offline voice available")
            assert len(calls) == count and not offers
            print("PASS readback cancellation, late rejection, natural completion and unavailable voice")
            command("share")
            title(page, "Choose where")
            assert len(offers) == 1 and offers[0].startswith(b"\x89PNG")
            (args.output/"mock.png").write_bytes(offers[0])
            print("PASS stubbed speech lifecycle, cancellation, focus loss, only explicit Share offers PNG")
            page.evaluate("window.dispatchEvent(new CustomEvent('inkexplore',{detail:false}))")
            tap.stroke([(55, 125), (78, 158), (195, 161)])
            page.wait_for_timeout(120)
            assert len(rows) == 45
            page.reload()
            title(page,"Paper ready")
            assert len(rows) == 45 and not problems, problems
            print("PASS WebAssembly replays 45 events from simulated native journal with no network requests")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
