"""Exercise the shipping stdio boundary and live snapshot files without a client account."""
import argparse
import concurrent.futures
import contextlib
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid


class Client:
    def __init__(self, proc):
        self.proc = proc
        self.n = 0

    def send(self, value):
        self.proc.stdin.write(value + "\n" if isinstance(value, str) else json.dumps(value) + "\n")
        self.proc.stdin.flush()

    def read(self):
        line = self.proc.stdout.readline()
        assert line, self.proc.poll()
        return json.loads(line)

    def req(self, method, **args):
        self.n += 1
        self.send(dict(id=self.n, jsonrpc="2.0", method=method, params=args))
        out = self.read()
        assert out["jsonrpc"] == "2.0" and out["id"] == self.n, out
        return out

    def init(self):
        self.send("{")
        assert self.read()["error"]["code"] == -32700
        assert self.req("ping")["result"] == {}
        assert self.req("tools/list")["error"]["code"] == -32002
        self.send(dict(jsonrpc="2.0", id=False, method="ping"))
        assert self.read()["error"]["code"] == -32600
        for v in ["2024-11-05", "2025-03-26", "2025-06-18", "garbage"]:
            r = self.req("initialize", protocolVersion=v)["result"]
            assert r["protocolVersion"] == (v if v != "garbage" else "2025-11-25")
            assert r["serverInfo"]["name"] == "inkmosphere"
            assert r["capabilities"] == {"tools": {"listChanged": False}}
        self.send(dict(jsonrpc="2.0", method="notifications/initialized"))
        assert self.req("unknown")["error"]["code"] == -32601
        return self.req("tools/list")["result"]["tools"]

    def tool(self, tool, **args):
        result = self.req("tools/call", name=tool, arguments=args)
        return result["result"]


