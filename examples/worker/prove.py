"""Inductive obligations over one submitted job, with integer nanosecond time."""
from z3 import And, If, Implies, Ints, Not, Or, Solver, sat, unsat

from worker import RETRIES, DELAY_NS

QUEUED, DONE, FAILED = 0, 1, 2
TICK, SUCCEED, TRANSIENT, FATAL = range(4)
TWO_SECONDS = 2_000_000_000
n, remaining, phase, action, delta = Ints("attempts remaining phase action elapsed")


def valid(count, delay, status):
    return Or(
        And(status == QUEUED, count >= 0, count <= 3, delay >= 0,
            delay <= TWO_SECONDS, Implies(count == 0, delay == 0)),
        And(Or(status == DONE, status == FAILED), count >= 1, count <= 4, delay == 0),
    )


def rank(count, delay, status):
    return If(status == QUEUED, (4 - count) * (TWO_SECONDS + 1) + delay, 0)


def check(retries, timeout, *, negative_control=False):
    take = And(phase == QUEUED, remaining == 0, action != TICK)
    reschedule = And(take, action == TRANSIENT, n + 1 <= retries)
    count = If(take, n + 1, n)
    status = If(take, If(action == SUCCEED, DONE, If(reschedule, QUEUED, FAILED)), phase)
    countdown = If(action == TICK, If(remaining > delta, remaining - delta, 0),
                   If(reschedule, timeout, remaining))
    same = And(count == n, status == phase, countdown == remaining)
    legal = And(valid(n, remaining, phase), delta >= 0, action >= TICK, action <= FATAL)
    second = 1_000_000_000
    shown = (remaining + second - 1) / second  # Z3 integer division
    obligations = {
        "initial state": valid(0, 0, QUEUED),
        "inductive bound": valid(count, countdown, status),
        "absorbing terminals": Implies(phase != QUEUED, same),
        "no early retry": Implies(And(remaining > 0, action != TICK), same),
        "countdown is the least whole second that covers the wait":
            Implies(phase == QUEUED, And((shown-1)*second < remaining, remaining <= shown*second)),
        "success stops": Implies(And(take, action == SUCCEED), status == DONE),
        "permanent error stops": Implies(And(take, action == FATAL), status == FAILED),
        "two seconds after failures 1 to 3":
            Implies(And(take, action == TRANSIENT, n < 3),
                    And(status == QUEUED, countdown == TWO_SECONDS)),
        "fourth failure stops": Implies(And(take, action == TRANSIENT, n == 3), status == FAILED),
        "strict descent on progress":
            Implies(Not(same), rank(count, countdown, status) < rank(n, remaining, phase)),
    }
    violations = []
    for name, claim in obligations.items():
        solver = Solver()
        if name != "initial state":
            solver.add(legal)
        solver.add(Not(claim))
        answer = solver.check()
        if answer == sat:
            violations.append((name, solver.model()))
        elif answer != unsat:
            raise RuntimeError(f"Unresolved obligation {name}")
    if negative_control:
        if not violations:
            raise AssertionError("An incorrect policy passed")
        print(f"Expected counterexample for retries={retries}, delay={timeout} ns",
              *violations[0])
    elif violations:
        raise AssertionError(violations)
    else:
        print(f"PASS Z3 refuted the negation of all {len(obligations)} obligations")


if __name__ == "__main__":
    check(RETRIES, DELAY_NS)
    check(4, TWO_SECONDS, negative_control=True)
    check(3, TWO_SECONDS - 1, negative_control=True)
