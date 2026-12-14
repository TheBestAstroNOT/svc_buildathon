"""Rolling per-minute request budgets for a single API process."""

from collections import deque
from collections.abc import Mapping
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException

from .config import settings

WINDOW_SECONDS = 60
Bucket = tuple[str, str]


class RollingBudget:
    def __init__(self, *, clock=monotonic, max_buckets: int = 4096):
        self._clock = clock
        self._max_buckets = max_buckets
        self._buckets: dict[Bucket, deque[float]] = {}
        self._lock = Lock()
        self._next_sweep = 0.0

    def retry_after(self, limits: Mapping[Bucket, int]) -> int | None:
        """Consume one slot from every budget only when all have room."""
        with self._lock:
            now = self._clock()
            cutoff = now - WINDOW_SECONDS
            if now >= self._next_sweep:
                self._buckets = {
                    key: attempts
                    for key, attempts in self._buckets.items()
                    if attempts and attempts[-1] > cutoff
                }
                self._next_sweep = now + WINDOW_SECONDS

            expiries = []
            missing = 0
            for key, limit in limits.items():
                attempts = self._buckets.get(key)
                if attempts is None:
                    missing += 1
                    continue
                while attempts and attempts[0] <= cutoff:
                    attempts.popleft()
                if len(attempts) >= limit:
                    expiries.append(attempts[-limit] + WINDOW_SECONDS)
            if expiries:
                return max(1, ceil(max(expiries) - now))

            if len(self._buckets) + missing > self._max_buckets:
                return max(1, ceil(self._next_sweep - now))
            for key in limits:
                self._buckets.setdefault(key, deque()).append(now)
            return None


budget = RollingBudget()


def require_budget(limits: Mapping[Bucket, int], detail: str) -> None:
    seconds = budget.retry_after(limits)
    if seconds is not None:
        raise HTTPException(
            429,
            detail,
            headers={"Retry-After": str(seconds), "Cache-Control": "no-store"},
        )


def check_api(user_uuid: str) -> None:
    require_budget(
        {("api_user", user_uuid): settings.api_requests_per_user_per_minute},
        "API request limit reached",
    )


def check_gemini(user_uuid: str, business_uuid: str) -> None:
    require_budget(
        {
            ("gemini_user", user_uuid): settings.gemini_requests_per_user_per_minute,
            (
                "gemini_workspace",
                business_uuid,
            ): settings.gemini_requests_per_workspace_per_minute,
            ("gemini_service", ""): settings.gemini_requests_per_service_per_minute,
        },
        "Gemini generation limit reached",
    )
