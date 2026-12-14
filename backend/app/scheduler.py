"""Run the persistent test-email queue for one workspace."""

import argparse
import logging
import signal
from datetime import datetime
from threading import Event
from uuid import UUID

from . import followups
from .config import settings

log = logging.getLogger(__name__)


def serve(business_uuid: UUID, stop: Event):
    """Poll immediately on startup. Supabase owns the queue and all job state."""
    if not isinstance(business_uuid, UUID):
        raise TypeError("A workspace UUID is required")
    followups.test_recipient()
    cursor = None
    while not stop.is_set():
        try:
            jobs = followups.due_jobs(business_uuid, after=cursor)
            for job in jobs:
                if stop.is_set():
                    return
                try:
                    status = followups.process_job(job)
                except Exception as exc:  # noqa: BLE001 - isolate jobs and omit customer data
                    log.error(
                        "Job %s needs review (%s)",
                        job["followup_uuid"],
                        type(exc).__name__,
                    )
                    continue
                level = (
                    logging.WARNING if status in ("SENDING", "FAILED") else logging.INFO
                )
                log.log(level, "Job %s result %s", job["followup_uuid"], status)
            cursor = None
            if len(jobs) == followups.BATCH_SIZE:
                last = jobs[-1]
                cursor = (
                    datetime.fromisoformat(last["scheduled_at"]).isoformat(),
                    UUID(last["followup_uuid"]),
                )
        except Exception as exc:  # noqa: BLE001 - retry the poll without exposing credentials
            log.error("Queue poll failed (%s)", type(exc).__name__)
        stop.wait(settings.scheduler_poll_seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--business", type=UUID, required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stop = Event()

    def shutdown(*_):
        stop.set()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    serve(args.business, stop)


if __name__ == "__main__":
    main()
