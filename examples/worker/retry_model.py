"""Executable specification, written independently from the queue.

A missing entry is a job that has never been submitted. A queued entry
has an integer countdown. An attempt is atomic. Time passes only by tick.
The model has no file system, clock, network or dependency on the program.
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class State:
    name: str
    tries: int = 0
    wait: int = 0
    status: str = "queued"


# Ordered by first submission. A duplicate request does not add a new job.
def transition(states, action, elapsed=0, *, second=1):
    if action == "submit":
        if any(s.name == elapsed for s in states):
            return states, None
        return states + (State(elapsed),), None
    if action == "tick":
        assert elapsed >= 0
        return tuple(replace(s, wait=max(0, s.wait - elapsed)) for s in states), None
    assert action in ("return", "retryable", "fatal")
    for i, old in enumerate(states):
        if old.status != "queued" or old.wait:
            continue
        n = old.tries + 1
        if action == "return":
            new = State(old.name, n, 0, "done")
        elif action == "retryable" and n < 4:
            new = State(old.name, n, 2 * second)
        else:
            new = State(old.name, n, 0, "failed")
        return states[:i] + (new,) + states[i+1:], old.name
    return states, None


def invariant(states, second=1):
    assert len(set(s.name for s in states)) == len(states)
    for s in states:
        if s.status == "queued":
            assert 0 <= s.tries <= 3 and 0 <= s.wait <= 2 * second
            assert s.tries or s.wait == 0
        else:
            assert s.status in ("done", "failed")
            assert 1 <= s.tries <= 4 and s.wait == 0
