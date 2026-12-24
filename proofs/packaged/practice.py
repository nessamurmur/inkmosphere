"""Compare two self-contained practice files with identical gestures and fixed frame times."""

import argparse
import json
import sys
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path.cwd() / "site"))
from test_practice import draw, install_choices, review

PROBE = """
(() => {
  window.probeEvents=[]
  for (const type of ["pointerdown","pointermove","pointerup"]) {
    window.addEventListener(type,e=>{
      if (e.target.id!=="practice" || (type==="pointermove" && !e.buttons)) return
      if (type==="pointerdown") window.probeEvents=[]
      const {left,top,width,height}=e.target.getBoundingClientRect()
      window.lastBox=[left,top,width,height,scrollY]
      const local=[Math.round((e.clientX-left)*1024/width),Math.round((e.clientY-top)*600/height)]
      window.probeEvents.push({type,local,buttons:e.buttons})
    },true)
  }
})()
"""


def measure(browser, document, dest, source=None):
    # Use a fresh page. A reload can inherit the earlier download section's scroll.
    p = browser.new_page()
    origin = "https://practice.test/"
    problems = []
    requests = []
    raw = document.read_bytes()

    def local(route):
        url = route.request.url
        requests.append(url)
        if url != origin:
            route.abort()
        else:
            route.fulfill(content_type="text/html; charset=utf-8", body=raw)

    p.on("pageerror", lambda err: problems.append(str(err)[:140]))
    p.route("**/*", local)
    p.add_init_script(PROBE)
    p.goto(origin + "#paper")
    p.evaluate("""async()=>{await document.fonts.ready
        await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))) }""")

    # Firefox and WebKit round mouse inputs to whole CSS pixels. Set the
    # same display scale and pixel origin on both layouts for this paired
    # comparison. Keep the browser's actual events and canvas backing store.
    p.locator("#practice").evaluate("""el => {
        el.style.width = "640px"
        const r = el.getBoundingClientRect()
        el.style.transform = `translate(${Math.round(r.x)-r.x}px,${Math.round(r.y)-r.y}px)`
    }""")

    def settle():
        # The whole practice area, including the controls, stays visible.
        p.evaluate("""async () => {
            await document.fonts.ready
            const el=document.getElementById('practice')
            const r=el.getBoundingClientRect()
            const target=Math.round(scrollY+r.top-(innerHeight-r.height)/2)
            scrollTo({top:target,behavior:"instant"})
            await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
        }""")

    settle()
    frames = review(p)
    settle()
    frames += draw(p)
    events = p.evaluate("window.probeEvents")
    print("Canvas bounds and scroll", p.evaluate("window.lastBox"), flush=True)
    assert len(frames) == 12
    assert len(events) > 4 and events[0]["type"] == "pointerdown" and events[-1]["type"] == "pointerup"
    if source:
        install_choices(p)
        with p.expect_download() as pending:
            p.locator("#source").click()
        download = pending.value
        assert download.suggested_filename == "Inkmosphere-source.zip"
        assert download.path().read_bytes() == source.read_bytes()
        print("PASS byte-identical source download", flush=True)
    assert not problems, problems
    assert requests == [origin], requests
    p.close()
    dest.mkdir(parents=True, exist_ok=False)
    results = {"events": events, "png_sha256": []}
    for i, frame in enumerate(frames):
        assert frame.startswith("data:image/png;base64,")
        image = b64decode(frame.split(",")[1], validate=True)
        results["png_sha256"].append(sha256(image).hexdigest())
        if i in [2, 11]:
            (dest / ("kept.png" if i == 2 else "drawn.png")).write_bytes(image)
    (dest / "observations.json").write_text(json.dumps(results, indent=2))
    return results, frames


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("engine", choices=["chromium", "firefox", "webkit"])
    ap.add_argument("prior", type=Path)
    ap.add_argument("blood", type=Path)
    ap.add_argument("source", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    args = ap.parse_args()
    with sync_playwright() as pw:
        engine = getattr(pw, args.engine)
        opts = {"headless": True, "executable_path": engine.executable_path}
        if args.engine == "chromium":
            opts.update(
                chromium_sandbox=True,
                executable_path=args.chromium,
                args=["--disable-background-networking"],
            )
        b = engine.launch(**opts)
        try:
            print(args.engine, b.version, flush=True)

            def context():
                return b.new_context(
                    viewport={"width": 1280, "height": 890},
                    reduced_motion="reduce",
                    service_workers="block",
                )

            ctx = context()
            current, after = measure(ctx, args.blood, args.out / "0.6.0", args.source)
            prior, before = measure(ctx, args.prior, args.out / "0.5.1")
            ctx.close()
            assert current["events"] == prior["events"]
            assert after == before, [
                i for i, (a, c) in enumerate(zip(after, before, strict=True)) if a != c
            ]
            assert current == prior
            print(
                "PASS",
                args.engine,
                len(current["events"]),
                "matching arrow inputs and 12 byte-identical PNGs",
                flush=True,
            )
            if args.engine == "firefox":
                # A new Firefox profile may use a different private ancillary PNG
                # identifier. Check every pixel and all of the other chunks here.
                other = context()
                again, second = measure(other, args.prior, args.out / "other-profile")
                other.close()
                assert current["events"] == again["events"]

                def parts(url):
                    png = b64decode(url.split(",")[1], validate=True)
                    with Image.open(BytesIO(png)) as im:
                        assert im.size == (2048, 1200) and im.format == "PNG"
                        pixels = im.convert("RGBA").tobytes()
                    chunks = []
                    pos = 8
                    while pos < len(png):
                        n = int.from_bytes(png[pos : pos + 4], "big")
                        name = png[pos + 4 : pos + 8]
                        if name == b"deBG":
                            assert n == 16
                        else:
                            chunks.append(png[pos : pos + n + 12])
                        pos += n + 12
                    assert pos == len(png)
                    return chunks, pixels

                for x, y in zip(after, second, strict=True):
                    assert parts(x) == parts(y)
                diff = sum(a != b for a, b in zip(after, second, strict=True))
                print(
                    "PASS same pixels and non-deBG chunks in a separate Firefox profile across 12 PNGs.",
                    diff,
                    "metadata differences",
                    flush=True,
                )
        finally:
            b.close()
