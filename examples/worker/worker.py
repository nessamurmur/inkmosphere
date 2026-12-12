"""A small, single-owner in-memory Client → API → Worker example."""
from dataclasses import dataclass, replace
from time import monotonic_ns
from typing import Callable, Literal

RETRIES = 3
DELAY_NS = 2_000_000_000


class Retryable(Exception):
    """The operation can safely be tried again."""


@dataclass(frozen=True)
class Job:
    key: str
    payload: str
    attempts: int = 0
    ready_at: int = 0
    status: Literal["queued", "done", "failed"] = "queued"
    result: str | None = None


class JobAPI:
    """Run on one event loop. Keys stay reserved for the life of this instance."""

    def __init__(self, clock: Callable[[], int] = monotonic_ns):
        self._now = clock
        self._jobs: dict[str, Job] = {}
        self._dispatching = False

    def submit(self, key: str, payload: str) -> Job:
        if not key or not isinstance(key, str) or not isinstance(payload, str):
            raise ValueError("Supply a nonempty job ID and a text payload")
        if key in self._jobs:
            job = self.get(key)
            if job.payload != payload:
                raise ValueError("That job ID already names different work")
        else:
            job = self._jobs[key] = Job(key, payload, ready_at=self._now())
        return job

    def get(self, key: str) -> Job:
        return self._jobs[key]

    def wait_seconds(self, key: str) -> int | None:
        """Seconds until eligible, rounded up. Finished jobs have no next attempt."""
        job = self.get(key)
        if job.status != "queued":
            return None
        remaining = max(0, job.ready_at - self._now())
        return (remaining + 999_999_999) // 1_000_000_000

    def next_delay_ns(self) -> int | None:
        """How long the caller may wait, or None when there is no pending work."""
        due = min((j.ready_at for j in self._jobs.values() if j.status == "queued"), default=None)
        return None if due is None else max(0, due - self._now())

    def dispatch_one(self, worker: Callable[[str], str]) -> Job | None:
        """Handle the oldest eligible request. Sleeping jobs do not block later jobs."""
        if self._dispatching:
            raise RuntimeError("Already running a job")
        now = self._now()
        for job in self._jobs.values():
            if job.status == "queued" and job.ready_at <= now:
                break
        else:
            return None

        self._dispatching = True
        tried = replace(job, attempts=job.attempts + 1, ready_at=0)
        try:
            result = worker(job.payload)
        except Retryable:
            if tried.attempts <= RETRIES:
                updated = replace(tried, ready_at=self._now() + DELAY_NS)
            else:
                updated = replace(tried, status="failed")
        except BaseException:
            self._jobs[job.key] = replace(tried, status="failed")
            raise
        else:
            updated = replace(tried, status="done", result=result)
        finally:
            self._dispatching = False
        self._jobs[job.key] = updated
        return updated
