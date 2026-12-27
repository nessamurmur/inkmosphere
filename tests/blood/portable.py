"""Run the packaged portable program, its MCP and a loopback voice fixture.
No installed browser, chat service, network access or microphone is needed.
"""
import argparse
import base64
import concurrent.futures
import contextlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave

HOST = ("127.0.0.1", 49837)
ORIGIN = "http://127.0.0.1:49837"
TEXT = "Should the Client retry?"
NOTE = "Only this connector, please."
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIW2P4////fwAJ+wP9QQr3jQAAAABJRU5ErkJggg=="
EVENT = {"id": "first", "base": 0, "change": {"kind": "draw", "points": [[20, 51], [108, 51]]}}
PICTURE = {"voice": NOTE, "png": PNG, "ink": {"revision": 1, "scope": "line", "stroke_id": 1}}


def wait_for(fn, timeout=4):
    stop = time.monotonic() + timeout
    while time.monotonic() < stop:
        if result := fn():
            return result
        time.sleep(.01)
    raise AssertionError("condition did not become true")


def post(path, obj, status=200, **headers):
    conn = HTTPConnection(*HOST, timeout=11)
    try:
        conn.request("POST", path, json.dumps(obj), {"Content-Type": "application/json", **headers})
        reply = conn.getresponse()
        data = reply.read()
        assert reply.status == status, (path, reply.status, data[:200])
        if status == 404:
            return {}
        assert reply.getheader("Cache-Control") == "no-store"
        return json.loads(data)
    finally:
        conn.close()


