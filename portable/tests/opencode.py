"""Use a private X11 display, a real OpenCode SDK and a scripted local provider."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from desktop import gesture, opened, request, speak, sync_playwright, title
from dialogue import turns


def replay(opts, browser):
    with tempfile.TemporaryDirectory() as root:
        home = Path(root)
        audio = home/"mic.wav"
        shutil.copyfile(opts.wav, audio)
        with opened(opts, browser, not opts.case, audio) as case:
            check(opts, home, audio, *case)


def check(opts, home, audio, page, folder, _):
    root = str(home)
    (home/"project").mkdir()
    (home/"node_modules").symlink_to(opts.tools.resolve()/"node_modules", target_is_directory=True)
    shutil.copyfile(Path(__file__).resolve().parents[2]/"proofs/opencode/check.mjs", home/"check.mjs")
    env = {k: os.environ[k] for k in ("PATH","LANG","DISPLAY","XAUTHORITY") if k in os.environ}
    env.update(HOME=root, TMPDIR=root, OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_MODELS_FETCH="1")
    for key in ("CONFIG_HOME","DATA_HOME","CACHE_HOME","STATE_HOME","RUNTIME_DIR"):
        path = home/key
        path.mkdir(mode=0o700)
        env["XDG_"+key] = str(path)
    story = turns(opts, page, folder, audio) if opts.case else None
    if not story:
        original = (folder/"sample.paper").read_bytes()
    command = ["node", home/"check.mjs", opts.binary.parent, home/"node_modules/.bin/mcporter",
               opts.output, opts.case or "portable"]
    host = subprocess.Popen(command, cwd=home/"project", env=env, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    seen = []
    try:
        for line in host.stdout:
            if line.startswith("PASS"):
                print(line.strip())
            if not line.startswith("READY "):
                continue
            action = line.strip().split()[-1]
            seen.append(action)
            if story:
                assert next(story) == action
            elif action == "whole":
                speak(page, opts.wav if opts.recorder_clock else None)
                request(page)
            elif action == "region":
                page.keyboard.press("r")
                gesture(page, [(40,164), (286,304)])
                title(page,"Region selected")
                request(page)
            else:
                page.keyboard.press("Escape")
                title(page,"Withdrawn")
                page.wait_for_timeout(180)
            print(action, file=host.stdin, flush=True)
        assert host.wait(timeout=15) == 0
        if story:
            assert seen == (["ask","clarify","motion","done"] if opts.case == "late" else ["ask","clarify","done"])
        else:
            assert seen == ["whole","withdraw-whole","region","withdraw-region"]
            assert original == (folder/"sample.paper").read_bytes()
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("tools", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--wav", type=Path, required=True)
    parser.add_argument("--case", choices=["late","undo"])
    parser.add_argument("--reply", type=Path)
    parser.add_argument("--motion", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--recorder-clock", action="store_true",
                        help="Schedule each desktop WAV on the recorder's Web Audio clock")
    args = parser.parse_args()
    if bool(args.reply) != bool(args.case):
        parser.error("Give --case and --reply together")
    if bool(args.motion) != (args.case == "late"):
        parser.error("Use --motion with the late case only")
    args.headful = True
    args.binary = args.binary.resolve()
    args.program = [str(args.binary)]
    args.output = args.output.resolve()
    args.output.mkdir(exist_ok=False)
    with sync_playwright() as pw:
        replay(args, pw)
