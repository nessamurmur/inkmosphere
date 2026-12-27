import json
import zlib

HEADER = b"Digital Paper 1\t"


def encode(event):
    body = json.dumps(event, separators=(",", ":")).encode()
    return str(zlib.crc32(body)).encode()+b"\t"+body+b"\n"


def records(data, *, growing=False):
    if not data:
        return []
    assert data.startswith(HEADER), "unknown format"
    *rows, tail = data.removeprefix(HEADER).split(b"\n")
    assert growing or not tail, "unterminated record"
    events, ids = [], set()
    for row in rows:
        checksum, body = row.split(b"\t", 1)
        assert checksum == str(zlib.crc32(body)).encode(), "bad checksum"
        event = json.loads(body)
        assert event["base"] == len(events), "missing or repeated revision"
        assert 0 < len(event["id"].encode()) <= 64 and event["id"] not in ids, "bad id"
        ids.add(event["id"])
        events.append(event)
    return events


def refused(data, **options):
    try:
        records(data, **options)
    except AssertionError:
        return True
    return False


def damaged_files():
    def row(base, name):
        return encode({"id": name, "base": base, "change": {"kind": "undo_ink", "edit": 1}})

    first = b'4024104931\t{"id":"a","base":0,"change":{"kind":"undo_ink","edit":1}}\n'
    good = b"Digital Paper 1\t" + first + row(1, "b")
    assert row(0, "a") == first and records(b"") == records(HEADER) == []
    assert [event["id"] for event in records(good)] == ["a", "b"]
    assert len(records(HEADER+row(0, "é"*32))) == 1
    torn = good[:-9]
    assert refused(torn) and records(torn, growing=True) == records(HEADER+first)
    for name, data in {
        "no header": first,
        "another version": good.replace(b"Paper 1", b"Paper 2"),
        "a changed record": good.replace(b'"edit":1', b'"edit":2', 1),
        "a padded checksum": HEADER+b"0"+first,
        "a missing revision": HEADER+first+row(2, "b"),
        "a duplicate id": HEADER+first+row(1, "a"),
        "an empty id": HEADER+row(0, ""),
        "a 65-byte id": HEADER+row(0, "a"*65),
    }.items():
        assert refused(data) and refused(data, growing=True), "accepted " + name
    print("PASS a torn tail is accepted only while a paper is open. Other damage is always refused")


if __name__ == "__main__":
    damaged_files()