def wav(rate, frames, channels=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as encoder:
        encoder.setparams((channels, 2, rate, 0, "NONE", "NONE"))
        encoder.writeframes(b"\x01\x02" * frames * channels)
    return out.getvalue()


SOUND = wav(24000, 24000)


class Voice(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        server = self.server
        server.calls.append((self.path, self.headers.get("Content-Type"),
                             json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        server.ready.set()
        server.release.wait(12)
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.send_response(server.code)
            self.send_header("Content-Type", "audio/wav")
            if server.code == 307:
                self.send_header("Location", f"http://127.0.0.1:{server.server_port}/never")
            data = server.data
            if server.chunked:
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for part in (data[:11], data[11:]):
                    self.wfile.write(f"{len(part):x}\r\n".encode() + part + b"\r\n")
                self.wfile.write(b"0\r\n\r\n")
            else:
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)


@contextlib.contextmanager
def renderer():
    with ThreadingHTTPServer(("127.0.0.1", 0), Voice) as service:
        service.release = threading.Event()
        service.ready = threading.Event()
        service.calls = []
        service.code, service.data, service.chunked = 200, SOUND, False
        service.release.set()
        thread = threading.Thread(target=service.serve_forever, daemon=True)
        thread.start()
        try:
            yield service
        finally:
            service.release.set()
            service.shutdown()
            thread.join()


def frame(proc):
    if os.name == "nt":
        timer = threading.Timer(8, proc.kill)
        timer.start()
        try:
            line = proc.stdout.readline()
        finally:
            timer.cancel()
    else:
        assert select.select([proc.stdout], [], [], 4)[0], "launcher pipe timed out"
        line = proc.stdout.readline()
    assert line, (proc.poll(), proc.stderr.read())
    return json.loads(line)


def send(proc, **obj):
    proc.stdin.write(json.dumps(obj).encode() + b"\n")
    proc.stdin.flush()


@contextlib.contextmanager
def launch(binary, root, settings, handler_timeout=4):
    conf = root / "Inkmosphere"
    conf.mkdir(exist_ok=True)
    (conf / "voice.json").write_text(json.dumps(settings))
    script = root / "xdg-open"
    script.write_text('#!/bin/sh\nprintf "%s" "$1" > "$HOME/link"\n')
    script.chmod(0o700)
    link = root / "link"
    link.unlink(missing_ok=True)
    env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"], HOME=str(root),
               XDG_CONFIG_HOME=str(root), HTTP_PROXY="http://127.0.0.1:1", NO_PROXY="")
    if os.name == "nt":
        runtime = Path(sys.executable).parent
        if not list(runtime.glob("python*._pth")):
            raise ValueError("Run with embeddable Windows Python.")
        for pattern in ("python*.zip", "python*.dll", "python*._pth", "vcruntime*.dll"):
            for file in runtime.glob(pattern):
                shutil.copyfile(file, root / file.name)
        shutil.copyfile(sys.executable, root / "rundll32.exe")
        (root / "url.dll,FileProtocolHandler").write_text(
            "from pathlib import Path\nimport sys\nPath('link').write_text(sys.argv[1])\n")
        env["APPDATA"] = str(root)
    with subprocess.Popen([binary, "--conversation", "--data", root / "book"], cwd=root, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          bufsize=0) as proc:
        try:
            assert frame(proc) == {"kind": "ready"}
            url = wait_for(lambda: link.exists() and link.read_text(), handler_timeout)
            assert url.startswith(ORIGIN + "/#")
            headers = {"X-Inkmosphere": url.split("#")[1], "Origin": ORIGIN}
            yield proc, headers
        finally:
            proc.stdin.close()
            try:
                assert proc.wait(timeout=3) == 0, proc.stderr.read()
            except subprocess.TimeoutExpired:
                proc.kill()
                raise


def answer(proc, headers, server):
    def page(op, status=200, **kwargs):
        return post("/paper", dict(op=op, tab=tab, **kwargs), status, **headers)

    def tool(name, ok=True, **kwargs):
        result = post("/tool", dict(name=name, arguments=dict(share_id=share, **kwargs)))
        assert result["isError"] is (not ok), result
        return result

    tab = ""
    opened = page("open")
    tab = opened["tab"]
    assert opened["connected"] and not opened["sample"]
    if not opened["events"]:
        assert page("save", event=EVENT) == {"ok": True}
    else:
        assert opened["events"] == [EVENT]
    calls = len(server.calls)
    share = page("ask", picture=PICTURE, ticket=1)["id"]
    assert frame(proc) == {"kind": "offer", "id": share}
    page("ask", 409, picture=PICTURE, ticket=1)
    tool("read_sheet", False)
    send(proc, id="wrong", kind="claim")
    send(proc, id=share, kind="queued")
    send(proc, id=share, kind="claim")
    assert frame(proc) == {"kind": "prompt", "id": share, "scope": "line", "png": PNG, "voice": NOTE}
    read = tool("read_sheet")
    assert read["content"][1]["data"] == PNG
    meta = read["structuredContent"]
    assert meta["voice_note"] == NOTE and meta["revision"] == 1 and meta["stroke_id"] == 1
    receipt = dict(revision=1, read_id=meta["read_id"])
    for invalid in ["", "<speech>", "wrong\nline", "a" * 241, "\u202e hidden"]:
        tool("reply_on_paper", False, text=invalid, **receipt)
    tool("reply_on_paper", True, text=TEXT, **receipt)
    tool("reply_on_paper", False, text="A different answer.", **receipt)
    page("listen", 409, id=share)
    send(proc, id=share, kind="queued")
    wait_for(lambda: page("poll", id=share) == {"answer": True})
    page("listen", 409, id="wrong")
    assert page("listen", id=share, device=True) == {"text": TEXT}
    assert len(server.calls) == calls
    return page, share


def check(binary, handler_timeout=4):
    with tempfile.TemporaryDirectory() as temp, renderer() as server:
        root = Path(temp)
        settings = dict(model="kokoro", voice="af_heart", options={"style": "one"})
        address = f"127.0.0.1:{server.server_port}"
        with launch(binary, root, dict(settings, address=address), handler_timeout) as (proc, headers):
            for changes in ({"X-Inkmosphere": "unknown"}, {"Origin": "null"}):
                post("/paper", {"op": "open"}, 409, **{**headers, **changes})
            post("/tool", {}, 404, Origin=ORIGIN)
            post("/tool", {}, 404, **{"Sec-Fetch-Site": "same-origin"})
            page, share = answer(proc, headers, server)
            listen = lambda: page("listen", id=share, text="Ignored", address="ignored")
            for chunked in [False, True]:
                server.chunked = chunked
                result = listen()
                assert result == {"wav": base64.b64encode(SOUND).decode()}, (chunked, str(result)[:150], server.calls)
            server.chunked = False
            for code, data in [(307, b""), (400, SOUND), (200, b"unavailable"), (200, SOUND[:-1]),
                               (200, wav(24000, 10, 2)), (200, wav(24000, 0)), (200, wav(8000, 8000*31)),
                               (200, wav(48000, 48000*31))]:
                server.code, server.data = code, data
                assert listen() == {"text": TEXT}
            assert len(server.calls) == 10
            print("PASS read and queue required. Device playback made no request. Valid PCM, chunking and text fallback.")
            server.code, server.data = 200, SOUND
            server.ready.clear()
            server.release.clear()
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                task = pool.submit(page, "listen", 409, id=share)
                try:
                    assert server.ready.wait(3)
                    page("listen", 409, id=share)
                    assert page("withdraw", id=share) == {"ok": True}
                    assert page("poll", id=share) == {"expired": True}
                finally:
                    server.release.set()
                failure = task.result(timeout=3)
                assert "error" in failure and TEXT not in json.dumps(failure)
            page("listen", 409, id=share)
            assert len(server.calls) == 11
            expected = dict(settings, input=TEXT, response_format="wav")
            assert all(call == ("/v1/audio/speech", "application/json", expected) for call in server.calls)
            print("PASS only the accepted answer reached the local renderer. Withdrawal during rendering returned no audio or text.")
        journal = (root / "book/page.paper").read_bytes()
        with launch(binary, root, dict(settings, address="localhost:80"), handler_timeout) as (proc, headers):
            page, share = answer(proc, headers, server)
            assert page("listen", id=share) == {"text": TEXT}
            assert len(server.calls) == 11
            page("close")
        assert (root / "book/page.paper").read_bytes() == journal
        print("PASS unconfigured device fallback and no edits or private speech in the journal.")
        if os.name != "nt":
            reload(binary, root, settings, handler_timeout)


def reload(binary, root, settings, handler_timeout):
    path = root / "book/page.paper"
    with launch(binary, root, settings, handler_timeout) as (_, headers):
        def page(op, status=200, **kwargs):
            return post("/paper", dict(op=op, tab=opened["tab"], **kwargs), status, **headers)

        opened = {"tab": ""}
        opened = page("open")
        copy = path.with_suffix(".synced")
        shutil.copy(path, copy)
        copy.replace(path)
        second = dict(EVENT, id="second", base=1)
        assert page("save", 409, event=second) == {"error": "The sheet changed. Reopen it before writing again."}
        assert "error" in page("save", 409, event=second)
        opened = page("open")
        assert opened["events"] == [EVENT]
        assert page("save", event=second) == {"ok": True}
        opened = page("open")
        assert opened["events"] == [EVENT, second]
        page("close")
    print("PASS reloading the page opens a replaced paper again.")


def discovery(binary):
    calls = [dict(method="initialize", params={"protocolVersion": v}) for v in
             ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "unknown"]]
    calls.extend(dict(method=k) for k in ["tools/list", "ping", "unknown"])
    calls.extend(dict(method="tools/call", params=dict(name=k, arguments=dict(share_id="gone"))) for k in
                 ["read_sheet", "read_ink", "propose_edit", "propose_ink", "reply_on_paper"])
    lines = ['{', '{"method":"notifications/initialized"}']
    lines.extend(json.dumps(dict(jsonrpc="2.0", id=i, **call)) for i, call in enumerate(calls))
    result = subprocess.run([binary, "mcp"], input="\n".join(lines)+"\n", text=True,
                            capture_output=True, check=True, timeout=8)
    replies = list(map(json.loads, result.stdout.splitlines()))
    assert [r["id"] for r in replies] == list(range(len(calls)))
    version = json.loads(binary.with_name("version.json").read_bytes())["version"]
    for row in replies[:5]:
        server = row["result"]["serverInfo"]
        assert server == {"name": "inkmosphere", "version": version}, server
        del server["version"]
    assert len(replies[5]["result"]["tools"]) == 5
    assert all(r["result"]["isError"] for r in replies[8:])
    print(f"PASS v{version} identity, 13 stdio calls, five tools, offline errors and notification suppression.")
    return replies


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handler-timeout", type=int, default=4,
                        help="Seconds to wait for the test URL handler to write its file")
    parser.add_argument("executables", type=Path, nargs="+")
    args = parser.parse_args()
    reference = None
    for exe in args.executables:
        binary = exe.resolve()
        responses = discovery(binary)
        if reference is not None:
            for want, got in zip(reference, responses, strict=True):
                assert want == got, (want, got)
        reference = responses
        check(binary, args.handler_timeout)
