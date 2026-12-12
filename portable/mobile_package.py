"""Bundle just the signed test APK or prepared Xcode project and sample code.

Usage after building assets and the desired platform:
  python3 portable/mobile_package.py portable/dist android ios
"""
from argparse import ArgumentParser
from pathlib import Path
import zipfile


here = Path(__file__).resolve().parent


def package(out, target):
    if target == "android":
        name = "Inkmosphere-Android"
        items = {"START-HERE.md": here / "android/README.md",
                 "Inkmosphere-Android.apk": out / "android/Inkmosphere-Android.apk"}
    else:
        name = "Inkmosphere-iOS-Xcode"
        items = {rel: here / "ios" / rel for rel in (
            "Inkmosphere.xcodeproj/project.pbxproj", "Paper.swift", "OfflineSpeech.swift",
            "Info.plist", "generated/index.html", "generated/main.js", "generated/paper.css",
            "README.md")}
    items["LICENSE"] = here.parent / "LICENSE"
    items["version.json"] = here / "host/version.json"
    items["THIRD-PARTY.txt"] = out / "THIRD-PARTY.txt"
    items["PROJECT.md"] = here / "PROJECT.md"
    for file in sorted((here.parent / "examples/worker").iterdir()):
        if file.suffix in {".py", ".md", ".txt"}:
            items["example/" + file.name] = file

    dest = out / (name + ".zip")
    temp = dest.with_suffix(".zip.part")
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for rel, path in items.items():
            if path.is_symlink() or not path.is_file():
                raise ValueError("Missing or unexpected file for " + rel)
            archive.writestr(name + "/" + rel, path.read_bytes())
    with zipfile.ZipFile(temp) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP verification failed")
    temp.replace(dest)
    print(dest)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("targets", nargs="+", choices=("android", "ios"))
    args = parser.parse_args()
    for platform in args.targets:
        package(args.out, platform)
