"""Compare 0.5.1 and Blood iOS assets on WebKit on Linux. Native callbacks are simulated."""

import argparse
import base64
import json
import re
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path.cwd() / "tests/blood"))
from pixels import compare

BRIDGE = """
window.inkScreenReader=true
window.inkExample=true
window.calls=[]
window.readJobs=[]
window.webkit={messageHandlers:{
    journal:{postMessage:m=>window.storePaper(m)},
    announce:{postMessage:()=>Promise.resolve()},
    ink:{postMessage:data=>window.offer(data)},
    offlineSpeech:{postMessage:async m=>{
        window.calls.push(m)
        if (m?.read) return new Promise((resolve,reject)=>window.readJobs.push({resolve,reject,text:m.read}))
        return m==="stop"?"one test voice note":true
    }}
}}
"""


def exercise(browser, folder, variant, options):
    old = variant == "0.5.1"
    page_file = folder.resolve(strict=True) / "index.html"
    out = options.out / variant
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    offers = []
    errors = []
    logger = []

    def store(m):
        assert m["sample"]
        if m["op"] == "open":
            return rows.copy() if old else json.dumps(rows)
        if old:
            assert m["op"] == "save"
            assert m["event"]["base"] == len(rows)
            rows.append(m["event"])
        else:
            assert m["op"] == "replace"
            new = json.loads(m["contents"])
            assert new[:-1] == rows and new[-1]["base"] == len(rows)
            rows[:] = new
        return True

    page = browser.new_page(
        viewport={"width": 390, "height": 844},
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        device_scale_factor=2,
    )

    def only_local(request):
        url = request.url
        # Older WebKit also reports local in-memory blobs used for decoding PNGs.
        if not url.startswith(("data:", "blob:null/", page_file.parent.as_uri() + "/")):
            errors.append("unexpected request " + url[:60])

    # Block network requests even when the engine forbids offline file navigation.
    page.route(re.compile(r"^https?:"), lambda route: route.abort())
    page.on("request", only_local)
    page.on("pageerror", lambda e: errors.append(str(e)[:200]))
    page.on("console", lambda e: logger.append((e.type, e.text[:240], e.location)))
    page.expose_function("storePaper", store)
    page.expose_function("offer", lambda data: offers.append(base64.b64decode(data, validate=True)))
    page.add_init_script(BRIDGE)

    def command(what):
        page.evaluate("name=>window.dispatchEvent(new CustomEvent('inkcommand',{detail:name}))", what)
        page.wait_for_timeout(200)

    def frame(name):
        # The title confirms editor initialization. Wait for a painted frame as well.
        page.wait_for_function(
            """() => {
          const canvas = document.querySelector("canvas")
          if (!canvas || canvas.width !== 780 || canvas.height !== 1688) return false
          const pixels=canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data
          let ink=0, paper=0
          for (let i=0;i<pixels.length;i+=16) {
            if (pixels[i]<115) ink++
            if (pixels[i]>244) paper++
          }
          return ink>500 && paper>250000
        }""",
            timeout=12000,
        )
        page.evaluate(
            "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))"
        )
        # Read the backing store without asking the driver to inject print styles.
        data = page.evaluate("document.querySelector('canvas').toDataURL('image/png')")
        assert data.startswith("data:image/png;base64,")
        (out / (name + ".png")).write_bytes(base64.b64decode(data.split(",", 1)[1], validate=True))
        with Image.open(out / (name + ".png")) as image:
            assert sum(image.convert("L").histogram()[:145]) > 4000
        print("PASS", variant, name, "painted frame, title and picture", flush=True)

    def state(text):
        expect(page).to_have_title(re.compile("^" + re.escape(text)), timeout=12500)

    try:
        page.goto(page_file.as_uri())
        state("Paper ready")
        assert len(rows) == 44 and not offers
        assert page.locator("canvas").evaluate("el=>getComputedStyle(el).touchAction") == "auto"
        frame("open")
        print("PASS", variant, "opened 44 local example paths", flush=True)
        page.touchscreen.tap(75, 159)
        page.wait_for_timeout(250)
        assert len(rows) == 44 and not offers
        command("start")
        state("Listening")
        command("cancel")
        assert not offers and "cancel" in page.evaluate("calls")
        command("start")
        state("Listening")
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        page.wait_for_timeout(220)
        assert not offers and page.evaluate("calls.slice(-1)[0]") == "cancel"
        command("start")
        state("Listening")
        command("stop")
        state("Voice note ready")
        command("read")
        assert page.evaluate("readJobs[0].text") == "one test voice note"
        page.evaluate("readJobs[0].resolve(true)")
        page.wait_for_timeout(220)
        assert not offers
        command("share")
        state("Choose where")
        assert len(offers) == 1 and offers[0].startswith(b"\x89PNG")
        (out / "note.png").write_bytes(offers[0])
        print(
            "PASS",
            variant,
            "exploration flag, recording cancel, blur, transcript, readback and explicit offer",
            flush=True,
        )
        page.evaluate("window.dispatchEvent(new CustomEvent('inkexplore',{detail:false}))")
        assert page.locator("canvas").evaluate("el=>getComputedStyle(el).touchAction") == "none"
        page.mouse.move(55, 125)
        page.mouse.down()
        page.mouse.move(78, 158)
        page.mouse.move(195, 161)
        page.mouse.up()
        page.wait_for_timeout(350)
        assert len(rows) == 45 and rows[-1]["change"]["kind"] == "draw", len(rows)
        (out / "rows.json").write_text(json.dumps(rows, indent=2))
        frame("drawn")
        page.reload()
        state("Paper ready")
        page.wait_for_timeout(240)
        assert len(rows) == 45 and len(offers) == 1
        frame("reopened")
        command("share")
        state("Choose where")
        assert len(offers) == 2
        assert not errors, errors
        (out / "shared.png").write_bytes(offers[1])
        print(
            "PASS",
            variant,
            "pointer stroke, journal save, reload and new PNG without network access",
            flush=True,
        )
        assert not logger, logger
        return rows, offers
    finally:
        if errors or logger:
            print("Browser diagnostics", (errors + logger)[-6:], flush=True)
        page.close()


