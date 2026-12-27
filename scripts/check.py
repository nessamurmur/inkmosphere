from functools import cache
import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
CUTS = (
    ("scripts/package-linux.sh", "NATIVE.md", "## Build from source"),
    ("scripts/package-linux.sh", "PLATFORMS.md", "## Paper and voice"),
    ("scripts/package-linux.sh", "START-HERE.md", "(NATIVE.md)"),
    ("portable/assets.py", "portable/web/runtime.js", "../../scripts/opencode/abi.mjs"),
)


def guides():
    ignored = {".git"} | {line.strip("/") for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
                          if line.endswith("/")}
    for folder, names, files in ROOT.walk():
        names[:] = [name for name in names
                    if ignored.isdisjoint((name, (folder / name).relative_to(ROOT).as_posix()))]
        yield from (folder / name for name in files if name.endswith(".md"))


@cache
def anchors(guide):
    text = re.sub(r"^```.*?^```$", "", guide.read_text(encoding="utf-8"), flags=re.MULTILINE | re.DOTALL)
    return {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
            for title in re.findall(r"^#{1,6} (.+)$", text, re.MULTILINE)}


def check_links():
    count = 0
    broken = []
    for path in sorted(guides()):
        for link in re.finditer(r"\[[^\]]*]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
            url = urlsplit(link[1])
            if url.scheme or url.netloc:
                continue
            target = (path.parent / unquote(url.path)).resolve() if url.path else path
            count += 1
            if (not target.is_relative_to(ROOT) or not target.exists()
                    or url.fragment and target.suffix == ".md" and unquote(url.fragment) not in anchors(target)):
                broken.append(f"{path.relative_to(ROOT)} → {link[1]}")
    if broken:
        raise SystemExit("Unresolved links\n" + "\n".join(broken))
    print(f"PASS {count} local guide links and images", flush=True)


def check_cuts():
    for script, source, text in CUTS:
        contents = (ROOT / source).read_text(encoding="utf-8")
        if (text not in (contents.splitlines() if text.startswith("#") else contents)
                or text not in (ROOT / script).read_text(encoding="utf-8")):
            raise SystemExit(f"{script} and {source} disagree on “{text}”")
    print(f"PASS {len(CUTS)} headings and links that the build scripts cut on", flush=True)


def check_versions():
    release = json.loads((ROOT / "portable/host/version.json").read_bytes())
    for program in ("app", "host"):
        entry = ROOT / "paper" / program / "main.blood"
        source = entry.read_text(encoding="utf-8").splitlines()
        if f'pub const VERSION: str = "{release["version"]}"' not in source:
            raise SystemExit(f"Check the release version in {entry.relative_to(ROOT)}")
        if program == "host" and f'pub const BUILD: u32 = {release["build"]}' not in source:
            raise SystemExit(f"Check the build in {entry.relative_to(ROOT)}")
    info = plistlib.loads((ROOT / "portable/ios/Info.plist").read_bytes())
    if (info["CFBundleVersion"] != str(release["build"])
            or info["CFBundleShortVersionString"] != release["version"]):
        raise SystemExit("Check the iOS release version and build")
    print(f"PASS desktop and mobile versions agree on {release['version']}, build {release['build']}")


if __name__ == "__main__":
    check_versions()
    check_links()
    check_cuts()
    for script in ("scripts/test_check.py", "scripts/test_build.py", "proofs/measurements/check.py"):
        subprocess.run([sys.executable, "-B", script], check=True, cwd=ROOT)
    for command in (["-m", "unittest", "-v", "test_worker"], ["check_model.py"]):
        subprocess.run(
            [sys.executable, "-B", *command],
            check=True, cwd=ROOT / "examples/worker",
        )
