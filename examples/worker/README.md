# From a sketch to a running worker

Run these commands in this directory with Python 3.11 or 3.12.

```sh
python3 demo.py
python3 demo.py --real-time
python3 -m unittest -v
python3 check_model.py
```

The first command uses a virtual clock. The second takes about six seconds.
Both send two requests through a local API. The receipt finishes immediately
while the invoice succeeds on its fourth attempt.

For the generated traces and the solver, use an isolated environment with
the pinned packages. On Windows use the interpreter in `env\Scripts`.

```sh
python3 -m venv env
env/bin/python -m pip install -r requirements.txt
env/bin/python check_properties.py
env/bin/python prove.py
```

## Decisions from the paper

The diagram shows Client → API → Worker and a retry note. The dictated request
asks for the retry policy and tests. The existing project constraint is an
in-memory queue with no datastore. The implementation interprets three retries
as four total attempts, with a two-second minimum measured from the end of a
retryable failure. Ready work can pass a sleeping job. Success and permanent
failure are terminal. Duplicate IDs with identical payloads return the previous
state. Different payloads for an existing ID fail.

The follow-up spoken over the API → Worker region asks how long each job must
wait. `api.wait_seconds(key)` rounds the remaining delay up. Zero means eligible,
`None` means finished and an unknown key raises `KeyError`. An eligible job
may still wait for a busy worker. Reading the countdown never changes the job.

The client and worker in the example run in one process on one event loop.
Use an operation safe to retry. An operation can have side effects before it
reports a failure. The queue does not provide exactly-once external delivery.
Exiting loses the jobs, results and duplicate keys. Long-lived applications
would need a retention policy.

## What the checks establish

* Eight unit tests cover dispatch, retries, time, completion, duplicate IDs,
  countdowns and reentrancy. The API accepts a monotonic nanosecond clock.
* `retry_model.py` specifies the transition relation separately. `check_model.py`
  explores to a fixed point for two distinct keys, both orders of arrival,
  duplicate submissions and three outcomes with one-second ticks. It exercises
  the actual queue on every edge. The state abstraction uses the remaining
  duration, so advancing all absolute dates by the same amount gives the same
  abstract state. It covers 495 states and 2,970 edges.
* Hypothesis compares 500 traces over six keys and arbitrary time increments
  with the specification, plus 500 splits around the nanosecond boundary.
* Z3 checks initiation, preservation, terminal stability, timing, outcomes,
  bounds and a decreasing rank in a mathematical model for one submitted job
  with unbounded integer nanoseconds. Its two negative controls must produce
  counterexamples. Termination assumes advancing time, fair dispatch, a finite
  set of jobs and returning worker calls. An infinite idle loop makes no progress.
  The solver verifies the model. The tests connect the model to Python. No
  claim is made about concurrent processes, network delivery or the interpreter.
