"""Check every reachable two-job state against actual JobAPI calls."""
from collections import deque
from copy import deepcopy
from dataclasses import dataclass

from retry_model import State, invariant, transition
from worker import JobAPI, Retryable

SECOND = 1_000_000_000
ACTIONS = (("submit", "a"), ("submit", "b"), ("tick", SECOND),
           ("return", 0), ("retryable", 0), ("fatal", 0))


@dataclass
class Clock:
    value: int = 0

    def __call__(self):
        return self.value


def initial():
    clock = Clock()
    return (), JobAPI(clock), clock


def step(system, command):
    states, api, clock = system
    action, arg = command
    expected, dispatch = transition(states, action, arg, second=SECOND)
    invariant(expected, SECOND)
    calls = []

    def work(name):
        calls.append(name)
        if action == "retryable":
            raise Retryable()
        if action == "fatal":
            raise ArithmeticError()
        return name.upper()

    if action == "tick":
        clock.value += arg
    elif action == "submit":
        api.submit(arg, arg)
    else:
        try:
            job = api.dispatch_one(work)
        except ArithmeticError:
            assert action == "fatal" and dispatch is not None
        else:
            assert (job.key if job else None) == dispatch
    assert calls == ([] if dispatch is None else [dispatch])
    for state in expected:
        job = api.get(state.name)
        assert job.payload == job.key
        observed = State(job.key, job.attempts, max(0, job.ready_at - clock()), job.status)
        assert observed == state, (observed, state)
        assert job.result == (job.key.upper() if job.status == "done" else None)
        wait = (2 if state.wait > SECOND else int(state.wait > 0))
        assert api.wait_seconds(job.key) == (wait if state.status == "queued" else None)
    due = [s.wait for s in expected if s.status == "queued"]
    assert api.next_delay_ns() == min(due, default=None)
    return expected, api, clock


def rank(states):
    return sum((4 - s.tries) * 3 + s.wait // SECOND for s in states if s.status == "queued")


def check():
    if not __debug__:
        raise RuntimeError("Run without -O so checks execute")
    pending = deque([(initial(), [])])
    seen = {()}
    edges = 0
    while pending:
        before, trace = pending.popleft()
        for command in ACTIONS:
            try:
                after = step(deepcopy(before), command)
                if command[0] != "submit" and before[0] != after[0]:
                    assert rank(after[0]) < rank(before[0])
            except AssertionError as exc:
                raise AssertionError(f"Shortest failing trace {trace + [command]}") from exc
            edges += 1
            if after[0] not in seen:
                seen.add(after[0])
                pending.append((after, trace + [command]))
    print(f"PASS {len(seen)} reachable states and {edges} transitions at fixed point")
    print("Two IDs, any order, one-second ticks, success, transient and permanent errors")


if __name__ == "__main__":
    check()
