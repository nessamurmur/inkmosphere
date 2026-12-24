"""Exercise chat and clipboard integrations using only private local processes."""

import argparse
import json
import os
from io import BytesIO
from pathlib import Path
import re
import time

from PIL import Image, ImageChops
from Xlib import X

from desktop import CTRL, SHIFT, events, expect, isolated, launch, png, wait_for


def clipboard(ui, mime="UTF8_STRING"):
    d = ui.display
    owner = d.intern_atom("CLIPBOARD")
    target = d.intern_atom(mime)
    prop = d.intern_atom("PAPER_TEST_READ")
    w = ui.root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)
    try:
        pending = False

        def result():
            nonlocal pending
            while d.pending_events():
                event = d.next_event()
                if event.type == X.SelectionNotify and event.requestor == w:
                    assert event.target == target and event.selection == owner
                    if event.property == X.NONE:
                        # The previous PNG can still own the clipboard
                        # just after we request the next text transfer.
                        pending = False
                        break
                    assert event.property == prop
                    value = w.get_full_property(prop, X.AnyPropertyType)
                    assert value.format == 8
                    return bytes(value.value)
            if not pending and d.get_selection_owner(owner) != X.NONE:
                w.convert_selection(owner, target, prop, X.CurrentTime)
                d.flush()
                pending = True

        return wait_for(result, mime, 4)
    finally:
        w.destroy()
        d.sync()


def selection_transition(env, ui):
    """The old clipboard lacks text. The next request returns the new contents."""
    from concurrent.futures import ThreadPoolExecutor
    from Xlib import display, protocol

    peer = display.Display(env["DISPLAY"])
    try:
        window = peer.screen().root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)
        owner = peer.intern_atom("CLIPBOARD")
        window.set_selection_owner(owner, X.CurrentTime)
        assert peer.get_selection_owner(owner) == window
        with ThreadPoolExecutor(max_workers=1) as pool:
            read = pool.submit(clipboard, ui)
            for ready in (False, True):
                wait_for(lambda: peer.pending_events() or read.done(), "clipboard format request")
                if read.done():
                    raise AssertionError(("stopped early", read.result()))
                e = peer.next_event()
                assert e.type == X.SelectionRequest and e.target == peer.intern_atom("UTF8_STRING")
                if ready:
                    e.requestor.change_property(e.property, e.target, 8, b"new request")
                e.requestor.send_event(protocol.event.SelectionNotify(
                    requestor=e.requestor, selection=owner, time=e.time, target=e.target,
                    property=e.property if ready else X.NONE))
                peer.flush()
            assert read.result(timeout=5) == b"new request"
    finally:
        peer.close()
    print("PASS selection becomes available on the second format request", flush=True)


def initialized(peer):
    return peer.request("initialize", protocolVersion="2025-06-18")


def close(app, ui):
    ui.close()
    assert app.proc.wait(timeout=6) == 0


def click_save_as(ui):
    button = ui.panel("save-button")
    ys = [y for y in range(button.height) if button.getpixel((655, y)) == (13, 117, 108)]
    assert ys, "missing Open button"
    ui.drag((356, max(ys) - 16))


def type_title(ui, name):
    # The reference builds the submit action from the last painted title.
    # If Return arrives in the last character's batch it opens "ne" for
    # "new". Synchronize on the glyphs, ignoring a blinking 1px caret.
    image = ui.panel("picker")
    base = max(y for y in range(image.height) if image.getpixel((655, y)) == (13, 117, 108))
    box = (310, base-95, 520, base-52)
    for char in name:
        before = ui.frame(None).crop(box)
        ui.press(char)
        def changed():
            diff = ImageChops.difference(before, ui.frame(None).crop(box))
            return sum(diff.convert("L").histogram()[32:]) > 25
        wait_for(changed, f"painted letter {char} in the paper title")


def named(exe, env, root, ui):
    original = root / "page.paper"
    copy = root / "named/sketch.paper"
    other = root / "named/new.paper"
    with launch(exe, env) as app:
        ui.focus()
        ui.drag((70, 250), (270, 250))
        expect(original, 1, "draw")
        ui.press(SHIFT, "h")
        ui.panel("keyboard")
        ui.drag((737, 486))
        wait_for(lambda: (root / "pan-button").exists(), "saved pen mapping")
        assert (root / "pan-button").read_text().strip() == "right"
        ui.press("Escape")
        ui.panel(None)
        ui.press(CTRL, "o")
        type_title(ui, "sketch")
        ui.frame("save-as")
        click_save_as(ui)
        ui.focus("sketch · Inkmosphere")
        assert events(copy) == events(original)
        ui.press(CTRL, "z")
        expect(copy, 2, "undo_ink")
        assert len(events(original)) == 1
        ui.panel(None)
        ui.press(CTRL, "o")
        type_title(ui, "new")
        ui.press("Return")
        ui.focus("new · Inkmosphere")
        assert other.exists() and not events(other)
        ui.drag((400, 320), (450, 320), button=3)
        ui.drag((68, 109), (75, 111))
        assert expect(other, 1, "draw")["points"][0] == [18, 109]
        ui.panel(None)
        ui.press(CTRL, "o")
        type_title(ui, "sketch")
        click_save_as(ui)
        ui.panel("conflict")
        assert ui.find("new · Inkmosphere") and len(events(copy)) == 2
        ui.press("Escape")
        ui.panel(None)
        ui.press(CTRL, "o")
        ui.panel("picker")
        ui.press("Return")
        ui.focus()
        ui.painted("back", paper=(100, 280), ink=(100, 250))
        close(app, ui)
    print("PASS visible panels, saved pen mapping, named copy, history isolation and refusal to overwrite", flush=True)


