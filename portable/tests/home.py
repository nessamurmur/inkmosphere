from contextlib import contextmanager
import errno
from pathlib import Path
import shutil
import tempfile
import time


@contextmanager
def private_home():
    name = tempfile.mkdtemp(prefix="paper-")
    try:
        yield name
    finally:
        deadline = time.monotonic() + 3
        while Path(name).exists():
            try:
                shutil.rmtree(name)
            except OSError as exc:
                browser_still_writing = exc.errno in (errno.ENOENT, errno.ENOTEMPTY)
                if not browser_still_writing or time.monotonic() >= deadline:
                    raise
                time.sleep(.05)
