import argparse
import contextlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from time import monotonic

from phone import Fingers, sync_playwright, title

ROOT = Path(__file__).resolve().parents[2]
WEB = "/portable/web/"


class Site(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=ROOT)

    def log_message(self, *_):
        pass

    def translate_path(self, path):
        return super().translate_path("/target/blood/paper.wasm" if path == WEB+"paper.wasm" else path)

    def answer(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == WEB+"vosk.js":
            self.answer(b"", "text/javascript")
            return
        super().do_GET()

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if request["op"] == "save":
            self.server.strokes.append(request["event"]["change"]["points"])
        opened = dict(events=[], tab="tab", connected=False, sample=False)
        self.answer(json.dumps(opened if request["op"] == "open" else {}).encode(), "application/json")


@contextlib.contextmanager
def opened(browser):
    with ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
        server.strokes = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_port}"
        context = browser.new_context(viewport={"width": 800, "height": 600}, has_touch=True)
        try:
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)[:150]))
            page.goto(origin+WEB+"index.html")
            title(page, "Paper ready", 15000)
            yield page, server
            assert not errors, errors
        finally:
            context.close()
            server.shutdown()


def palm(page, strokes):
    hand = Fingers(page)

    def pen(kind, x, y, held=1):
        hand.device.send("Input.dispatchMouseEvent", dict(type="mouse"+kind, x=x, y=y, button="left",
                         buttons=held, clickCount=1, pointerType="pen", force=.5))

    pen("Pressed", 40, 120)
    pen("Moved", 110, 130)
    hand.down([(330, 450)])
    hand.event("Cancel", [])
    pen("Moved", 170, 100)
    pen("Released", 210, 90, held=0)
    hand.down([(300, 300)])
    hand.move([(360, 340)])
    hand.event("Cancel", [])
    hand.stroke([(60, 400), (140, 420)])
    deadline = monotonic() + 10
    while len(strokes) < 2:
        assert monotonic() < deadline, strokes
        page.wait_for_timeout(50)
    assert strokes == [[[40,120],[110,130],[170,100],[210,90]],[[60,400],[140,420]]], strokes
    print("PASS a cancelled palm keeps the pen stroke and a cancelled finger drops only its own")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(chromium_sandbox=True, executable_path=args.chromium,
                                     args=["--disable-background-networking"])
        try:
            with opened(browser) as (page, server):
                palm(page, server.strokes)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
