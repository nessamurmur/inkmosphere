import unittest

from worker import JobAPI, Retryable

SECOND = 1_000_000_000


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.api = JobAPI(lambda: self.now)
        self.api.submit("first", "a")

    def transient(self, payload):
        raise Retryable(payload)

    def test_three_retries_after_first_attempt_with_exact_boundary(self):
        calls = []

        def attempt(payload):
            calls.append((self.now, payload))
            raise Retryable()

        for n in range(4):
            job = self.api.dispatch_one(attempt)
            self.assertEqual(job.attempts, n + 1)
            self.now += 2 * SECOND - 1
            self.assertIsNone(self.api.dispatch_one(attempt))
            self.now += 1
        self.assertEqual(self.api.get("first").status, "failed")
        self.assertIsNone(self.api.dispatch_one(attempt))
        self.assertEqual(calls, [(n * 2 * SECOND, "a") for n in range(4)])

    def test_delay_begins_when_an_attempt_finishes(self):
        def slow(payload):
            self.now += 10 * SECOND
            raise Retryable()

        self.api.dispatch_one(slow)
        self.assertEqual(self.api.next_delay_ns(), 2 * SECOND)
        self.assertIsNone(self.api.dispatch_one(str.upper))

    def test_per_job_wait_never_rounds_down_or_changes_the_queue(self):
        self.api.submit("second", "b")
        first = self.api.dispatch_one(self.transient)
        self.assertEqual(self.api.wait_seconds("second"), 0)
        self.api.dispatch_one(str.upper)
        self.assertIsNone(self.api.wait_seconds("second"))
        for now, expected in [(0, 2), (SECOND-1, 2), (SECOND, 1), (2*SECOND-1, 1),
                              (2*SECOND, 0), (10**20, 0)]:
            self.now = now
            self.assertEqual(self.api.wait_seconds("first"), expected)
            self.assertEqual(self.api.get("first"), first)
        with self.assertRaises(KeyError):
            self.api.wait_seconds("missing")
        self.assertEqual(self.api.dispatch_one(str.upper).result, "A")
        self.assertIsNone(self.api.wait_seconds("first"))

    def test_other_work_runs_while_retry_waits(self):
        self.api.submit("second", "b")
        self.api.dispatch_one(self.transient)
        self.assertEqual(self.api.next_delay_ns(), 0)
        self.assertEqual(self.api.dispatch_one(str.upper).result, "B")
        self.now += 4 * SECOND
        self.assertEqual(self.api.dispatch_one(str.upper).result, "A")
        self.assertIsNone(self.api.next_delay_ns())

    def test_last_attempt_can_succeed_without_repeating(self):
        for _ in range(3):
            self.api.dispatch_one(self.transient)
            self.now += 2 * SECOND
        done = self.api.dispatch_one(str.upper)
        self.assertEqual((done.status, done.attempts, done.result), ("done", 4, "A"))
        self.assertEqual(self.api.submit("first", "a"), done)
        self.assertIsNone(self.api.dispatch_one(self.transient))

    def test_invalid_duplicate_cannot_overwrite_queued_or_terminal_work(self):
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.api.submit("first", "wrong")
            self.assertEqual(self.api.get("first").payload, "a")
            self.api.dispatch_one(str.upper)
        with self.assertRaises(ValueError):
            self.api.submit("", "x")

    def test_nonretryable_exceptions_are_visible_and_terminal(self):
        with self.assertRaises(ValueError):
            self.api.dispatch_one(int)
        self.assertEqual(self.api.get("first").status, "failed")
        self.assertIsNone(self.api.dispatch_one(str.upper))

    def test_reentrant_dispatch_cannot_attempt_the_same_job_again(self):
        def nested(payload):
            with self.assertRaises(RuntimeError):
                self.api.dispatch_one(str.upper)
            return payload

        self.assertEqual(self.api.dispatch_one(nested).attempts, 1)
        self.assertIsNone(self.api.dispatch_one(str.upper))
