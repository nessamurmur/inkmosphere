"""Exercise an extracted, unmodified Linux package with Bombadil and Chromium."""
import argparse
import contextlib
import errno
import json
import os
from pathlib import Path
import platform
import re
import select
import shutil
import subprocess
import tempfile
import time
import zlib

HERE = Path(__file__).resolve().parent
BOMBADIL = HERE / "node_modules/@antithesishq/bombadil/binaries" / (
    "bombadil-linux-arm64" if platform.machine() == "aarch64" else "bombadil-linux-x64")
SAMPLE = HERE.parents[1] / "portable/host/assets/sample.json"


def check(value, reason):
    if not value:
        raise SystemExit(reason)


@contextlib.contextmanager
def process(args, env, **kwargs):
    p = subprocess.Popen(args, env=env, stderr=subprocess.DEVNULL, **kwargs)
    try:
        yield p
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


@contextlib.contextmanager
def isolated_home():
    root = tempfile.mkdtemp()
    try:
        yield root
    finally:
        # Chromium can still flush its profile after the parent exits.
        for attempt in range(11):
            try:
                shutil.rmtree(root)
                break
            except OSError as error:
                if attempt == 10 or error.errno not in (errno.ENOENT, errno.ENOTEMPTY):
                    raise
                if not Path(root).exists():
                    break
                time.sleep(.1)


def journal(book):
    header, rows = book.read_bytes().split(b"\t", 1)
    check(header == b"Digital Paper 1" and rows.endswith(b"\n"), "Incomplete journal")
    events, seen = [], set()
    for base, row in enumerate(rows.splitlines()):
        crc, body = row.split(b"\t", 1)
        check(int(crc) == zlib.crc32(body), "Bad journal checksum")
        event = json.loads(body)
        check(event["id"] not in seen and event["base"] == base, "Duplicate or gap")
        seen.add(event["id"])
        check(event["change"]["kind"] == "draw", "Unexpected saved edit")
        events.append(event)
    sample = json.loads(SAMPLE.read_text())
    check(events[:len(sample)] == sample, "Wrong sample or modified prefix")
    return len(events), len(events) - len(sample)


