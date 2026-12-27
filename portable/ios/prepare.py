import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from dependency import check_esbuild

assets = here.parent / "host/assets"
site = here / "generated"
site.mkdir(exist_ok=True)
check_esbuild()
resources = dict(
    wasm=base64.b64encode((assets/"paper.wasm").read_bytes()).decode(),
    example=json.loads((assets/"sample.json").read_bytes()),
)
script = subprocess.check_output([
    "esbuild", "paper.js", "--bundle", "--format=iife", "--target=safari17",
    "--platform=browser", "--legal-comments=inline",
], cwd=here.parent / "web")
(site/"main.js").write_bytes(b"window.inkResources=" +
    json.dumps(resources, separators=(",", ":")).encode() + b";\n" + script)
shutil.copyfile(here.parent / "web/paper.css", site/"paper.css")
(site/"index.html").write_text("""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; script-src 'self' 'wasm-unsafe-eval'; base-uri 'none'; form-action 'none'">
<title>Inkmosphere</title>
<link rel="stylesheet" href="paper.css">
<script defer src="main.js"></script>
</head>
<body>
<canvas aria-label="Inkmosphere drawing paper"></canvas>
<aside id="paper-status" role="status">Opening the paper… If this message stays, check for system updates and try again.</aside>
</body>
</html>
""")
