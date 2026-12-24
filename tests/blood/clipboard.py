"""Replay every modeled clipboard edge on a private X server."""
import argparse
from collections import deque
from io import BytesIO
import json
from pathlib import Path
import subprocess

from PIL import Image
from Xlib import X

from desktop import CTRL, SHIFT, events, expect, isolated, launch, wait_for
from session import clipboard, close


def state(view):
    return view["tall"], view["owned"]


def walk(edges):
    """Cover all edges in a single app. Use shortest paths between uncovered ones."""
    lookup = {(state(e["before"]), e["input"]): e for e in edges}
    remaining = set(lookup)
    assert len(edges) == len(remaining) == 30
    current = (False, None)
    while remaining:
        queue = deque([(current, [])])
        visited = set()
        while queue:
            start, path = queue.popleft()
            if start in visited:
                continue
            visited.add(start)
            choices = [key for key in lookup if key[0] == start]
            todo = [key for key in choices if key in remaining]
            if todo:
                path.append(todo[0])
                break
            for key in choices:
                queue.append((state(lookup[key]["after"]), path + [key]))
        else:
            raise AssertionError("Unreachable clipboard edge")
        for key in path:
            assert key[0] == current
            remaining.discard(key)
            edge = lookup[key]
            yield edge
            current = state(edge["after"])


def replay(exe, oracle):
    edges = json.loads(subprocess.check_output([oracle, "--clipboard"], timeout=20))
    with isolated(None) as (env, root, ui):
        path = root / "named/paste.paper"
        board = ui.display.intern_atom("CLIPBOARD")
        other = ui.root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)

        def take():
            other.set_selection_owner(board, X.CurrentTime)
            ui.display.sync()
            assert ui.display.get_selection_owner(board) == other

        def picture(tall):
            pic = Image.open(BytesIO(clipboard(ui, "image/png")))
            assert pic.format == "PNG"
            pic = pic.convert("RGBA")
            assert pic.getchannel("A").getextrema() == (255, 255)
            assert (pic.height > pic.width) == tall
            center = pic.getpixel((pic.width // 2, pic.height // 2))
            assert (center == (255,) * 4) if tall else (center[0] < 100)
            return pic.size, pic.tobytes()

        take()
        images = {}
        with launch(exe, env, "--name", "paste") as app:
            ui.focus("paste · Inkmosphere")
            ui.drag((110, 120), (210, 120))
            count = 1
            expect(path, count, "draw")
            for edge in walk(edges):
                action = edge["input"]
                tall, owned = state(edge["after"])
                if action == "Edit":
                    if tall:
                        ui.drag((110, 420), (210, 420))
                    else:
                        ui.press(CTRL, "z")
                    count += 1
                    expect(path, count, "draw" if tall else "undo_ink")
                elif action == "Lose":
                    take()
                elif action == "Copy":
                    ui.press(CTRL, SHIFT, "c")
                elif action == "Refuse":
                    ui.press("r")
                    ui.press(CTRL, SHIFT, "c")
                    ui.press("Escape")
                else:
                    assert action == "Paste" and edge["sent"] == owned
                assert len(events(path)) == count, edge
                if owned is None:
                    assert ui.display.get_selection_owner(board) == other, edge
                else:
                    wait_for(lambda: ui.display.get_selection_owner(board) not in (other, X.NONE), "owner")
                    value = picture(owned)
                    assert images.setdefault(owned, value) == value, edge
                    if action == "Paste":
                        assert picture(owned) == value
            assert set(images) == {True, False}
            close(app, ui)
        other.destroy()
    print("PASS 30 Clipboard transitions including lost ownership, refused copy and repeated paste")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("oracle", type=Path)
    options = parser.parse_args()
    replay(options.exe.resolve(), options.oracle.resolve())