def cross(browser, folder, ver, other, opts):
    old = ver == "0.5.1"
    saved = list(other)
    before = list(other)
    pictures = []
    problems = []

    def store(m):
        assert m["sample"]
        if m["op"] == "open":
            return list(saved) if old else json.dumps(saved)
        if old:
            assert m["op"] == "save"
            assert m["event"]["base"] == len(saved)
            saved.append(m["event"])
        else:
            assert m["op"] == "replace"
            change = json.loads(m["contents"])
            assert change[:-1] == saved and change[-1]["base"] == len(saved)
            saved[:] = change
        return True

    page = browser.new_page(
        viewport={"width": 390, "height": 844},
        has_touch=True,
        is_mobile=True,
        service_workers="block",
        device_scale_factor=2,
    )
    page.on(
        "request",
        lambda r: problems.append(r.url[:60])
        if not r.url.startswith((folder.resolve().as_uri() + "/", "data:", "blob:null/"))
        else None,
    )
    page.route(re.compile(r"^https?:"), lambda route: route.abort())
    page.on("pageerror", lambda e: problems.append(str(e)[:120]))
    page.on("console", lambda m: problems.append(m.text[:160]) if m.type == "error" else None)
    page.expose_function("storePaper", store)
    page.expose_function("offer", lambda b: pictures.append(base64.b64decode(b, validate=True)))
    page.add_init_script(
        BRIDGE.replace(
            "m=>window.storePaper(m)",
            """m=>window.hold && m.op!=="open"
        ? new Promise((resolve,reject)=>{window.refuse=()=>reject(new Error("write refused"))})
        : window.storePaper(m)""",
        )
    )

    def title(value):
        expect(page).to_have_title(re.compile("^" + re.escape(value)), timeout=12000)

    def command(value):
        page.evaluate("op=>window.dispatchEvent(new CustomEvent('inkcommand',{detail:op}))", value)
        page.wait_for_timeout(220)

    def stroke(y):
        page.mouse.move(52, y)
        page.mouse.down()
        page.mouse.move(128, y + 58)
        page.mouse.move(214, y + 56)
        page.mouse.up()
        page.wait_for_timeout(250)

    def read():
        page.evaluate(
            "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))"
        )
        b = page.evaluate("document.querySelector('canvas').toDataURL('image/png')").split(",")[1]
        return base64.b64decode(b, validate=True)

    out = opts.out / ver
    try:
        page.goto((folder / "index.html").resolve().as_uri())
        title("Paper ready")
        assert saved == before
        assert read() == (out / "reopened.png").read_bytes()
        page.evaluate("window.dispatchEvent(new CustomEvent('inkexplore',{detail:false}))")
        stroke(607)
        assert saved[:-1] == before and saved[-1]["base"] == 45 and len(saved) == 46
        (out / "cross.json").write_text(json.dumps(saved, indent=2))
        page.reload()
        title("Paper ready")
        page.evaluate("window.dispatchEvent(new CustomEvent('inkexplore',{detail:false}))")
        previous = read()
        (out / "cross.png").write_bytes(previous)
        print(
            "PASS", ver, "opened the other build's 45 events, added one and reopened all 46", flush=True
        )
        page.evaluate("window.hold=true")
        stroke(252)
        page.wait_for_function("typeof window.refuse==='function'")
        pending = read()
        assert previous != pending
        command("start")
        title("Listening")
        assert page.evaluate("calls.at(-1)") == "start"
        page.evaluate("window.refuse()")
        title("Save failed")
        page.wait_for_timeout(150)
        stopped = page.evaluate("calls.at(-1)==='cancel'")
        print("Write refusal", ver, "stopped microphone callback", stopped, flush=True)
        assert len(saved) == 46 and not pictures
        if old:
            # Explicitly tidy up the original's outstanding simulated microphone.
            command("cancel")
        else:
            assert stopped
            expect(page.locator("#paper-status")).to_be_visible()
            assert page.locator("#paper-status").inner_text().startswith("Save failed")
            stroke(452)
            command("share")
            assert read() == pending and not pictures
            assert len(saved) == 46
            (out / "unsaved.png").write_bytes(pending)
            print(
                "PASS 0.6.0 retained the unsaved picture, displayed the error and declined edits and sharing",
                flush=True,
            )
        page.reload()
        title("Paper ready")
        assert len(saved) == 46 and read() == previous and not pictures
        print("PASS", ver, "only the 46 durable edits reappeared", flush=True)
        assert not problems, problems
        return saved, stopped
    finally:
        page.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prior", type=Path)
    p.add_argument("blood", type=Path)
    p.add_argument("out", type=Path)
    opts = p.parse_args()
    with sync_playwright() as pw:
        browser = pw.webkit.launch(headless=True, executable_path=pw.webkit.executable_path)
        print("WebKit", browser.version, flush=True)
        try:
            a, x = exercise(browser, opts.prior, "0.5.1", opts)
            b, y = exercise(browser, opts.blood, "0.6.0", opts)
            c, s0 = cross(browser, opts.prior, "0.5.1", b, opts)
            d, s1 = cross(browser, opts.blood, "0.6.0", a, opts)
            assert c[-1]["change"] == d[-1]["change"] and s1
            assert (opts.out / "0.5.1/cross.png").read_bytes() == (
                opts.out / "0.6.0/cross.png"
            ).read_bytes()
            print("PASS identical cross-version drawing after 46 events")
        finally:
            browser.close()
    assert a[:-1] == b[:-1] and a[-1]["change"] == b[-1]["change"]
    for name in ("open", "drawn", "reopened"):
        assert (opts.out / "0.5.1" / (name + ".png")).read_bytes() == (
            opts.out / "0.6.0" / (name + ".png")
        ).read_bytes()
    print("PASS identical opening, edited and reopened frames")
    print("PASS sample journal and new stroke match across both versions", flush=True)
    for kind, v, w in zip(["note", "saved drawing"], x, y, strict=True):
        score = compare(base64.b64encode(v), base64.b64encode(w))
        print(f"PASS same size and {score:.4%} overlap on {kind}", flush=True)
        assert score >= 0.98