def copied(exe, env, root, ui):
    path = root / "named/clips.paper"
    with launch(exe, env, "--name", "clips") as app, launch(exe, env, "mcp") as mcp:
        initialized(mcp)
        ui.focus("clips · Inkmosphere")
        ui.drag((32, 160), (180, 160))
        ui.drag((490, 520), (720, 560))
        expect(path, 2, "draw")
        ui.press("r")
        ui.drag((79, 100), (178, 200))
        ui.press(CTRL, "Return")
        text = clipboard(ui).decode()
        token = re.search(r"share_id=([0-9a-f-]{36})", text)[1]
        assert str(root) not in text and "read_sheet" in text and "clips" not in text
        snap = mcp.tool("read_sheet", share_id=token)
        assert not snap["isError"] and snap["structuredContent"]["scope"] == "region"
        image = png(snap["content"][1]["data"])
        ui.press(CTRL, SHIFT, "c")
        clip = Image.open(BytesIO(clipboard(ui, "image/png"))).convert("RGB")
        assert clip.size == image.size == (198, 200)
        assert clip.tobytes() == image.tobytes()
        assert mcp.tool("read_sheet", share_id=token)["isError"]
        ui.press(CTRL, "Return")
        next_token = re.search(rb"share_id=([0-9a-f-]{36})", clipboard(ui))[1].decode()
        assert next_token != token
        latest = mcp.tool("read_sheet", share_id=next_token)["structuredContent"]
        assert latest["scope"] == "region"
        words = "look at this!"
        assert not mcp.tool("reply_on_paper", share_id=next_token, read_id=latest["read_id"],
                            revision=2, text=words)["isError"]
        wait_for(lambda: mcp.tool("read_sheet", share_id=next_token)["isError"], "retired text reply")
        ui.frame("reply")
        ui.press(CTRL, "k")
        assert len(events(path)) == 2
        close(app, ui)
    print("PASS clipboard request and PNG match a real private crop. A text response cannot write ink", flush=True)


