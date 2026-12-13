"""Optional Linux check of the actual Codex MCP catalog, without a model turn."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


async def discover(proc):
    async def send(method, params, request_id=None):
        message = {"method": method, "params": params}
        if request_id is not None:
            message["id"] = request_id
        proc.stdin.write(json.dumps(message).encode() + b"\n")
        await proc.stdin.drain()
        if request_id is None:
            return
        while line := await proc.stdout.readline():
            response = json.loads(line)
            if "method" in response:
                if "id" in response:
                    raise RuntimeError("Unexpected server request during discovery")
                continue
            if response.get("id") != request_id:
                raise RuntimeError("Unexpected Codex response")
            if "error" in response:
                raise RuntimeError(f"{method} failed with code {response['error']['code']}")
            return response["result"]
        raise RuntimeError("Codex closed before discovery completed")

    await send("initialize", {"clientInfo": {"name": "inkmosphere_check", "version": "1.0"}}, 1)
    await send("initialized", {})
    result = await send("mcpServerStatus/list", {"serverName": "inkmosphere", "detail": "full"}, 2)
    server, = (item for item in result["data"] if item["name"] == "inkmosphere")
    return server


async def catalog(cli, launcher, root):
    # Use only disposable caller state. Never read credentials or configure the user's client.
    home, config = root / "home", root / "codex"
    home.mkdir(parents=True)
    config.mkdir()
    env = {"PATH": os.defpath, "HOME": str(home), "CODEX_HOME": str(config)}
    command = [
        cli, "-c", "mcp_servers.inkmosphere.command=" + json.dumps(str(launcher), ensure_ascii=False),
        "-c", 'mcp_servers.inkmosphere.args=["mcp"]',
    ]
    configured = subprocess.run(
        [*command, "mcp", "get", "inkmosphere", "--json"],
        cwd=root, env=env, capture_output=True, check=True, timeout=10,
    )
    entry = json.loads(configured.stdout)
    transport = entry["transport"]
    assert entry["enabled"] and transport["type"] == "stdio"
    assert transport["command"] == str(launcher) and transport["args"] == ["mcp"]
    proc = await asyncio.create_subprocess_exec(
        *command, "app-server", "--stdio", cwd=root, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        return await asyncio.wait_for(discover(proc), timeout=30)
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise


def verify(server):
    assert server["serverInfo"]["name"] == "inkmosphere"
    assert not server["resources"] and not server["resourceTemplates"]
    tools = server["tools"]
    assert set(tools) == {"read_sheet", "read_ink", "propose_edit", "propose_ink", "reply_on_paper"}
    string = {"type": "string"}
    positive = {"type": "integer", "minimum": 1}
    for name, tool in tools.items():
        schema = tool["inputSchema"]
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        fields = {"share_id": string}
        if name == "reply_on_paper":
            fields.update(read_id=string, revision=positive, text={"type":"string","minLength":1,"maxLength":240})
        if name == "propose_ink":
            pair = {"type":"array","minItems":2,"maxItems":2,"items":{"type":"integer","minimum":0}}
            fields.update(read_id=string, revision=positive,
                          points={"type":"array","minItems":2,"maxItems":512,"items":pair})
        if name == "propose_edit":
            action = schema["properties"]["action"]
            assert action["type"] == "string" and set(action["enum"]) == {
                "animate_arrow_right", "animate_left_to_right", "unclear", "unsupported",
            }
            fields.update(read_id=string, revision=positive, stroke_id=positive, action=action)
        assert set(schema["required"]) == set(fields)
        if name == "propose_ink":
            fields["arrow"] = {"type": "boolean"}
        assert schema["properties"] == fields


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("launcher", type=Path)
    args = parser.parse_args()
    cli = shutil.which("codex")
    if not __debug__ or not cli:
        parser.error("Use Python with assertions and a Codex CLI on PATH")
    launcher = args.launcher.resolve(strict=True)
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        parser.error("Pass the executable from the extracted Linux package")
    with tempfile.TemporaryDirectory(prefix="paper-catalog-") as tmp:
        root = Path(tmp)
        missing = await catalog(cli, root / "missing launcher", root / "control")
        assert not missing["tools"], "Codex falsely reported tools for a missing executable"
        print("PASS missing launcher parsed as stdio but offered no tools")
        verify(await catalog(cli, launcher, root / "package"))
        print("PASS Codex discovered read_sheet, read_ink, propose_ink, propose_edit and reply_on_paper with exact input fields")
        print("PASS no Keep, arbitrary action, browsable resource or resource template")
        print("Catalog only. No thread, model turn or drawing was used.")


if __name__ == "__main__":
    asyncio.run(main())
