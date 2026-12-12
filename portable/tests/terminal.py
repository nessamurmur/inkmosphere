"""Use real OpenCode terminal input, a disposable project and a scripted provider."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time
import wave

HERE = Path(__file__).resolve()
FIXTURE = HERE.parents[2] / "proofs/opencode/terminal"


def launch(cli, package, audio, output):
    output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="paper-terminal-") as name:
        home = Path(name)
        work = home / "project"
        work.mkdir()
        (work / ".offline-test").touch()
        env = {k:os.environ[k] for k in ("PATH", "PYTHONPATH") if k in os.environ}
        env.update(HOME=name, TMPDIR=name, OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_MODELS_FETCH="1",
                   GDK_BACKEND="x11", GTK_USE_PORTAL="0", LANG="C.UTF-8", XDG_CURRENT_DESKTOP="X-Generic")
        for key in ("CONFIG_HOME","DATA_HOME","CACHE_HOME","STATE_HOME","RUNTIME_DIR"):
            path = home / key
            path.mkdir(mode=0o700)
            env["XDG_" + key] = str(path)
        # xdg-open treats percent sequences in BROWSER as placeholders.
        # Pad the short fake-mic clip so it cannot loop within the press.
        with wave.open(str(audio/"return.wav"),"rb") as take, wave.open(str(home/"mic.wav"),"wb") as mic:
            mic.setparams(take.getparams())
            mic.writeframes(take.readframes(take.getnframes()))
            mic.writeframes(bytes(6*take.getframerate()*take.getnchannels()*take.getsampwidth()))
        env.update(XDG_DATA_DIRS=env["XDG_DATA_HOME"], XDG_CONFIG_DIRS=env["XDG_CONFIG_HOME"])
        env["BROWSER"] = ("/usr/bin/chromium --no-first-run --no-default-browser-check "
                          "--disable-background-networking --disable-sync --window-position=0,0 "
                          "--window-size=1024,720 --user-data-dir=" + str(home / "browser") +
                          " --use-fake-device-for-media-stream --use-fake-ui-for-media-stream "
                          "--use-file-for-fake-audio-capture=" + str(home / "mic.wav") + " --app=%s")
        config = {
            "plugins":[str(FIXTURE)],
            "model":"inktest/tape",
            "providers":{"inktest":{
                "env":[], "name":"Offline check", "package":"@opencode/ai/providers/openai-compatible",
                "settings":{"baseURL":"https://inktest.invalid/v1"},
                "models":{"tape":{"name":"Scripted peer","capabilities":{
                    "input":["text","image"],"output":["text"],"tools":True,
                }}},
            }},
            "policies":[{"action":"provider.use", "resource":"opencode", "effect":"deny"}],
        }
        settings = work / "opencode.jsonc"
        settings.write_text(json.dumps(config))
        sp.run([package/"inkmosphere","install","--project",work], cwd=package, env=env,
               check=True, capture_output=True, timeout=30)
        assert settings.read_text()==json.dumps(config)
        assert "2.5.1" in sp.check_output([cli,"--version"], text=True, cwd=work, env=env)
        available = sp.check_output([cli,"models","--standalone"], text=True, cwd=work, env=env, timeout=20)
        assert available.strip()=="inktest/tape", "Use only the isolated offline fixture"
        print("PASS fresh native install, untouched JSONC, real CLI 2.5.1, only the scripted model")
        try:
            sp.run(["xvfb-run","-a","-s","-screen 0 1540x930x24 -nolisten tcp -noreset",
                    sys.executable,"-Bu",HERE,cli,package,audio,output,"--private"], env=env,
                   cwd=work, check=True, timeout=132, stdin=sp.DEVNULL)
        finally:
            if (work/"events").exists():
                shutil.copyfile(work/"events",output/"events.txt")
    print("PASS disposable OpenCode data, journal and browser profile removed")


def verify(cli, output):
    from Xlib import X, XK, display, error
    from Xlib.ext import xtest
    from PIL import Image
    home = Path.home()
    assert home==Path(os.environ["TMPDIR"]) and Path(os.environ["XAUTHORITY"]).is_relative_to(home)
    assert Path.cwd()==home/"project" and Path(".offline-test").exists()
    d = display.Display()
    root = d.screen().root
    assert not root.query_tree().children
    tui = sp.Popen(["xfce4-terminal","--disable-server","--hide-menubar","--hide-toolbar",
                    "--hide-scrollbar","--geometry=108x31","--font=DejaVu Sans Mono 14",
                    "--color-bg=#141619","--color-text=#f9f7ee","--execute",cli,"--standalone"])
    def wait(seconds):
        d.sync()
        time.sleep(seconds)

    def change(key, down):
        code = d.keysym_to_keycode(XK.string_to_keysym(key))
        assert code
        xtest.fake_input(d, X.KeyPress if down else X.KeyRelease, code)
        wait(.04)

    def press(key):
        change(key,True)
        change(key,False)

    def write(text):
        for char in text:
            press({"/":"slash", " ":"space"}.get(char,char))

    def focus(window):
        window.configure(stack_mode=X.Above)
        window.set_input_focus(X.RevertToParent,X.CurrentTime)
        wait(.45)

    def capture(window, name):
        wait(.3)
        g = window.get_geometry()
        raw = window.get_image(0,0,g.width,g.height,X.ZPixmap,0xffffffff).data
        file = output/(name+".png")
        Image.frombytes("RGB",(g.width,g.height),raw,"raw","BGRX").save(file)
        return file

    def find_window(browser=False):
        atom = d.intern_atom("_NET_WM_NAME")
        for _ in range(195):
            for window in root.query_tree().children:
                try:
                    if window.get_attributes().map_state!=X.IsViewable or window.get_geometry().width<520:
                        continue
                    if browser:
                        title = window.get_full_property(atom,X.AnyPropertyType)
                        if not title or b"Paper ready" not in title.value:
                            continue
                    focus(window)
                    return window
                except error.BadWindow:
                    pass
            wait(.1)
        print("Sample journal", any((home/"CONFIG_HOME").rglob("sample.paper")),
              "browser profile", (home/"browser/Default").is_dir())
        raise AssertionError("Expected a visible application window")

    def until(label, seconds=15):
        for _ in range(seconds*10):
            if Path("events").exists():
                events=Path("events").read_text().splitlines()
                if label in events:
                    return
                if set(events)-{"installed","ready","spoken words and picture","MCP image matched",
                               "ink matched","proposal returned"}:
                    raise AssertionError("Offline provider rejected an unexpected turn")
            wait(.1)
        raise AssertionError("Missing offline test event " + label)

    term = None
    try:
        term = find_window()
        wait(5.4)
        check = capture(term,"cli")
        text = sp.check_output(["tesseract",check,"stdout","--psm","6"],text=True,stderr=sp.DEVNULL)
        assert "Scripted" in text and "Offline" in text
        until("installed")
        write("keep the queue in memory")
        press("Return")
        until("ready")
        wait(.9)
        write("/paper")
        capture(term,"command")
        write(" sample")
        capture(term,"command-sample")
        press("Return")
        paper = find_window(True)
        assert (home/"browser/Default").is_dir()
        wait(.8)
        journal, = (home/"CONFIG_HOME"/"Inkmosphere"/"sheets"/"linked").glob("*/sample.paper")
        initial = journal.read_bytes()
        assert initial.count(b"\n")==44
        assert "spoken words and picture" not in Path("events").read_text()
        capture(paper,"sample")
        print("PASS /paper sample typed in the same terminal opened the installed sheet in Chromium")
        change("Shift_L",True)
        change("v",True)
        wait(4.35)
        change("v",False)
        change("Shift_L",False)
        until("proposal returned",58)
        wait(1)
        capture(paper,"preview")
        assert journal.read_bytes()==initial
        assert Path("events").read_text().splitlines().count("spoken words and picture")==1
        shutil.copyfile("picture.png",output/"picture.png")
        change("Control_L",True)
        press("k")
        change("Control_L",False)
        wait(.7)
        assert journal.read_bytes().count(b"\n")==45
        capture(paper,"kept")
        focus(term)
        capture(term,"answer")
        print("PASS one spoken turn and PNG in that chat, matched MCP picture and ink, review before Keep")
        write("/paper stop")
        press("Return")
        wait(.8)
    except Exception:
        if term:
            focus(term)
            capture(term,"inspect")
        raise
    finally:
        if term is not None and tui.poll() is None:
            focus(term)
            for _ in range(2):
                if tui.poll() is not None:
                    break
                change("Control_L",True)
                press("c")
                change("Control_L",False)
                wait(.5)
        if tui.poll() is None:
            tui.terminate()
            tui.wait(timeout=8)
        d.close()


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("cli","package","audio","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--private",action="store_true",help=argparse.SUPPRESS)
    opts=parser.parse_args()
    if opts.private:
        verify(opts.cli,opts.output)
    else:
        launch(opts.cli.resolve(),opts.package.resolve(),opts.audio.resolve(),opts.output.resolve())
