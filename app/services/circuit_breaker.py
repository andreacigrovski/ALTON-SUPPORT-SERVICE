"""An async circuit breaker you wrap around one dependency."""

import logging
import threading
import time
from typing import Awaitable, Callable, Tuple, Type, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


class CircuitOpen(RuntimeError):
    """Raised instead of calling a dependency the breaker has given up on."""

    def __init__(self, name: str, retry_in_s: float):
        super().__init__(
            f"circuit '{name}' is open; retry in {retry_in_s:.1f}s"
        )
        self.name = name
        self.retry_in_s = retry_in_s


class CircuitBreaker:
    """Guards one async dependency. Create one per dependency, at module level."""

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int,
        recovery_timeout: float,
        counts_as_failure: Tuple[Type[BaseException], ...],
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.counts_as_failure = counts_as_failure

        self._lock = threading.Lock()
        self._state = CLOSED
        self._consecutive_failures = 0
        self._opened_at = 0.0

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    async def call(
        self,
        func: Callable[..., Awaitable[T]],
        *args,
        **kwargs,
    ) -> T:
        """Run an async function through the breaker.

        Raises CircuitOpen without calling the dependency while the circuit
        is open.
        """
        self._before_call()

        try:
            result = await func(*args, **kwargs)
        except self.counts_as_failure:
            self._on_failure()
            raise

        self._on_success()
        return result

    def _before_call(self) -> None:
        with self._lock:
            if self._state != OPEN:
                return

            waited = time.monotonic() - self._opened_at

            if waited < self.recovery_timeout:
                raise CircuitOpen(
                    self.name,
                    self.recovery_timeout - waited,
                )

            self._state = HALF_OPEN
            logger.warning(
                "circuit half-open",
                extra={
                    "circuit": self.name,
                    "state": HALF_OPEN,
                },
            )

    def _on_success(self) -> None:
        with self._lock:
            if self._state == HALF_OPEN:
                logger.warning(
                    "circuit closed",
                    extra={
                        "circuit": self.name,
                        "state": CLOSED,
                    },
                )

            self._state = CLOSED
            self._consecutive_failures = 0

    def _on_failure(self) -> None:
        with self._lock:
            self._consecutive_failures += 1

            if (
                self._state == HALF_OPEN
                or self._consecutive_failures >= self.failure_threshold
            ):
                self._state = OPEN
                self._opened_at = time.monotonic()

                logger.warning(
                    "circuit open",
                    extra={
                        "circuit": self.name,
                        "state": OPEN,
                        "consecutive_failures": self._consecutive_failures,
                    },
                )