def delayed_paste(exe, env, root, ui):
    """The clipboard owns one immutable snapshot until the next copy."""
    path = root / "named/paste.paper"
    with launch(exe, env, "--name", "paste") as app:
        ui.focus("paste · Inkmosphere")
        ui.drag((110, 120), (210, 120))
        expect(path, 1, "draw")
        ui.press(CTRL, SHIFT, "c")
        # On X11 the PNG request can come well after the pixels were drawn.
        ui.drag((110, 420), (210, 420))
        expect(path, 2, "draw")
        first = Image.open(BytesIO(clipboard(ui, "image/png"))).convert("RGBA")
        assert first.width > first.height and first.getchannel("A").getextrema() == (255, 255)
        assert first.getpixel((first.width // 2, first.height // 2))[0] < 100
        again = Image.open(BytesIO(clipboard(ui, "image/png"))).convert("RGBA")
        assert again.size == first.size and again.tobytes() == first.tobytes()
        ui.press(CTRL, SHIFT, "c")
        second = Image.open(BytesIO(clipboard(ui, "image/png"))).convert("RGBA")
        assert second.width == first.width and second.height > second.width
        assert second.getpixel((second.width // 2, second.height // 2)) == (255,) * 4
        assert len(events(path)) == 2
        close(app, ui)
    print("PASS delayed paste, repeated PNG request and clipboard replacement after editing", flush=True)


def waiting(exe, env, root, ui):
    def ask(peer, request, name):
        peer.send(id=request, jsonrpc="2.0", method="tools/call",
                  params=dict(name="open_paper", arguments=dict(name=name)))
        ui.focus(name + " · Inkmosphere")

    with launch(exe, env, "mcp", "--desktop") as server:
        initialized(server)
        ask(server, "initial", "waiting")
        server.quiet()
        assert server.request("ping") == {}
        assert server.tool("open_paper", name="busy")["isError"]
        ui.drag((72, 100), (240, 105))
        page = root / "named/waiting.paper"
        expect(page, 1, "draw")
        server.quiet()
        server.send(jsonrpc="2.0", method="notifications/cancelled", params=dict(requestId="foreign"))
        ui.press(CTRL, "Return")
        answer = server.read()
        assert answer["id"] == "initial"
        result = answer["result"]
        assert not result["isError"] and "structuredContent" not in result
        info = json.loads(result["content"][0]["text"])
        assert info["scope"] == "sheet" and info["revision"] == 1
        image = png(result["content"][1]["data"])
        assert image.size == (408, 82)
        token = info["share_id"]
        assert not server.tool("propose_ink", share_id=token, revision=1,
                               read_id=info["read_id"], points=[[12, 8], [54, 32]])["isError"]
        wait_for(lambda: server.tool("read_sheet", share_id=token)["isError"], "proposal delivered")
        ui.press(CTRL, "k")
        assert expect(page, 2, "draw")["points"] == [[66, 90], [108, 114]]
        ui.press(CTRL, "Return")
        server.quiet()
        assert b"share_id=" in clipboard(ui)
        ui.close()

        ask(server, 120, "cancel")
        server.send(jsonrpc="2.0", method="notifications/cancelled", params=dict(requestId=120))
        server.quiet()
        ui.drag((60, 120), (90, 140))
        expect(root / "named/cancel.paper", 1, "draw")
        ui.press(CTRL, "Return")
        server.quiet()
        assert b"share_id=" in clipboard(ui)
        ui.close()

        ask(server, "decline", "empty")
        ui.press("Escape")
        declined = server.read()
        assert declined["id"] == "decline" and declined["result"]["isError"]
    print("PASS desktop MCP waits for explicit send, returns one PNG, accepts preview, cancels and detaches", flush=True)


def motion_request(ui):
    ui.drag((122, 240), (378, 240))
    ui.press("l")
    ui.drag((90, 200), (410, 200), (410, 280), (90, 280), (90, 200))
    ui.drag((170, 330), (196, 310), (234, 336))
    ui.press(CTRL, "Return")


def handoff(exe, env, root, ui):
    parent = root.parent / "handoff"
    parent.mkdir(mode=0o700)
    path = parent / "file.paper"
    with launch(exe, env, "--handoff", parent, path) as app:
        ui.focus()
        motion_request(ui)
        path_to = wait_for(lambda: next(parent.glob("paper-request-*/selection.json"), None), "handoff")
        assert (path_to.parent.stat().st_mode & 0o777) == 0o700
        with launch(exe, env, "mcp", path_to.parent) as peer:
            initialized(peer)
            data = peer.tool("read_selection")
            assert data["structuredContent"] == {"revision": 1, "stroke_ids": [1]}
            assert png(data["content"][1]["data"]).width > 200
            assert not peer.tool("propose_edit", revision=1, stroke_id=1, action="animate_left_to_right")["isError"]
            wait_for(lambda: not path_to.exists(), "handoff received")
        assert len(events(path)) == 1
        ui.press(CTRL, "k")
        expect(path, 2, "animate_left_to_right")
        close(app, ui)
    print("PASS private handoff, separate stdio process and explicit reveal acceptance", flush=True)


def held_keys(exe, env, root, ui):
    token = "a"*64
    path = root / "linked" / token / "page.paper"
    with launch(exe, env, "--conversation", "--paper-key", token) as app:
        app.read("ready")
        ui.focus()
        ui.drag((110, 110), (180, 210))
        expect(path, 1, "draw")
        ui.key(CTRL)
        ui.root.set_input_focus(X.RevertToParent, X.CurrentTime)
        ui.display.sync()
        time.sleep(0.15)
        ui.focus()
        ui.press("Return")
        ui.key(CTRL, False)
        app.quiet()
        for kind in ["unavailable", "uncertain"]:
            ui.press(CTRL, "Return")
            key = app.read("offer")["id"]
            if kind == "uncertain":
                app.send(kind="claim", id=key)
                assert app.read("prompt")["id"] == key
            app.send(kind=kind, id=key)
            app.quiet()
            assert not (root.parent / ("inkmosphere-" + key)).exists()
            app.send(kind="claim", id=key)
            app.quiet()
        ui.press(CTRL, "Return")
        key = app.read("offer")["id"]
        ui.drag((64, 200), (90, 220))
        assert app.read("cancel")["id"] == key
        app.send(kind="claim", id=key)
        app.quiet()
        expect(path, 2, "draw")
        close(app, ui)
    print("PASS held-key focus protection, unavailable and uncertain deliveries, edit revocation and late claims", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    with isolated(args.frames) as fixture:
        selection_transition(fixture[0], fixture[2])
        for check in (copied, waiting, handoff, held_keys, named, delayed_paste):
            check(args.exe.resolve(), *fixture)
