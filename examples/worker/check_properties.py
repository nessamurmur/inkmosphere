"""Random traces with variable time steps around the two-second boundary."""
from hypothesis import given, settings, strategies as st

from check_model import SECOND, initial, step

keys = st.sampled_from(list("abcdef"))
nanos = st.one_of(
    st.sampled_from([0, 1, SECOND-1, SECOND, SECOND+1, 2*SECOND-1, 2*SECOND, 2*SECOND+1]),
    st.integers(0, 10**21),
)
changes = st.one_of(
    st.tuples(st.just("submit"), keys),
    st.tuples(st.just("tick"), nanos),
    st.sampled_from([("retryable", 0), ("fatal", 0), ("return", 0)]),
)


@settings(max_examples=500, deadline=None, derandomize=True)
@given(st.lists(changes, min_size=1, max_size=100))
def traces(actions):
    system = initial()
    for command in actions:
        system = step(system, command)


@settings(max_examples=500, deadline=None, derandomize=True)
@given(st.integers(0, 2*SECOND-1), st.integers(0, 10**21))
def boundary(prefix, overshoot):
    system = initial()
    for command in [("submit", "a"), ("retryable", 0),
                    ("tick", prefix), ("return", 0),
                    ("tick", 2*SECOND-prefix+overshoot), ("return", 0)]:
        system = step(system, command)
    assert system[1].get("a").attempts == 2


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O so checks execute")
    traces()
    boundary()
    print("PASS Hypothesis, 500 variable-time traces plus 500 deadline splits")
