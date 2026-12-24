"""Compare decoded ink coverage. Opaque white background contributes no score."""

import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageOps


def load_image(encoded):
    image = Image.open(BytesIO(base64.b64decode(encoded, validate=True)))
    assert image.format == "PNG"
    assert image.convert("RGBA").getchannel("A").getextrema() == (255, 255)
    return ImageOps.invert(image.convert("RGB"))


def mass(image):
    return sum((i % 256) * n for i, n in enumerate(image.histogram()))


def compare(ref, new):
    a, b = load_image(ref), load_image(new)
    assert a.size == b.size, (a.size, b.size)
    assert max(b.size) <= 1601
    union = mass(ImageChops.lighter(a, b))
    assert union, "blank reference and candidate"
    return mass(ImageChops.darker(a, b)) / union


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Keep the minimum-scoring pairs for the offline comparison")
    args = parser.parse_args()
    samples = []
    examples = {}
    restored = 0
    for i, row in enumerate(sys.stdin):
        operation, reference, candidate = json.loads(row)
        if operation in ("lost-horizontal", "lost-vertical"):
            a, b = load_image(reference), load_image(candidate)
            if operation == "lost-vertical":
                a, b = (im.transpose(Image.Transpose.TRANSPOSE) for im in (a, b))
            assert a.size == b.size == (1600, 1) and mass(a) == 0
            assert b.getchannel("R").crop((1, 0, 1599, 1)).getextrema()[0] > 64
            restored += 1
            examples.setdefault("restored", dict(index=i, images=[reference, candidate]))
            continue
        score = compare(reference, candidate)
        samples.append((score, i, operation))
        group = "curves" if operation.startswith("wave.") else "original"
        if group not in examples or score < examples[group]["score"]:
            examples[group] = dict(index=i, operation=operation, score=score, images=[reference, candidate])
    assert len(samples) == 2517 and restored == 18
    curves = [s for s, _, op in samples if op.startswith("wave.")]
    original = [s for s, _, op in samples if not op.startswith("wave.")]
    assert len(original) == 582 and len(curves) == 1935
    # Extra successes cannot hide a regression in the original seed or
    # the earlier static cases. Check every generated group separately.
    groups = {}
    for score, _, operation in samples:
        if operation.startswith("wave."):
            groups.setdefault(operation.split(".")[1], []).append(score)
    assert len(groups) == 13 and len(groups["21038"]) == 150
    assert all(len(group) >= 148 and sum(group)/len(group) >= 0.995 for group in groups.values())
    print(f"{len(curves)} sampled curves, {sum(curves)/len(curves):.4%} mean, "
          f"{min(curves):.4%} minimum")
    mean = sum(score for score, *_ in samples) / len(samples)
    worst, index, op = min(samples)
    print(f"{len(samples)} PNG pairs, color-weighted overlap {mean:.4%} mean, "
          f"{worst:.4%} minimum at {op} #{index}")
    print(f"{restored} formerly blank exports contain a continuous line")
    assert mean >= 0.995 and worst >= 0.98
    assert sum(original)/len(original) >= 0.995 and sum(curves)/len(curves) >= 0.995
    if args.report:
        args.report.write_text(json.dumps(dict(count=len(samples), mean=mean, worst=worst,
                                               restored=restored, examples=examples)))
