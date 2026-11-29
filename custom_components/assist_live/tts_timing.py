import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from .turn_storage import StoreLockWait

if TYPE_CHECKING:
    from .ledger import Record

_LOGGER = logging.getLogger(__name__)
SLOW_START_MS = 2000


class TTSStartTiming:
    def __init__(
        self,
        clock: Callable[[], float],
        started: float,
        record: Record,
        satellite: str,
    ) -> None:
        self.clock = clock
        self.started = started
        self.record = record
        self.satellite = satellite
        self.steps: dict[str, float] = {}

    def mark(
        self,
        stage: str,
        *,
        duration: float | None = None,
        result: str = "-",
        at: float | None = None,
    ) -> float:
        elapsed = ((self.clock() if at is None else at) - self.started) * 1000
        step_ms = elapsed if duration is None else duration * 1000
        self.steps[stage] = step_ms
        _LOGGER.debug(
            "TTS start timing turn_id=%s satellite=%s stage=%s elapsed_ms=%.0f "
            "step_ms=%.0f result=%s",
            self.record.turn.turn_id,
            self.satellite,
            stage,
            elapsed,
            step_ms,
            result,
        )
        return elapsed

    @contextmanager
    def measure(self, stage: str) -> Iterator[None]:
        started = self.clock()
        try:
            yield
        finally:
            self.mark(stage, duration=self.clock() - started)

    @contextmanager
    def save(self, stage: str, lock_stage: str) -> Iterator[StoreLockWait]:
        wait = StoreLockWait()
        started = self.clock()
        try:
            yield wait
        finally:
            finished = self.clock()
            if wait.seconds is not None:
                self.mark(lock_stage, duration=wait.seconds, at=finished)
            self.mark(stage, duration=finished - started, at=finished)

    def checkpoint(self, stage: str) -> None:
        elapsed = self.mark(stage)
        if elapsed > SLOW_START_MS and not self.record.tts_start_warned:
            self.record.tts_start_warned = True
            self._warn(stage, elapsed)

    def _warn(self, stage: str, elapsed: float) -> None:
        steps = (
            "store_save",
            "turn_store_lock_wait",
            "health",
            "connect",
            "connect_save",
            "connect_turn_store_lock_wait",
            "concurrent_open_wait",
            "open_post",
            "first_text",
            "server_format",
            "first_server_audio",
            "early_silence",
            "fallback_start",
            "stream_return",
        )
        details = " ".join(
            f"{step}_ms={self.steps[step]:.0f}"
            if step in self.steps
            else f"{step}_ms=-"
            for step in steps
        )
        _LOGGER.warning(
            "TTS start slow turn_id=%s satellite=%s stage=%s elapsed_ms=%.0f %s",
            self.record.turn.turn_id,
            self.satellite,
            stage,
            elapsed,
            details,
        )
