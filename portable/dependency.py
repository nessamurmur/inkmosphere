"""Use only pinned build inputs, whether downloaded or already cached."""
import hashlib
import urllib.request


def get(path, url, expected):
    cached = path.exists()
    if cached:
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=120) as src:
            data = src.read(50_000_001)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Dependency verification failed for " + path.name)
    if not cached:
        path.write_bytes(data)
    return path
