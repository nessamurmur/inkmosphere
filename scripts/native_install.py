"""Install the packaged Rust and Gleam app for the current Linux user."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
# scripts/package-linux.sh pins only files shipped in this package.
PINS = None


def ordinary(path):
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")
    return path


def digest(path):
    with ordinary(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    if path.resolve() != path:
        raise ValueError(f"Check the link at {path} before installing.")
    if not path.exists():
        return None
    if ordinary(path).stat().st_size > 2 << 20:
        raise ValueError(f"Review the existing file at {path}.")
    return path.read_bytes()


def install_files(destination, dry_run):
    files = PINS | {"install.py": digest(ROOT / "install.py")}

    def verify(directory):
        for name, expected in files.items():
            if digest(directory / name) != expected:
                raise ValueError(f"Different contents in {directory / name}. Use the complete matching package.")

    if dry_run or destination.exists():
        verify(ROOT)
        if destination != ROOT and destination.exists():
            verify(destination)
        return
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".install-") as tmp:
        stage = Path(tmp) / "app"
        for name in files:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ordinary(ROOT / name), path)
            executable = name in ("inkmosphere", "runtime/sheet.sh") or name.startswith("runtime/erts/bin/")
            path.chmod(0o700 if executable else 0o600)
        verify(stage)
        stage.rename(destination)


def check(app, version):
    subprocess.run([app, "--check"], check=True, timeout=15)
    commands = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                    "clientInfo": {"name": "inkmosphere-setup", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
    ]
    wire = "".join(json.dumps(dict(cmd, jsonrpc="2.0")) + "\n" for cmd in commands)
    result = subprocess.run([app, "mcp"], check=True, timeout=10, text=True, input=wire, stdout=subprocess.PIPE)
    hello, listing = [json.loads(line)["result"] for line in result.stdout.splitlines()]
    info = hello["serverInfo"]
    tools = {tool["name"] for tool in listing["tools"]}
    required = {"read_sheet", "read_ink", "propose_ink", "propose_edit", "reply_on_paper"}
    if info["name"] != "inkmosphere" or info["version"] != version or not required <= tools:
        raise ValueError("Unexpected MCP tools or version. Check the package.")


def plugin(folder):
    # Keep the exact managed module used by earlier desktop installations.
    return ("""// Managed by Inkmosphere. To remove, run the same launcher's unlink --project PATH.
import { homedir } from "node:os"
import { existsSync } from "node:fs"
import { join } from "node:path"
import { pathToFileURL } from "node:url"