def audit(rows, book):
    ready = []
    actions = []
    for entry in rows:
        if "error" in entry:
            check(entry == rows[-1] and entry["error"]["kind"] == "time_limit",
                  "Bombadil driver error")
            continue
        meta = entry["metadata"]
        check(not meta["violations"], "Property violation")
        for item in meta["snapshots"]:
            if item["name"] == "page" and item["value"]["ready"]:
                ready.append((entry["index"], item["value"]))
                actions.append(json.dumps(meta["action"]))
    check(len(ready) >= 15, "Insufficient states after load")
    check(all(p["paperOnly"] and p["passive"] and p["local"] for _, p in ready),
          "Unexpected UI, submission or network activity")
    counts = {kind:sum(kind in a for a in actions) for kind in
              ("MouseDrag", "SetViewport", "lostFocus", "lostShift", "PressKey")}
    playing = [i for i, p in ready if p["playing"]]
    check(all(counts.values()) and playing, "Incomplete action coverage. Run longer.")
    total, changed = journal(book)
    requests = ready[-1][1]["paperCalls"]
    check(requests >= 110 and ready[-3][1]["paperCalls"] == requests,
          "Did not reach a settled journal. Increase --seconds.")
    # One open plus one local save per event, including the sample.
    check(requests == total+1,
          f"Unexpected traffic: {requests} local responses, {total} records ({changed} new), {counts}")
    check(changed == counts["MouseDrag"], "Lost drag or duplicate commit")
    print(json.dumps(dict(ready_states=len(ready), actions=counts, playing_states=len(playing),
                          saved=total, added=changed, local_requests_sampled=requests, violations=0)))
    return sorted({ready[0][0], playing[len(playing)//2], ready[-1][0]})


def run(args, control):
    # Stderr and trace metadata can contain a short-lived private address.
    # Retain only aggregate counters and optional canvas-only screenshots.
    with isolated_home() as temp, contextlib.ExitStack() as stack:
        root = Path(temp)
        env = dict(PATH=os.environ["PATH"], HOME=temp, TMPDIR=temp, LANG="C.UTF-8", NO_COLOR="1")
        data, profile, trace = root/"data", root/"profile", root/"trace.bin"
        flags = [args.launcher.resolve(), "--data", data, "--sample"]
        if args.linked:
            # Observe the launch and fail on even an offer. No conversation,
            # prompt relay or provider is needed for this negative property.
            opener = root/"open"
            opener.write_text('#!/bin/sh\numask 077\nprintf "%s\\n" "$1" >"$HOME/launch"\n')
            opener.chmod(0o700)
            env.update(BROWSER=str(opener)+" %s", XDG_CURRENT_DESKTOP="X-Generic")
            paper = stack.enter_context(process(flags+["--conversation"], env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0))
            check(paper.stdout.readline().strip()==b'{"kind":"ready"}', "No ready signal")
            for _ in range(80):
                if (root/"launch").exists() and (root/"launch").stat().st_size:
                    break
                time.sleep(.1)
            check((root/"launch").exists(), "No test browser launch")
            private = (root/"launch").read_text().strip()
        else:
            paper = stack.enter_context(process(flags+["--no-open"],env,stdout=subprocess.PIPE,text=True))
            private = next((line.split()[-1] for line in paper.stdout if "http://127.0.0.1:" in line), "")
        check(re.fullmatch(r"http://127\.0\.0\.1:49837/#[0-9a-f-]{36}", private),
              "Cannot start private launcher. Close any other running Inkmosphere first.")
        browser = stack.enter_context(process(
            [args.chromium, "--headless", "--no-first-run", "--no-default-browser-check",
             "--disable-background-networking", "--user-data-dir="+str(profile),
             "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
             "--use-fake-device-for-media-stream", "about:blank"], env, stdout=subprocess.DEVNULL))
        port_file = profile / "DevToolsActivePort"
        for _ in range(100):
            if port_file.exists() or browser.poll() is not None:
                break
            time.sleep(.1)
        check(port_file.exists(), "Isolated sandboxed Chromium failed to start")
        port = int(port_file.read_text().splitlines()[0])
        seconds = 10 if control else args.seconds
        spec = HERE / ("control.ts" if control else "paper.ts")
        try:
            result = subprocess.run([
                BOMBADIL, "browser", "test-external", "--create-target", "--remote-debugger",
                "http://127.0.0.1:"+str(port), "--time-limit", str(seconds)+"s",
                "--exit-on-violation", "--output-path", trace, private, spec
            ], env=env, capture_output=True, text=True, timeout=seconds+40)
        except subprocess.TimeoutExpired:
            raise SystemExit("Bombadil timed out")
        output = result.stdout + result.stderr
        if args.linked:
            check(not select.select([paper.stdout],[],[],0)[0], "Unexpected linked offer or closed pipe")
        if control:
            check(result.returncode == 2 and "mustFailWhenReady was violated" in output,
                  "Negative control did not flag a loaded sheet")
            print("Bombadil caught intentional mustFailWhenReady violation")
            return
        if result.returncode:
            failed = re.findall(r"(\w+) was violated", output)
            raise SystemExit("Bombadil failed: " + (", ".join(failed) or "test driver error"))
        report = subprocess.run([BOMBADIL, "trace", trace, "--json"], capture_output=True,
                                text=True, env=env, check=True)
        frames = audit([json.loads(line) for line in report.stdout.splitlines()], data/"sample.paper")
        if args.frames:
            args.frames.mkdir(parents=True, exist_ok=False)
            for index in frames:
                subprocess.run([BOMBADIL, "trace", trace, "--state", str(index),
                                "--screenshots", args.frames.resolve()],
                               capture_output=True, check=True, env=env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("launcher", type=Path)
    parser.add_argument("--chromium", default="chromium")
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--linked", action="store_true", help="Observe linked mode without accepting any offers")
    parser.add_argument("--frames", type=Path)
    options = parser.parse_args()
    run(options, True)
    run(options, False)
