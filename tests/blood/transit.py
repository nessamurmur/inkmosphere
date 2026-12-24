"""Reorder real HTTP requests between Chromium and the linked launcher.

Pause only the transport. The browser draws and requests the picture, the
launcher assigns its ID, and the test chat sees the actual stdio frames.
"""
import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from portable import ORIGIN, frame, launch, post, send


def run(binary, chromium):
    with TemporaryDirectory() as tmp, launch(binary, Path(tmp), {}) as (proc, headers), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium, chromium_sandbox=True,
                                     args=["--disable-background-networking"])
        page = browser.new_page()
        page.set_default_timeout(9000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)[:150]))
        held = []

        def intercept(route):
            if route.request.post_data_json["op"] == "ask":
                held.append(route)
            else:
                route.continue_()

        def response(op):
            return page.expect_response(lambda r: r.url == ORIGIN + "/paper"
                                        and r.request.post_data_json["op"] == op)

        def submit(ticket):
            page.keyboard.press("Control+Enter")
            for _ in range(200):
                if held:
                    break
                page.wait_for_timeout(20)
            route, = held
            held.clear()
            data = route.request.post_data_json
            assert data["ticket"] == ticket and data["picture"]["ink"]["revision"] == 1
            return route

        def escape(ticket):
            with response("withdraw") as result:
                page.keyboard.press("Escape")
            expect(page).to_have_title(re.compile("^Withdrawn"))
            assert result.value.ok
            assert result.value.request.post_data_json["ticket"] == ticket

        page.route(ORIGIN + "/paper", intercept)
        page.goto(ORIGIN + "/#" + headers["X-Inkmosphere"])
        expect(page).to_have_title(re.compile("^Paper ready"))
        page.mouse.move(60, 90)
        page.mouse.down()
        page.mouse.move(250, 195, steps=8)
        with response("save") as saved:
            page.mouse.up()
        assert saved.value.ok

        # Withdraw reaches the launcher first. Releasing the held packet
        # must not create a share, even though the drawing has not changed.
        first = submit(1)
        escape(1)
        with response("ask") as late:
            first.continue_()
        assert late.value.status == 409

        # The server now gets the offer first. Its reply with the ID has
        # not yet reached the browser when Esc cancels the share.
        second = submit(2)
        reply = second.fetch()
        assert reply.ok
        old = reply.json()["id"]
        assert frame(proc) == {"kind": "offer", "id": old}
        escape(2)
        assert frame(proc) == {"kind": "cancel", "id": old}
        send(proc, id=old, kind="claim")

        # Send another request for the same ink. Even a late success for
        # the prior request must leave the new offer usable.
        third = submit(3)
        ok = third.fetch()
        current = ok.json()["id"]
        assert frame(proc) == {"kind": "offer", "id": current} and current != old
        third.fulfill(response=ok)
        with response("withdraw") as again:
            second.fulfill(response=reply)
        assert again.value.ok and again.value.request.post_data_json["id"] == old
        send(proc, id=current, kind="claim")
        prompt = frame(proc)
        assert prompt["kind"] == "prompt" and prompt["id"] == current
        assert prompt["png"] == third.request.post_data_json["picture"]["png"]
        with response("withdraw") as ended:
            page.keyboard.press("Escape")
        assert ended.value.ok
        assert frame(proc) == {"kind": "cancel", "id": current}

        # The server saw the request but the browser lost the response.
        fourth = submit(4)
        unknown = fourth.fetch().json()["id"]
        assert frame(proc) == {"kind": "offer", "id": unknown}
        with response("withdraw") as lost:
            fourth.abort("failed")
        assert lost.value.ok
        assert frame(proc) == {"kind": "cancel", "id": unknown}
        expect(page).to_have_title(re.compile("^Connection lost"))
        for uid in [old, current, unknown]:
            result = post("/tool", {"name": "read_sheet", "arguments": {"share_id": uid}})
            assert result["isError"] and prompt["png"] not in str(result)
        assert not errors, errors
        browser.close()
        print("PASS early Escape, pending ID, late response and lost response. Only the current claim got pixels.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--chromium", default="chromium")
    args = p.parse_args()
    run(args.binary.resolve(), args.chromium)
