"""Exercise --handoff with the real Codex app-server in an empty local project.

The driver calls the two selection tools directly on a disposable thread.
No model turn, login, existing client configuration or real drawing is used.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

from desktop import CTRL, events, expect, isolated, launch, png, running, wait_for
from session import close, motion_request


def rpc(peer, method, **params):
    peer.n += 1
    peer.send(id=peer.n, method=method, params=params)
    while True:
        message = peer.read()
        if "method" in message:
            assert "id" not in message, "Unexpected app-server request"
            continue
        assert message["id"] == peer.n and "result" in message, (method, str(message)[:200])
        return message["result"]


def client(exe, cli, project, selection):
    root = project.parent
    home = root/"profile"
    home.mkdir()
    env = {"HOME": str(root), "CODEX_HOME": str(home), "PATH": os.defpath, "LANG": "C.UTF-8",
           "TMPDIR": str(root), "OPENAI_BASE_URL": "http://127.0.0.1:1/v1"}
    subprocess.run(["git", "init", "-q"], env=env, cwd=project, check=True)
    (home/"config.toml").write_text(f"""
check_for_update_on_startup = false
model_provider = "paper_test"
model = "paper"
[model_providers.paper_test]
name = "Offline test"
base_url = "http://127.0.0.1:1/v1"
wire_api = "responses"
[mcp_servers.digital_paper]
command = {json.dumps(str(exe), ensure_ascii=False)}
args = ["mcp", {json.dumps(str(selection.parent), ensure_ascii=False)}]
required = true
[analytics]
enabled = false
[feedback]
enabled = false
""")
    with running(cli, env, "app-server", "--stdio", cwd=project) as peer:
        meta = rpc(peer, "initialize", clientInfo={"name": "paper", "version": "1.0"})
        print("Codex", meta["userAgent"])
        peer.send(method="initialized", params={})
        thread = rpc(peer, "thread/start", ephemeral=True, cwd=str(project), sandbox="read-only")
        status = rpc(peer, "mcpServerStatus/list", serverName="digital_paper", detail="full")
        server, = (entry for entry in status["data"] if entry["name"] == "digital_paper")
        assert set(server["tools"]) == {"read_selection", "propose_edit"}

        def call(name, **args):
            return rpc(peer, "mcpServer/tool/call", threadId=thread["thread"]["id"],
                       server="digital_paper", tool=name, arguments=args)

        proposal = dict(action="animate_arrow_right", revision=1, stroke_id=1)
        assert call("propose_edit", **proposal)["isError"]
        reply = call("read_selection")
        assert reply["structuredContent"] == {"revision": 1, "stroke_ids": [1]}
        assert png(reply["content"][1]["data"]).width > 200
        assert call("propose_edit", **(proposal | {"stroke_id": 2}))["isError"]
        assert not call("propose_edit", **proposal)["isError"]
        wait_for(lambda: not selection.exists(), "proposal received")


def handoff(exe, cli):
    with isolated(None) as (env, root, ui):
        project = root.parent/"private project"
        project.mkdir()
        requests = root.parent/"requests"
        requests.mkdir(mode=0o700)
        path = project/"test.paper"
        with launch(exe, env, "--handoff", requests, path) as app:
            ui.focus()
            motion_request(ui)
            selection = wait_for(lambda: next(requests.glob("paper-request-*/selection.json"), None),
                                 "private selection")
            client(exe, cli, project, selection)
            assert len(events(path)) == 1
            ui.press(CTRL, "k")
            expect(path, 2, "animate_arrow_right")
            ui.press(CTRL, "z")
            assert expect(path, 3, "undo")["animation"] == 2
            close(app, ui)
    print("PASS real Codex MCP handoff, crop, early and wrong-target refusals, explicit Keep and Undo")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()
    cli = shutil.which("codex")
    if not cli or not __debug__:
        parser.error("Use Python with assertions and a Codex CLI with app-server on PATH")
    handoff(args.exe.resolve(strict=True), cli)
