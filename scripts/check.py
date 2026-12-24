"""Check versions, links, recorded measurements and the example without installing dependencies."""

import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
GUIDES = (
    ".", ".github", "android", "docs", "examples/search", "examples/worker", "portable",
    "portable/android", "portable/ios", "proofs", "proofs/opencode", "site",
    "paper/models", "proofs/packaged", "quint",
)


def check_links():
    """Check the project's inline links and images. Do not contact external hosts."""
    count = 0
    broken = []
    for directory in GUIDES:
        for path in sorted((ROOT / directory).glob("*.md")):
            for link in re.finditer(r"\[[^\]]*]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
                url = urlsplit(link[1])
                if url.scheme or url.netloc or not url.path:
                    continue
                target = (path.parent / unquote(url.path)).resolve()
                count += 1
                if not target.is_relative_to(ROOT) or not target.exists():
                    broken.append(f"{path.relative_to(ROOT)} → {link[1]}")
    if broken:
        raise SystemExit("Unresolved links\n" + "\n".join(broken))
    print(f"PASS {count} local guide links and images", flush=True)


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
    subprocess.run([sys.executable, "-B", "proofs/measurements/check.py"], check=True, cwd=ROOT)
    for command in (["-m", "unittest", "-v", "test_worker"], ["check_model.py"]):
        subprocess.run(
            [sys.executable, "-B", *command],
            check=True, cwd=ROOT / "examples/worker",
        )