export default {
  id: "inkmosphere",
  async setup(ctx) {
    const entry = join(homedir(), ".inkmosphere", "versions", %s, "opencode", "index.js")
    if (!existsSync(entry)) return
    const plugin = await import(pathToFileURL(entry).href)
    return plugin.default.setup(ctx)
  },
}
""" % json.dumps(folder.name)).encode()


def desktop(folder):
    binary = str(folder / "inkmosphere")
    if "=" in binary or not binary.isprintable():
        raise ValueError("The home path cannot be used in an applications menu entry.")
    # The desktop entry reader unescapes strings before parsing quoted Exec arguments.
    quoted = "".join(("\\" if c in '"$`\\' else "") + c for c in binary)
    quoted = quoted.replace("\\", "\\\\").replace("%", "%%")
    icon = str(folder / "planet.svg").replace("\\", "\\\\")
    # GIO tests the first executable before expanding literal %% in the path.
    return (f'[Desktop Entry]\nType=Application\nName=Inkmosphere\nExec=/usr/bin/env -- "{quoted}"\n'
            f'Icon={icon}\nTerminal=false\nCategories=Graphics;2DGraphics;\n').encode()


def configured(data):
    try:
        config = json.loads(data)
    except ValueError:
        return b"inkmosphere" in data.lower()
    if any(name.lower() == "inkmosphere" for name in config.get("mcp", {})):
        return True
    for entry in config.get("plugins", []):
        ref = entry.get("package", "") if isinstance(entry, dict) else entry
        ref = unquote(ref).lower().replace("\\", "/").rstrip("/")
        base = ref.split("/")[-1]
        if "inkmosphere" in base or (base == "opencode" and "inkmosphere" in ref):
            return True
    return False


def project_link(project, home, unlink):
    root = project.resolve(strict=True)
    if not root.is_dir() or root in (home, root.parent):
        raise ValueError("Choose a project directory other than your home or filesystem root.")
    plugins = root / ".opencode/plugins"
    if not unlink:
        for directory in (root, root / ".opencode"):
            for name in ("opencode.json", "opencode.jsonc"):
                file = directory / name
                data = read(file)
                if data and configured(data):
                    raise ValueError(f"Check the existing Inkmosphere reference in {file} first.")
        for name in ("inkmosphere", "inkmosphere.ts"):
            if os.path.lexists(plugins / name):
                raise ValueError(f"Check the existing plugin at {plugins / name} first.")
    return plugins / "inkmosphere.js"


def earlier_install(folder, release):
    old = json.loads(ordinary(folder / "version.json").read_bytes())
    return (0 < old["build"] < release["build"] and old["version"] != release["version"]
            and folder.name == f'{old["version"]}-linux-amd64-{digest(folder / "inkmosphere")[:16]}')


def plan(path, render, destination, release, unlink=False):
    prior = read(path)
    desired = render(destination)
    if prior is not None and prior != desired:
        if unlink or not any(prior == render(folder) and earlier_install(folder, release)
                             for folder in destination.parent.glob("*-linux-amd64-*")):
            raise ValueError(f"Leaving {path} untouched. Check the existing file and original installation.")
    return path, prior, None if unlink else desired


def codex_plan(home, destination, release, unlink):
    import tomllib
    path = Path(os.getenv("CODEX_HOME") or home / ".codex") / "config.toml"
    if not path.is_absolute():
        raise ValueError("Use an absolute path for CODEX_HOME.")
    prior = read(path)
    config = prior or b""
    fields = ["DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME",
              "XDG_DATA_HOME", "PIPEWIRE_REMOTE", "PIPEWIRE_RUNTIME_DIR", "TMPDIR"]

    def block(folder):
        return (f'\n[mcp_servers.inkmosphere]\ncommand = {json.dumps(str(folder / "inkmosphere"), ensure_ascii=False)}\n'
                f'args = ["mcp", "--desktop"]\ntool_timeout_sec = 320\nenv_vars = {json.dumps(fields)}\n').encode()

    servers = tomllib.loads(config.decode()).get("mcp_servers", {})
    if "inkmosphere" in servers:
        for folder in [destination, *destination.parent.glob("*-linux-amd64-*")]:
            entry = block(folder)
            if config.count(entry) != 1 or servers["inkmosphere"] != tomllib.loads(
                    entry.decode())["mcp_servers"]["inkmosphere"]:
                continue
            if folder == destination or (not unlink and earlier_install(folder, release)):
                desired = config.replace(entry, b"" if unlink else block(destination))
                break
        else:
            raise ValueError(f"Leaving the existing Inkmosphere settings in {path} untouched.")
    elif unlink:
        return path, prior, prior
    else:
        desired = config + block(destination)
    tomllib.loads(desired.decode())
    return path, prior, desired


def publish(path, prior, desired):
    if prior == desired:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    # Move aside and recheck the exact file before publishing without replacement.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".inkmosphere-") as staging:
        if desired is not None:
            staging.write(desired)
            staging.flush()
        if prior is None:
            os.link(staging.name, path)
            return
        previous = Path(staging.name + ".previous")
        # Before moving a managed file, ensure this filesystem can publish or restore it.
        os.link(staging.name, previous)
        previous.unlink()
        path.rename(previous)
        try:
            if read(previous) != prior:
                raise ValueError(f"Changed during setup. Review {path}.")
            if desired is not None:
                os.link(staging.name, path)
        except (ValueError, OSError):
            try:
                os.link(previous, path, follow_symlinks=False)
            except OSError:
                raise ValueError(f"Changed during setup. Preserved the previous file at {previous}.")
            previous.unlink()
            raise
        previous.unlink()


def install(opts):
    if sys.version_info < (3, 11):
        raise ValueError("Install the packaged app with Python 3.11 or newer.")
    if not PINS or sys.platform != "linux" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise ValueError("Use install.py in the extracted Linux x64 package.")
    os.umask(0o077)
    if not Path.home().is_absolute():
        raise ValueError("Set HOME to an absolute path.")
    home = Path.home().resolve()
    data = Path(os.getenv("XDG_DATA_HOME", ""))
    data = data.resolve() if data.is_absolute() else home / ".local/share"
    if digest(ROOT / "version.json") != PINS["version.json"]:
        raise ValueError("Use the original version.json from the matching package.")
    release = json.loads((ROOT / "version.json").read_bytes())
    version = release["version"]
    destination = home / ".inkmosphere/versions" / f'{version}-linux-amd64-{PINS["inkmosphere"][:16]}'
    if destination.resolve() != destination:
        raise ValueError(f"Check the installation directory at {destination}.")

    def link_plan():
        path = project_link(opts.project, home, opts.unlink)
        return plan(path, plugin, destination, release, opts.unlink)

    link = link_plan() if opts.project else None
    codex = codex_plan(home, destination, release, opts.unlink) if opts.codex else None
    if opts.unlink:
        for entry in (link, codex):
            if entry:
                if not opts.dry_run:
                    publish(*entry)
                print("Would unlink" if opts.dry_run else "Unlinked", entry[0])
        return
    menu = plan(data / "applications/inkmosphere.desktop", desktop, destination, release)
    install_files(destination, opts.dry_run)
    if opts.dry_run:
        print("Would install", destination, "and add", menu[0])
        for entry in (link, codex):
            if entry:
                print("Would update" if entry[1] else "Would link", entry[0])
        return
    app = destination / "inkmosphere"
    check(app, version)
    if link and link_plan() != link:
        raise ValueError("Project changed during setup. Check the existing plugin and retry.")
    publish(*menu)
    for entry in (link, codex):
        if entry:
            publish(*entry)
    print(f"Verified Inkmosphere {version}, Gleam and local MCP tools at {app}")
    print("Open Inkmosphere from the applications menu. Shift+H shows the controls.")
    if link:
        print("Linked", link[0])
        print("Restart OpenCode in this project and use /paper in the chat you want.")
    if codex:
        print("Linked ChatGPT Desktop and Codex CLI using", codex[0])
        print("Restart the client and ask it to open an Inkmosphere paper.")
    else:
        print("To connect ChatGPT Desktop and Codex CLI, run")
        print(shlex.join([str(app), "install", "--codex"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="link only this existing OpenCode project")
    parser.add_argument("--codex", action="store_true", help="link ChatGPT Desktop and Codex CLI on this host")
    parser.add_argument("--unlink", action="store_true", help="remove only this installation's managed link")
    parser.add_argument("--dry-run", action="store_true", help="show the plan without writing")
    opts = parser.parse_args()
    if opts.unlink and not (opts.project or opts.codex):
        parser.error("Use --unlink with --project PATH or --codex")
    try:
        install(opts)
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
