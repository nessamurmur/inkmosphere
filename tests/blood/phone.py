"""Pair both launcher generations through a fake adb and a real Unix socket."""
import argparse
import contextlib
import json
from pathlib import Path
import re
import socket
import subprocess
import tempfile

from portable import EVENT, PICTURE, ORIGIN, frame, post, send, wait_for

ADB = r'''#!/bin/sh
set -eu
cd "$HOME"
if [ "$*" = "devices -l" ]; then
    printf 'List of devices attached\n%s\n\n' "$DEVICES"
    exit 0
fi
[ "$1 $2" = "-t 17" ]
shift 2
case "$1 $2" in
    "reverse --no-rebind")
        echo "$3" > reverse
        printf '%s' "${4#localfilesystem:}" > path
        [ "$MODE" != "route" ] ;;
    "shell -T")
        read -r ticket
        case "$*" in *"$ticket"*) exit 1;; esac
        read -r name < reverse
        case "$*" in *"am start -n dev.inkmosphere.project/dev.inkmosphere.LinkedActivity --es socket ${name#localabstract:} --es ticket "*) ;; *) exit 1;; esac
        printf '%s' "$ticket" > ticket
        [ "$MODE" != "start" ] ;;
    "reverse --remove")
        read -r name < reverse
        [ "$name" = "$3" ]
        echo clean >> done ;;
    *) exit 1 ;;
esac
'''
DEVICE = "serial device product:test transport_id:17"


@contextlib.contextmanager
def pairing(binary, mode, devices=DEVICE):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="ink-test-") as temp:
        root = Path(temp)
        adb = root / "adb"
        adb.write_text(ADB)
        adb.chmod(0o700)
        env = dict(PATH=temp, HOME=temp, TMPDIR=temp, DEVICES=devices, MODE=mode)
        with subprocess.Popen([binary, "--conversation", "--phone", "--data", root / "book"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=env, bufsize=0) as p:
            try:
                yield root, p
            finally:
                if p.poll() is None:
                    p.stdin.close()
                    try:
                        p.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        p.kill()


def peer(root, p):
    def check():
        assert p.poll() is None, p.stderr.read()
        return (root / "ticket").exists() and (root / "ticket").read_text()
    ticket = wait_for(check)
    assert re.fullmatch("[a-f0-9]{64}", ticket)
    assert re.fullmatch("localabstract:inkmosphere-[a-f0-9]{32}\n", (root / "reverse").read_text())
    listener = (root / "path").read_text()
    assert str(root) in listener and (Path(listener).parent.stat().st_mode & 0o077) == 0
    device = socket.socket(socket.AF_UNIX)
    device.settimeout(4)
    device.connect(listener)
    return device, ticket.encode()


def no_mapping(root):
    assert (root / "done").read_text() == "clean\n"
    listener = Path((root / "path").read_text())
    assert not listener.exists() and not listener.parent.exists()


def failures(binary, timeout):
    for devices in ["", "x offline transport_id:17", "x unauthorized transport_id:17",
                    "x device", DEVICE + "\ny device transport_id:18", "x device transport_id:0"]:
        with pairing(binary, "none", devices) as (root, p):
            assert p.wait(timeout=4) != 0 and not (root / "reverse").exists()
            assert not p.stdout.read()
    for mode in ["route", "start", "wrong", "truncated"] + (["timeout"] if timeout else []):
        with pairing(binary, mode) as (root, p):
            if mode in {"wrong", "truncated", "timeout"}:
                device, ticket = peer(root, p)
                with device:
                    if mode == "wrong":
                        device.sendall(b"!"*64+b'\n{"op":"open"}\n')
                    elif mode == "truncated":
                        device.sendall(ticket[:8])
                        device.shutdown(socket.SHUT_WR)
                    assert p.wait(timeout=12) != 0
            else:
                assert p.wait(timeout=4) != 0
            assert not p.stdout.read()
            no_mapping(root)
    print("PASS only one authorized transport, no command-line ticket, cleanup on every failed pairing")


def connected(binary, fragmented):
    with pairing(binary, "ok") as (root, p):
        device, ticket = peer(root, p)
        with device, device.makefile("rb") as rx:
            def request(**fields):
                device.sendall(json.dumps(fields).encode()+b"\n")
                return json.loads(rx.readline())

            first = ticket + b'\n{"op":"open"}\n'
            if fragmented:
                for b in first:
                    device.sendall(bytes([b]))
            else:
                device.sendall(first)
            assert frame(p) == {"kind": "ready"}
            opened = json.loads(rx.readline())
            no_mapping(root)
            assert opened["connected"] and not opened["events"]
            tab = opened["tab"]
            post("/paper", {"op": "open"}, 409, Origin=ORIGIN, **{"X-Inkmosphere": ticket.decode()})
            assert request(op="save", event=EVENT, tab=tab) == {"ok": True}
            ask = dict(op="ask", ticket=1, picture=PICTURE, tab=tab)
            key = request(**ask)["id"]
            assert "error" in request(**ask)
            assert frame(p) == {"kind": "offer", "id": key}
            send(p, id=key, kind="claim")
            prompt = frame(p)
            assert prompt == dict(kind="prompt", scope="line", png=PICTURE["png"], voice=PICTURE["voice"], id=key)
            send(p, id=key, kind="queued")
            result = post("/tool", dict(name="read_sheet", arguments=dict(share_id=key)))
            assert result["content"][1]["data"] == PICTURE["png"]
            pending = request(**{**ask, "ticket": 2})["id"]
            offer = frame(p)
            if offer["kind"] == "cancel":
                assert offer["id"] == key
                offer = frame(p)
            assert offer == {"kind": "offer", "id": pending}
            before = (root / "book/page.paper").read_bytes()
        assert p.wait(timeout=4) == 0, p.stderr.read()
        assert (root / "book/page.paper").read_bytes() == before
        assert b'"prompt"' not in p.stdout.read()
    print("PASS paired page, authenticated first command, real save, repeated-ticket refusal, MCP and revoke on disconnect")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binaries", nargs="+", type=Path)
    parser.add_argument("--timeout", action="store_true")
    options = parser.parse_args()
    for binary in options.binaries:
        failures(binary.resolve(), options.timeout)
        connected(binary.resolve(), False)
        connected(binary.resolve(), True)
