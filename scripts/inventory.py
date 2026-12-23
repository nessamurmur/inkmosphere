"""Write a deterministic skill archive and the relocatable package inventory."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def inventory(root: Path):
    release = json.loads((root / "version.json").read_bytes())
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symbolic link in package: {path}")
        if path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            files.append({"name": path.relative_to(root).as_posix(), "sha256": digest})
    with (root / "files.json").open("x", encoding="utf-8") as out:
        json.dump({"release": release, "files": files}, out, indent=2)
        out.write("\n")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    with zipfile.ZipFile(root / "paper.zip", "x") as skill:
        name = "paper/SKILL.md"
        skill.writestr(zipfile.ZipInfo(name), (root / name).read_bytes())
    inventory(root)
