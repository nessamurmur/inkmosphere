"""Run each generated trace against the example worker and its retry model."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples/worker"))
from check_model import initial, step

if not __debug__:
    raise RuntimeError("The worker model needs Python assertions")

for line in sys.stdin:
    commands, = json.loads(line)
    system = initial()
    for command in commands:
        system = step(system, command)
    print(json.dumps([item.status for item in system[0]]), flush=True)
