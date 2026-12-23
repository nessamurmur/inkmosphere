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
    for i, row in enumerate(sys.stdin):
        operation, reference, candidate = json.loads(row)
        samples.append((compare(reference, candidate), i, operation))
    assert len(samples) >= 400
    mean = sum(score for score, *_ in samples) / len(samples)
    worst, index, op = min(samples)
    print(f"{len(samples)} PNG pairs, color-weighted overlap {mean:.4%} mean, "
          f"{worst:.4%} minimum at {op} #{index}")
    assert mean >= 0.99 and worst >= 0.93
