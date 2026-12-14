"""Install the packaged Rust and Gleam app for the current Linux user."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import platform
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
    try:
        size = path.stat().st_size
    except FileNotFoundError:
        return None
    if size > 2 << 20:
        raise ValueError(f"Review the existing file at {path}.")
    return ordinary(path).read_bytes()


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


def check_tools(app, version, desktop):
    commands = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                    "clientInfo": {"name": "inkmosphere-setup", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
    ]
    wire = "".join(json.dumps(dict(cmd, jsonrpc="2.0")) + "\n" for cmd in commands)
    command = [app, "mcp", "--desktop"] if desktop else [app, "mcp"]
    result = subprocess.run(command, check=True, timeout=10, text=True, input=wire, stdout=subprocess.PIPE)
    hello, listing = [json.loads(line)["result"] for line in result.stdout.splitlines()]
    info = hello["serverInfo"]
    tools = {tool["name"] for tool in listing["tools"]}
    required = {"read_sheet", "read_ink", "propose_ink", "propose_edit", "reply_on_paper"}
    if desktop:
        required.add("open_paper")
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


def managed(path, prior, render, destination, release, unlink):
    desired = render(destination)
    if prior is not None and prior != desired:
        if unlink or not any(prior == render(folder) and earlier_install(folder, release)
                             for folder in destination.parent.glob("*-linux-amd64-*")):
            raise ValueError(f"Leaving {path} untouched. Check the existing file and original installation.")
    return None if unlink else desired


def plan(path, render, destination, release, unlink=False):
    prior = read(path)
    return path, prior, managed(path, prior, render, destination, release, unlink)


def codex_plan(path, destination, release, unlink):
    import tomllib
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


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Review duplicate keys in the Claude settings before installing.")
    return obj


def claude_plan(path, destination, release, unlink, *, code):
    prior = read(path)
    config = json.loads(prior, object_pairs_hook=unique_keys) if prior is not None else {}
    if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
        raise ValueError(f"Check the Claude MCP settings in {path}.")
    servers = config.setdefault("mcpServers", {})
    if "inkmosphere" in servers and not isinstance(servers["inkmosphere"], dict):
        raise ValueError(f"Leaving the existing Inkmosphere settings in {path} untouched.")

    def server(folder):
        entry = {"command": str(folder / "inkmosphere"), "args": ["mcp", "--desktop"]}
        if code:
            entry.update(type="stdio", env={})
        return entry

    current = servers.get("inkmosphere")
    desired = managed(path, current, server, destination, release, unlink)
    if current == desired:
        return path, prior, prior
    if unlink:
        del servers["inkmosphere"]
    else:
        servers["inkmosphere"] = desired
    return path, prior, (json.dumps(config, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def skill_plan(base, name, destination, release, unlink):
    source = read(ROOT / name)
    if not source or hashlib.sha256(source).hexdigest() != PINS[name]:
        raise ValueError(f"Use the original {name} from the matching package.")

    def contents(folder):
        return source if folder == destination else read(folder / name)

    return plan(base / "skills" / name, contents, destination, release, unlink)


def config_home(variable, fallback):
    path = Path(os.getenv(variable) or fallback)
    if not path.is_absolute():
        raise ValueError(f"Use an absolute path for {variable}.")
    return path


def client_plans(opts, home, destination, release):
    changes = []
    args = destination, release, opts.unlink
    if opts.project:
        changes.append(plan(project_link(opts.project, home, opts.unlink), plugin, *args))
    if opts.codex:
        root = config_home("CODEX_HOME", home / ".codex")
        other = home / ".agents/skills/paper/SKILL.md"
        if not opts.unlink and other.exists() and other.resolve() != root / "skills/paper/SKILL.md":
            raise ValueError(f"Check the existing paper skill at {other} first.")
        changes.append(codex_plan(root / "config.toml", *args))
        changes.append(skill_plan(root, "paper/SKILL.md", *args))
        changes.append(skill_plan(root, "paper/agents/openai.yaml", *args))
    if opts.claude_code:
        root = config_home("CLAUDE_CONFIG_DIR", home / ".claude")
        command = root / "commands/paper.md"
        if not opts.unlink and command.exists():
            raise ValueError(f"Check the existing command at {command} first.")
        config = root if os.getenv("CLAUDE_CONFIG_DIR") else home
        changes.append(claude_plan(config / ".claude.json", *args, code=True))
        changes.append(skill_plan(root, "paper/SKILL.md", *args))
    if opts.claude_desktop:
        root = config_home("XDG_CONFIG_HOME", home / ".config")
        changes.append(claude_plan(root / "Claude/claude_desktop_config.json", *args, code=False))
    if len({path for path, _, _ in changes}) != len(changes):
        raise ValueError("Choose separate settings directories for Codex and Claude Code.")
    return changes


def publish(path, prior, desired):
    if prior == desired:
        return
    if read(path) != prior:
        raise ValueError(f"Changed during setup. Review {path}.")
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

    changes = client_plans(opts, home, destination, release)
    app = destination / "inkmosphere"
    linked = opts.codex or opts.claude_code or opts.claude_desktop
    if not opts.unlink:
        menu = plan(data / "applications/inkmosphere.desktop", desktop, destination, release)
        install_files(destination, opts.dry_run)
    if opts.dry_run:
        if not opts.unlink:
            print("Would install", destination, "and add", menu[0])
        for path, prior, desired in changes:
            if prior != desired:
                print("Would unlink" if opts.unlink else "Would update", path)
        return
    if not opts.unlink:
        if subprocess.check_output([app, "--version"], text=True, timeout=10).strip() != f"Inkmosphere {version}":
            raise ValueError("Installed executable has an unexpected version.")
        subprocess.run([app, "--check"], check=True, timeout=15)
        if opts.project or not linked:
            check_tools(app, version, desktop=False)
        if linked:
            check_tools(app, version, desktop=True)
        if changes != client_plans(opts, home, destination, release):
            raise ValueError("Client settings changed during setup. Review them and retry.")
        changes.insert(0, menu)
    with ExitStack() as rollback:
        for path, prior, desired in changes:
            publish(path, prior, desired)
            rollback.callback(publish, path, desired, prior)
        rollback.pop_all()
    if opts.unlink:
        for path, prior, desired in changes:
            if prior != desired:
                print("Unlinked", path)
        return
    print(f"Verified Inkmosphere {version}, Gleam and local MCP tools at {app}")
    print("Open Inkmosphere from the applications menu. Shift+H shows the controls.")
    if opts.project:
        print(f"Restart OpenCode in {opts.project.resolve()} and enter /paper in your chat.")
    if linked:
        print("Verified the open_paper tool. Restart the linked client.")
    if opts.codex:
        print("In ChatGPT Desktop, select @paper in a local Codex workspace. In Codex CLI, enter $paper.")
    if opts.claude_code:
        print("In Claude Code, enter /paper.")
    if opts.claude_desktop:
        print('In Claude Desktop, ask “Open an Inkmosphere paper.”')
        print("To add the optional skill, upload paper.zip from the package under Customize > Skills.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="link only this existing OpenCode project")
    parser.add_argument("--codex", action="store_true", help="link ChatGPT Desktop and Codex CLI with the paper skill")
    parser.add_argument("--claude-code", action="store_true", help="link Claude Code with the /paper skill")
    parser.add_argument("--claude-desktop", action="store_true", help="link Claude Desktop with the open_paper tool")
    parser.add_argument("--unlink", action="store_true", help="remove only this installation's managed link")
    parser.add_argument("--dry-run", action="store_true", help="show the plan without writing")
    opts = parser.parse_args()
    if opts.unlink and not (opts.project or opts.codex or opts.claude_code or opts.claude_desktop):
        parser.error("Use --unlink with --project PATH, --codex, --claude-code or --claude-desktop")
    try:
        install(opts)
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
