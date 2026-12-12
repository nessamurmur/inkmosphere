"""Upgrade two trusted Linux packages in an empty home. No agent or microphone."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from desktop import gesture, sync_playwright, title


@contextlib.contextmanager
def sample(browser, exe, env):
    host = subprocess.Popen([exe, "--sample", "--no-open"], cwd=exe.parent, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        url = next((line.split()[-1] for line in host.stdout if "http://127.0.0.1" in line), "")
        assert re.fullmatch(r"http://127\.0\.0\.1:49837/#[a-f0-9-]{36}", url), "Close any running launcher"
        page = browser.new_page(viewport={"width":1024, "height":720})
        page.goto(url)
        title(page, "Paper ready", 15000)
        assert page.locator("body > *").count() == page.locator("canvas").count() == 1
        yield page
        page.close()
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(timeout=5)


def check(args, root, browser):
    home = root / "new user"
    project = home / "worker & API"
    other = home / "another project"
    for folder in (project, other):
        folder.mkdir(parents=True)
    env = dict(PATH=os.environ["PATH"], HOME=str(home), XDG_CONFIG_HOME=str(home/".config"), TMPDIR=str(root))
    config = project / "opencode.jsonc"
    settings = b'// keep the project settings\n{"autoupdate":false}\n'
    config.write_bytes(settings)
    file = Path(".opencode/plugins/inkmosphere.js")
    link = project / file
    versions = home / ".inkmosphere/versions"
    book = home / ".config/Inkmosphere/sheets/sample.paper"
    previous, current = args.previous.resolve(), args.current.resolve()
    def metadata(path):
        return json.loads((path/"version.json").read_bytes())
    assert metadata(previous)["build"] < metadata(current)["build"]

    def run(package, *flags, dest=project, action="install", succeeds=True):
        result = subprocess.run([package/"inkmosphere", action, "--project", dest, *flags],
                                env=env, cwd=dest, timeout=40, capture_output=True, text=True)
        assert (result.returncode == 0) == succeeds, (result.returncode, result.stderr[:100])
        assert config.read_bytes() == settings
        return result.stdout

    run(previous)
    run(previous, dest=other)
    before = link.read_bytes()
    older, = versions.iterdir()
    assert before == (other/file).read_bytes()
    assert older.name.encode() in before and metadata(older) == metadata(previous)
    with sample(browser, older/"inkmosphere", env) as page:
        original = page.screenshot()
        gesture(page, [(340,410),(365,450),(456,350)])
        page.reload()
        title(page, "Paper ready")
        drawn = page.screenshot(path=args.output/"before.png")
        assert drawn != original
    saved = book.read_bytes()
    print("PASS earlier installation, two project links and a reopened real sample drawing")

    assert "Would upgrade" in run(current, "--dry-run")
    assert list(versions.iterdir()) == [older] and link.read_bytes() == before
    edited = before + b"// local customization\n"
    link.write_bytes(edited)
    run(current, succeeds=False)
    assert link.read_bytes() == edited and list(versions.iterdir()) == [older]
    link.write_bytes(before)
    print("PASS upgrade dry run made no changes, local edits protected")

    assert "Upgraded" in run(current)
    updated = link.read_bytes()
    newer, = (v for v in versions.iterdir() if v != older)
    assert updated != before and newer.name.encode() in updated and metadata(newer) == metadata(current)
    run(current)
    run(older, action="unlink", succeeds=False)
    run(previous, succeeds=False)
    assert set(versions.iterdir()) == {older, newer} and link.read_bytes() == updated
    assert (other/file).read_bytes() == before and book.read_bytes() == saved
    print("PASS one-command upgrade, repeat install, refused downgrade and stale unlink, other project unchanged")

    with sample(browser, newer/"inkmosphere", env) as page:
        assert page.screenshot(path=args.output/"after.png") == drawn and book.read_bytes() == saved
        page.keyboard.press("Control+z")
        page.wait_for_timeout(200)
        page.reload()
        title(page, "Paper ready")
        assert page.screenshot(path=args.output/"undone.png") == original
    assert book.read_bytes().startswith(saved)
    print("PASS identical journal and pixels after upgrade, Undo from the new version restored the original")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("previous","current","output"):
        parser.add_argument(key,type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        app = pw.chromium.launch(executable_path="/usr/bin/chromium", chromium_sandbox=True,
                                 args=["--disable-background-networking"])
        try:
            check(args, Path(temp), app)
        finally:
            app.close()