@contextlib.contextmanager
def client(exe, root, *args):
    env = {**os.environ, "TMPDIR": str(root), "XDG_DATA_HOME": str(root / "data"),
           "XDG_CONFIG_HOME": str(root / "config"), "HOME": str(root)}
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET"):
        env.pop(name, None)
    with subprocess.Popen([exe, "mcp", *args], text=True, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            yield Client(process)
        finally:
            process.stdin.close()
            try:
                assert process.wait(timeout=5) == 0
            except subprocess.TimeoutExpired:
                process.kill()
                raise
    assert not (root / "data").exists(), "MCP discovery opened a paper"


SELECTION = {"revision": 7, "stroke_ids": [3], "png": "test-image"}
DRAWING = {"scope": "region", "revision": 7, "size": [180, 100],
           "strokes": [{"id": 2, "points": [[0, 15], [165, 50], [180, 45]]}]}
EDIT = {"revision": 7, "stroke_id": 3, "action": "animate_left_to_right"}


@contextlib.contextmanager
def snapshot(root, content):
    share_id, read_id = str(uuid.uuid4()), str(uuid.uuid4())
    path = root / ("inkmosphere-" + share_id)
    path.mkdir(mode=0o700)
    with (path / "snapshot.json").open("x+") as f:
        json.dump({"read_id": read_id, "content": content, "voice": "Tell me about this."}, f)
        f.flush()
        fcntl.flock(f, fcntl.LOCK_EX)
        yield {"share_id": share_id, "read_id": read_id}, path


def standalone(c, root):
    assert [t["name"] for t in c.init()] == ["read_selection", "propose_edit"]
    assert c.tool("propose_edit", **EDIT)["isError"]
    selection = c.tool("read_selection")
    assert selection["content"][1]["data"] == "test-image"
    assert selection["structuredContent"] == {"revision": 7, "stroke_ids": [3]}
    for fields in [{"revision": 8}, {"stroke_id": 2}, {"action": "rewrite"}, {"keep": True},
                   {"action": "animate_left_to_right", "code": "no"}, {"revision": "7"}]:
        assert c.tool("propose_edit", **(EDIT | fields))["isError"]
    assert not (root / "proposal.json").exists()
    for _ in range(2):
        assert not c.tool("propose_edit", **EDIT)["isError"]
    assert c.tool("propose_edit", **(EDIT | {"action": "unclear"}))["isError"]
    assert json.loads((root / "proposal.json").read_text()) == EDIT


def shared(exe, root, desktop):
    from desktop import png
    extension = ["--desktop"] if desktop else []
    with client(exe, root, *extension) as c:
        schemas = c.init()
        names = ["read_sheet", "read_ink", "propose_edit", "propose_ink", "reply_on_paper"]
        assert [t["name"] for t in schemas] == names + (["open_paper"] if desktop else [])
        if desktop:
            for args in [{"name": ""}, {"name": "../escape"}, {"name": "x", "path": "elsewhere"}, {"name": 23}]:
                assert c.tool("open_paper", **args)["isError"]
        for wrong in ["../../", "0" * 34, str(uuid.uuid4())]:
            assert c.tool("read_sheet", share_id=wrong)["isError"]
        with snapshot(root, {"Line": SELECTION}) as (keys, path):
            name = keys["share_id"]
            assert c.tool("propose_edit", share_id=name, **EDIT)["isError"]
            pic = c.tool("read_sheet", share_id=name)
            assert pic["isError"] is False, pic
            assert ("structuredContent" in pic) != desktop
            assert json.loads(pic["content"][0]["text"]) == {
                "revision": 7, "scope": "line", "stroke_id": 3, "read_id": keys["read_id"],
                "voice_note": "Tell me about this."}
            assert pic["content"][1]["data"] == SELECTION["png"]
            assert c.tool("read_ink", share_id=name)["isError"]
            assert c.tool("propose_ink", **keys, revision=7, points=[[0, 0], [1, 1]])["isError"]
            assert not c.tool("propose_edit", **keys, **EDIT)["isError"]
            path.chmod(0o755)
            assert c.tool("read_sheet", share_id=name)["isError"]
            path.chmod(0o700)
            os.utime(path / "snapshot.json", (time.time() - 301,) * 2)
            assert c.tool("read_sheet", share_id=name)["isError"]
        os.utime(path / "snapshot.json")
        with (path / "snapshot.json").open() as reader:
            fcntl.flock(reader, fcntl.LOCK_SH)
            assert c.tool("read_sheet", share_id=name)["isError"]
        with snapshot(root, {"Drawing": DRAWING}) as (keys, path):
            name = keys["share_id"]
            data = c.tool("read_ink", share_id=name)
            assert data["structuredContent"] == DRAWING
            pic = c.tool("read_sheet", share_id=name)
            assert png(pic["content"][1]["data"]).size == (360, 200)
            assert c.tool("propose_edit", **keys, **EDIT)["isError"]
            for txt in [" a", "<script>", "x" * 241, "x\nb", "…"]:
                assert c.tool("reply_on_paper", **keys, revision=7, text=txt)["isError"]
            for points in [[], [[1, 0]], [[0, 0], [0, 0]], [[1, 1], [181, 2]], [[2, 8], [3, 9]]]:
                assert c.tool("propose_ink", **keys, revision=7, points=points, arrow=True)["isError"]
            assert not (path / "proposal.json").exists()
            args = dict(revision=7, points=[[10, 50], [140, 50]], arrow=True, **keys)
            assert not c.tool("propose_ink", **args)["isError"]
            assert not c.tool("propose_ink", **args)["isError"]
            assert c.tool("reply_on_paper", **keys, revision=7, text="other")["isError"]
            got = json.loads((path / "proposal.json").read_text())
            assert got == {"Ink": {"revision": 7, "points": [[10, 50], [140, 50], [122, 37], [140, 50], [122, 63]]}}
        with snapshot(root, {"Drawing": DRAWING}) as (keys, path):
            with client(exe, root) as other:
                other.init()

                def attempt(pair):
                    peer, text = pair
                    return peer.tool("reply_on_paper", **keys, revision=7, text=text)["isError"]

                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    flags = list(pool.map(attempt, [(c, "first"), (other, "second")]))
                assert sum(flags) == 1
                winner = "second" if flags[0] else "first"
                assert json.loads((path / "proposal.json").read_text()) == {"Reply": winner}
        return schemas


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "selection.json").write_text(json.dumps(SELECTION))
        with client(args.exe, root, root) as c:
            standalone(c, root)
        for desktop in [False, True]:
            tools = shared(args.exe, root, desktop)
            if args.reference:
                extra = ["--desktop"] if desktop else []
                with client(args.reference, root, *extra) as c:
                    assert tools == c.init()
        print("PASS MCP discovery, line and ink, expiry, abandoned locks, links, racing proposals and retries")


if __name__ == "__main__":
    main()
