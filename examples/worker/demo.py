"""Use --real-time to wait for the same deadlines on the system clock."""
import argparse
import time

from worker import JobAPI, Retryable


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-time", action="store_true")
    args = parser.parse_args()
    elapsed = 0
    clock = time.monotonic_ns if args.real_time else lambda: elapsed
    start = clock()
    api = JobAPI(clock)
    api.submit("request-1", "invoice")
    api.submit("request-2", "receipt")

    def process(payload):
        if payload == "invoice" and api.get("request-1").attempts < 3:
            raise Retryable("Temporarily unavailable")
        return payload.upper()

    while (delay := api.next_delay_ns()) is not None:
        if args.real_time:
            time.sleep(delay / 1e9)
        else:
            elapsed += delay
        job = api.dispatch_one(process)
        seconds = (clock() - start) / 1e9
        delay = api.wait_seconds(job.key)
        detail = f"wait {delay}s" if delay is not None else job.result
        print(f"{seconds:5.2f}s  {job.key}  attempt {job.attempts}  {job.status:6}  {detail}")

    assert api.get("request-1").result == "INVOICE"
    assert api.get("request-2").result == "RECEIPT"


if __name__ == "__main__":
    main()
