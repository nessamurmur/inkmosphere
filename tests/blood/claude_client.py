"""Exercise a local installation with the real Claude Code CLI and a scripted Messages endpoint.

Only synthetic paper in a disposable home is used. No provider login, model
inference or existing client project is needed. Pass the executable from an
extracted Linux x64 package as the first argument.
"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import signal
import subprocess
from threading import Thread

from desktop import CTRL, events, expect, isolated, png, wait_for


OPEN = "mcp__inkmosphere__open_paper"
PROPOSE = "mcp__inkmosphere__propose_ink"
TOOLS = {"mcp__inkmosphere__" + name for name in (
    "read_sheet", "read_ink", "propose_edit", "propose_ink", "reply_on_paper", "open_paper"
)}


def response(model, step, block):
    """Emit one Messages API response with a single tool call or text block."""
    tool = block["type"] == "tool_use"
    usage = {"input_tokens": 45, "output_tokens": 15}
    header = dict(id="msg_fixture_" + str(step), model=model, type="message",
                  role="assistant", content=[], stop_reason=None, stop_sequence=None, usage=usage)
    yield dict(type="message_start", message=header)
    if tool:
        initial = block | {"input": {}}
        delta = dict(type="input_json_delta", partial_json=json.dumps(block["input"]))
    else:
        initial = dict(type="text", text="")
        delta = dict(type="text_delta", text=block["text"])
    yield dict(type="content_block_start", index=0, content_block=initial)
    yield dict(type="content_block_delta", index=0, delta=delta)
    yield dict(type="content_block_stop", index=0)
    yield dict(type="message_delta", delta=dict(stop_reason="tool_use" if tool else "end_turn",
                                                stop_sequence=None), usage=usage)
    yield dict(type="message_stop")


@contextmanager
def provider():
    incoming = Queue()

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *unused):
            pass

        def do_POST(self):
            if self.path.split("?")[0] != "/v1/messages":
                self.send_error(404)
                return
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            outgoing = Queue()
            incoming.put((data, outgoing))
            step, block = outgoing.get(timeout=45)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for event in response(data["model"], step, block):
                packet = f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                self.wfile.write(packet.encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as service:
        worker = Thread(target=service.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}", incoming
        finally:
            service.shutdown()
            worker.join()


def receive(proc, incoming, step):
    def arrived():
        try:
            return incoming.get_nowait()
        except Empty:
            assert proc.poll() is None, f"Client exited before turn {step}"
            return None

    body, answer = wait_for(arrived, f"local Messages request {step}", 25)
    assert body["stream"] and {t["name"] for t in body["tools"]} == TOOLS
    turns = body["messages"]
    assert len(turns) == 2 * step - 1 and turns[-1]["role"] == "user"
    return turns[-1]["content"], answer


def proposal(proc, incoming, ui, path):
    content, answer = receive(proc, incoming, 2)
    result, = content
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_paper"
    assert not result.get("is_error")
    desc, image = result["content"]
    assert desc["type"] == "text" and image["type"] == "image"
    info = json.loads(desc["text"])
    share, read = info.pop("share_id"), info.pop("read_id")
    assert info == {"scope": "region", "revision": 2, "size": [99, 100], "paths": 1}
    photo = image["source"]
    assert photo["type"] == "base64" and photo["media_type"] == "image/png"
    rendered = png(photo["data"])
    assert rendered.size == (198, 200)
    assert rendered.getpixel((50, 120)) == (31, 42, 58) and rendered.getpixel((50, 20)) == (255, 255, 255)
    args = dict(share_id=share, read_id=read, revision=2, points=[[12, 8], [54, 32]])
    answer.put((2, dict(type="tool_use", name=PROPOSE, id="toolu_proposal", input=args)))
    content, answer = receive(proc, incoming, 3)
    reply, = content
    assert reply["tool_use_id"] == "toolu_proposal" and reply["type"] == "tool_result"
    assert not reply.get("is_error") and reply["content"][0]["text"].startswith("Preview proposed.")

    def preview():
        r, g, b = ui.frame(None).getpixel((112, 120))
        return r < 40 and g > 90 and b > 85

    # Proposing the edit and painting it on the desktop are separate steps.
    wait_for(preview, "teal preview of the proposed stroke")
    assert len(events(path)) == 2
    ui.press(CTRL, "k")
    assert expect(path, 3, "draw")["points"] == [[91, 108], [133, 132]]
    ui.press(CTRL, "z")
    assert expect(path, 4, "undo_ink")["edit"] == 3
    return answer


def conversation(proc, incoming, storage, ui, cancel):
    blocks, answer = receive(proc, incoming, 1)
    assert all(b["type"] == "text" for b in blocks)
    skill = "\n".join(b["text"] for b in blocks)
    assert "Call the Inkmosphere MCP tool `open_paper`" in skill and "ARGUMENTS: Planning" in skill
    answer.put((1, dict(type="tool_use", name=OPEN, id="toolu_paper", input={"name": "Planning"})))
    ui.focus("Planning · Inkmosphere")
    path = storage / "named/Planning.paper"
    ui.drag((32, 160), (180, 160))
    ui.drag((490, 520), (720, 560))
    expect(path, 2, "draw")
    assert incoming.empty()
    if cancel:
        ui.press("Escape")
        content, answer = receive(proc, incoming, 2)
        error, = content
        assert error["type"] == "tool_result" and error["tool_use_id"] == "toolu_paper"
        assert error["is_error"] and error["content"] == (
            "No image received. If the paper is already open, ask the user to paste a Ctrl+Enter request."
        )
        assert len(events(path)) == 2
    else:
        ui.press("r")
        ui.drag((79, 100), (178, 200))
        assert incoming.empty()
        ui.press(CTRL, "Return")
        answer = proposal(proc, incoming, ui, path)
    if ui.find("Planning · Inkmosphere"):
        ui.close()
    count = 2 if cancel else 3
    answer.put((count, dict(type="text", text="Done.")))
    assert proc.wait(timeout=15) == 0
    final = json.loads(proc.stdout.read())
    assert final["subtype"] == "success" and final["result"] == "Done."
    assert final["num_turns"] == count and incoming.empty()


def exercise(exe, cli, cancel):
    with isolated(None) as (raw, storage, ui), provider() as (url, incoming):
        project = storage.parent / "empty project"
        project.mkdir()
        # Pass only the private display, temporary profile and local fixture.
        env = {k: raw[k] for k in ("PATH", "DISPLAY", "TMPDIR", "HOME", "XDG_DATA_HOME",
                                   "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "GDK_BACKEND", "NO_AT_BRIDGE")}
        env.update(LANG="C.UTF-8", ICED_TEST_BACKEND="tiny-skia", ANTHROPIC_BASE_URL=url,
                   ANTHROPIC_API_KEY="offline-fixture-only", ENABLE_TOOL_SEARCH="false",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1",
                   DISABLE_ERROR_REPORTING="1", DISABLE_TELEMETRY="1", DISABLE_BUG_COMMAND="1",
                   CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")
        version = subprocess.check_output([cli, "--version"], env=env, cwd=project, timeout=20, text=True)
        assert version.strip() == "2.1.80 (Claude Code)", "Use the pinned CLI in proofs/README.md"
        subprocess.run([exe, "install", "--claude-code"], env=env, cwd=project, check=True,
                       stdout=subprocess.PIPE, timeout=60)
        args = [cli, "--print", "/paper Planning", "--no-session-persistence", "--no-chrome",
                "--setting-sources", "user", "--output-format", "json", "--model", "claude-sonnet-4-6",
                "--tools", "", "--allowedTools", OPEN, PROPOSE]
        with subprocess.Popen(args, env=env, cwd=project, start_new_session=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
            try:
                conversation(proc, incoming, storage, ui, cancel)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
    print("PASS Claude Code /paper Planning, " + (
        "Escape returns no image or share" if cancel else "private crop, visible preview, Keep and Undo"
    ), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe", type=Path)
    args = p.parse_args()
    cli = shutil.which("claude")
    if not cli or not __debug__:
        p.error("Use Python with assertions and Claude Code on PATH")
    for cancel in (True, False):
        exercise(args.exe.resolve(strict=True), cli, cancel)
