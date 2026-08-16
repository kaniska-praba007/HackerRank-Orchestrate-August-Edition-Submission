"""Retry helpers for transient Gemini failures."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def with_retry(
    operation: Callable[[], T],
    *,
    max_attempts: int = 3,
    delay_seconds: float = 0.5,
    retryable: Callable[[Exception], bool] | None = None,
) -> T:
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except Exception as error:
            last_error = error
            if attempt >= max_attempts or (retryable and not retryable(error)):
                raise
            time.sleep(delay_seconds * attempt)
    raise last_error  # pragma: no cover
