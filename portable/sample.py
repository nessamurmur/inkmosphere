"""Convert the shared drawing fixture to the editable paper's stroke events."""
from pathlib import Path


def example_events():
    paths = []
    workflow = Path(__file__).resolve().parents[1] / "examples/workflow.txt"
    for line in workflow.read_text(encoding="utf-8").splitlines():
        c = list(map(int, line.split()))
        paths.append(list(zip(c[::2], c[1::2], strict=True)))

    # Trace both wings without lifting the pen, starting with the last connector.
    for index in (28, 18, 9):
        paths[index][-1] = paths[index + 1][1]
        paths[index] += paths.pop(index + 1)
    return [
        dict(id=f"sample-{i + 1}", base=i, change=dict(kind="draw", points=p))
        for i, p in enumerate(paths)
    ]
