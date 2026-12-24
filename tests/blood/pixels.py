"""Compare decoded ink coverage. Opaque white background contributes no score."""

import base64
from io import BytesIO
import json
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
    samples = []
    restored = 0
    for i, row in enumerate(sys.stdin):
        operation, reference, candidate = json.loads(row)
        if operation == "lost-horizontal":
            a, b = load_image(reference), load_image(candidate)
            assert a.size == b.size == (1600, 1) and mass(a) == 0
            assert b.getchannel("R").crop((1, 0, 1599, 1)).getextrema()[0] > 64
            restored += 1
            continue
        samples.append((compare(reference, candidate), i, operation))
    assert len(samples) == 732 and restored == 3
    curves = [s for s, _, op in samples if op.startswith("wave.")]
    original = [s for s, _, op in samples if not op.startswith("wave.")]
    assert len(curves) == 150
    print(f"{len(curves)} sampled curves, {sum(curves)/len(curves):.4%} mean, "
          f"{min(curves):.4%} minimum")
    mean = sum(score for score, *_ in samples) / len(samples)
    worst, index, op = min(samples)
    print(f"{len(samples)} PNG pairs, color-weighted overlap {mean:.4%} mean, "
          f"{worst:.4%} minimum at {op} #{index}")
    print(f"{restored} formerly blank exports contain a continuous line")
    assert mean >= 0.995 and worst >= 0.98
    assert sum(original)/len(original) >= 0.995 and sum(curves)/len(curves) >= 0.995
