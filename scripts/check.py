"""Check local guide links and the example project without installing dependencies."""

from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
GUIDES = (
    ".", ".github", "android", "docs", "examples/worker", "portable",
    "portable/android", "portable/ios", "proofs", "proofs/opencode", "site",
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


if __name__ == "__main__":
    check_links()
    for command in (["-m", "unittest", "-v", "test_worker"], ["check_model.py"]):
        subprocess.run(
            [sys.executable, "-B", *command],
            check=True, cwd=ROOT / "examples/worker",
        )
