"""Impersonate the local Codex CLI. The executable under test launches no real chat."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tomllib

from desktop import CTRL, expect, isolated, launch, wait_for
from session import close, motion_request


def codex(argv):
    assert argv[:8] == ["exec", "--ephemeral", "--sandbox", "read-only", "--disable",
                        "shell_tool", "-c", 'web_search="disabled"']
    assert argv[8] == "-c" and len(argv) == 11
    server = tomllib.loads(argv[9])["mcp_servers"]["digital_paper"]
    assert server["required"] and server["args"][0] == "mcp"
    assert "Never guess or execute code" in argv[10]
    folder = Path(server["args"][1])
    if os.environ.get("NO_PREVIEW_FIXTURE") and not (folder.parent/"declined").exists():
        # A noninteractive client can exit successfully even when it
        # couldn't get approval to use its tools.
        (folder.parent/"declined").write_text(str(folder))
        return
    command = [server["command"], *server["args"]]
    items = [
        dict(method="initialize", params={"protocolVersion": "2025-06-18"}),
        dict(method="tools/call", params={"name": "read_selection", "arguments": {}}),
        dict(method="tools/call", params={"name": "propose_edit", "arguments": {
            "revision": 1, "stroke_id": 1, "action": "animate_arrow_right"}}),
    ]
    wire = "".join(json.dumps(dict(item, jsonrpc="2.0", id=i))+"\n" for i, item in enumerate(items))
    answers = subprocess.check_output(command, input=wire, text=True).splitlines()
    assert json.loads(answers[1])["result"]["structuredContent"]["stroke_ids"] == [1]
    assert not json.loads(answers[2])["result"]["isError"]
    (folder.parent/"submitted").write_text(str(folder))
    if os.environ.get("HOLD_FIXTURE"):
        time.sleep(12)


def test(exe, env, root, ui):
    path = root.parent/"private.paper"
    fake = root.parent/"codex"
    fake.write_text("#!/bin/sh\nexec python3 \"$CODEX_FIXTURE\" \"$@\"\n")
    fake.chmod(0o700)
    local = {**env, "CODEX_FIXTURE": str(Path(__file__).resolve()), "PATH": str(root.parent)+os.pathsep+env["PATH"]}
    flag = root.parent/"submitted"
    with launch(exe, local | {"HOLD_FIXTURE": "1"}, path) as app:
        ui.focus()
        motion_request(ui)
        wait_for(flag.exists, "fake client")
        folder = Path(flag.read_text())
        assert folder.exists()
        ui.press(CTRL, "k")
        expect(path, 1, "draw")
        ui.press("Escape")
        wait_for(lambda: not folder.exists(), "canceled client cleanup")
        ui.press("Escape")
        flag.unlink()
        close(app, ui)
    retry = root.parent/"accept.paper"
    with launch(exe, local | {"NO_PREVIEW_FIXTURE": "1"}, retry) as app:
        ui.focus()
        motion_request(ui)
        refused = root.parent/"declined"
        wait_for(refused.exists, "no proposal")
        previous = Path(refused.read_text())
        wait_for(lambda: not previous.exists(), "retired request")
        ui.press(CTRL, "k")
        expect(retry, 1, "draw")
        assert not flag.exists()
        ui.press(CTRL, "Return")
        wait_for(flag.exists, "submitted edit")
        folder = Path(flag.read_text())
        assert folder != previous
        wait_for(lambda: not folder.exists(), "client cleanup")
        ui.press(CTRL, "k")
        expect(retry, 2, "animate_arrow_right")
        close(app, ui)
    print("PASS Codex arguments, private MCP read, cancellation, no proposal on success, manual retry and Keep")


if __name__ == "__main__":
    if sys.argv[1] == "exec":
        codex(sys.argv[1:])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("exe", type=Path)
        parser.add_argument("--frames", type=Path)
        args = parser.parse_args()
        with isolated(args.frames) as fixture:
            test(args.exe.resolve(), *fixture)
