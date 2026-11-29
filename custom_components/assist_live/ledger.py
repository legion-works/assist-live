import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, get_args
from uuid import uuid7

from assist_live_client import AssistLiveClient
from assist_live_client.models import HealthCapabilities, TimingEvent, TurnOpen
from assist_live_client.protocol import ProtocolError

from .const import (
    MAX_PENDING_TIMING_EVENTS,
    MAX_SPEAKER_DISTANCE,
    MAX_SPEAKER_READS,
    MAX_SPEAKER_READS_PER_SATELLITE,
    TIMING_EVENT_TIMEOUT,
)
from .server_auth import ServerAuth

if TYPE_CHECKING:
    from .tts_timing import TTSStartTiming
    from .turn_storage import SaveTurn

_LOGGER = logging.getLogger(__name__)
_PLAYBACK_MARKER_LIMIT = 8

type FallbackReason = Literal[
    "fallback_unavailable",
    "health_timeout",
    "health_error",
    "server_unhealthy",
    "stt_unsupported",
    "tts_unsupported",
    "not_local_only",
    "destination_not_local",
    "open_refused",
    "open_error",
    "stream_refused",
    "stream_closed",
    "stream_error",
    "message_timeout",
]


def stream_failure_reason(error: Exception) -> FallbackReason:
    if isinstance(error, TimeoutError):
        return "message_timeout"
    if isinstance(error, StopAsyncIteration):
        return "stream_closed"
    if isinstance(error, ProtocolError):
        if error.kind == "timeout":
            return "message_timeout"
        if error.kind == "refused":
            return "stream_refused"
        if error.kind == "closed":
            return "stream_closed"
    return "stream_error"


@dataclass
class Record:
    turn: TurnOpen
    opened: float
    status: str = "open"
    closed: float | None = None
    closed_by: str | None = None
    stages: set[str] = field(default_factory=set)
    timings: dict[str, dict[str, Any]] = field(default_factory=dict)
    destinations: list[dict[str, str]] = field(default_factory=list)
    speaker: dict[str, Any] | None = None
    voice: str | None = None
    audio_format: dict[str, Any] | None = None
    tts_audio_output: Literal[
        "streamed", "early_start", "in_stream_fallback", "fallback", "unknown"
    ] = "unknown"
    reply_start: Literal["early"] | None = None
    tts_start_warned: bool = False
    server_refusals: dict[str, str] = field(default_factory=dict)
    fallback_reasons: dict[str, FallbackReason] = field(default_factory=dict)
    server_audio_samples: int | None = None
    server_audio_last_chunk_samples: int = 0
    open_failure: FallbackReason = "open_error"
    open_error_class: str = "None"
    last_activity: float | None = None
    reply_boundary_utc_ns: int | None = None
    playback_starts: dict[int, float] = field(default_factory=dict)
    playback_ends: dict[int, float] = field(default_factory=dict)

    def note_reply_boundary(self, stage: str, t_utc_ns: int) -> bool:
        if stage in {"stt_final", "stt_final_received"} or (
            stage.startswith("tts_") and stage != "tts_failed"
        ):
            if (
                self.reply_boundary_utc_ns is None
                or t_utc_ns < self.reply_boundary_utc_ns
            ):
                self.reply_boundary_utc_ns = t_utc_ns
                return True
        return False


@dataclass
class SpeakerRead:
    satellite: str
    task: asyncio.Task[None]
    cleanup: asyncio.Task[None] | None = None


class TurnLedger:
    def __init__(
        self, client: AssistLiveClient, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.client = client
        self.auth = ServerAuth()
        self.clock = clock
        self.records: dict[str, Record] = {}
        self._active: dict[str, str] = {}
        self._previous: dict[str, Record] = {}
        self._pending: list[TimingEvent] = []
        self._fallback_parts: dict[str, set[str]] = {}
        self._pending_opens: dict[str, TurnOpen] = {}
        self._opening: dict[str, asyncio.Event] = {}
        self._retry_opens = False
        self._event_sender: asyncio.Task[None] | None = None
        self.create_event_task: Callable[
            [Coroutine[Any, Any, None]], asyncio.Task[None]
        ] = asyncio.create_task
        self._events_failed = False
        self._events_stopped = False
        self.counters_since_utc_ns = time.time_ns()
        self.timing_events_dropped = 0
        self.turn_opens_dropped = 0
        self._connected: set[str] = set()
        self._refused_opens: set[str] = set()
        self.failures: dict[str, int] = {}
        self.fallback_reasons = {
            reason: 0 for reason in get_args(FallbackReason.__value__)
        }
        self.late_server_failures = 0
        self.early_reply_starts = 0
        self.save: SaveTurn | None = None
        self.record_transcripts = False
        self.latest: dict[str, Record] = {}
        self.listeners: set[Callable[[], None]] = set()
        self.speaker_event: Callable[[dict[str, Any]], None] | None = None
        self.speaker_destination: Callable[[dict[str, Any]], None] | None = None
        self.fallback_policy: Callable[[str], Awaitable[str]] | None = None
        self.speaker_reads: dict[str, SpeakerRead] = {}
        self._speaker_read_lock = asyncio.Lock()
        self._speaker_results: dict[str, None] = {}
        self.speaker_missing = 0
        self.speaker_not_identified = 0
        self.speaker_superseded = 0
        self.local_only = False
        self.last_health: HealthCapabilities | None = None

    def server_selected(
        self, health: HealthCapabilities, part: Literal["stt", "tts"], turn_id: str
    ) -> bool:
        self.last_health = health
        record = self.records[turn_id]
        record.server_refusals.pop(part, None)
        if health.healthy is not True:
            record.fallback_reasons[part] = "server_unhealthy"
            return False
        if getattr(health, part) is not True:
            record.fallback_reasons[part] = (
                "stt_unsupported" if part == "stt" else "tts_unsupported"
            )
            return False
        if self.local_only:
            if health.local_only is not True:
                record.server_refusals[part] = "server_not_local_only"
                record.fallback_reasons[part] = "not_local_only"
                return False
            if (
                not isinstance(health.destinations, Mapping)
                or health.destinations.get(part) != "local"
            ):
                record.server_refusals[part] = "server_destination_not_local"
                record.fallback_reasons[part] = "destination_not_local"
                return False
        return True

    async def stop_speaker_reads(self) -> None:
        reads = list(self.speaker_reads.values())
        tasks = [read.task for read in reads]
        for task in tasks:
            task.cancel()
        if tasks:
            # A completed task can have a queued pre-start cleanup callback.
            await asyncio.wait(tasks)
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(
            *(read.cleanup for read in reads if read.cleanup is not None),
            return_exceptions=True,
        )

    async def prepare_speaker_read(self, satellite: str) -> None:
        # Cancellation can suspend for socket cleanup. Serialize admission so
        # concurrent turns cannot cancel and count the same pending read twice.
        async with self._speaker_read_lock:
            pending = [
                turn_id
                for turn_id, read in self.speaker_reads.items()
                if not read.task.done()
            ]
            same_satellite = [
                turn_id
                for turn_id in pending
                if self.speaker_reads[turn_id].satellite == satellite
            ]
            victims = same_satellite[
                : max(0, len(same_satellite) - MAX_SPEAKER_READS_PER_SATELLITE + 1)
            ]
            remaining = [turn_id for turn_id in pending if turn_id not in victims]
            victims.extend(remaining[: max(0, len(remaining) - MAX_SPEAKER_READS + 1)])
            reads = [self.speaker_reads[turn_id] for turn_id in victims]
            tasks = [read.task for read in reads]
            for turn_id, task in zip(victims, tasks, strict=True):
                if task.cancel() and not self.has_speaker_result(turn_id):
                    self.speaker_superseded += 1
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
                await asyncio.gather(
                    *(read.cleanup for read in reads if read.cleanup is not None),
                    return_exceptions=True,
                )

    def current(self, satellite: str) -> TurnOpen | None:
        if turn_id := self._active.get(satellite):
            record = self.records[turn_id]
            if self.clock() - record.opened < 120:
                return record.turn
            self._close(record, "turn_limit")
        return None

    def _close(
        self, record: Record, stage: str, *, closed_at: float | None = None
    ) -> None:
        record.status = "complete" if stage == "playback_end" else "incomplete"
        record.closed_by = stage
        if closed_at is None:
            closed_at = record.last_activity
        record.closed = record.opened if closed_at is None else closed_at
        self._active.pop(record.turn.satellite, None)
        self._previous[record.turn.satellite] = record
        self.prune()

    def prune(self) -> None:
        # The 10 s parent window also covers the server's 5 s reorder window.
        closed = [
            record for record in self.records.values() if record.closed is not None
        ]
        remove = {
            record.turn.turn_id
            for record in closed
            if record.closed is not None and self.clock() - record.closed >= 10
        }
        remaining = [record for record in closed if record.turn.turn_id not in remove]
        parents = {record.turn.turn_id for record in self._previous.values()}
        evictable = [
            record for record in remaining if record.turn.turn_id not in parents
        ]
        remove.update(
            record.turn.turn_id for record in evictable[: max(0, len(remaining) - 128)]
        )
        for turn_id in remove:
            self.records.pop(turn_id)
        self._previous = {
            satellite: record
            for satellite, record in self._previous.items()
            if record.turn.turn_id in self.records
        }
        self._pending = [
            event
            for event in self._pending
            if event.turn_id in self.records
            or event.turn_id in self._connected
            or event.turn_id in self._refused_opens
            or event.turn_id in self._pending_opens
        ]
        retained = self.records.keys() | {event.turn_id for event in self._pending}
        self._pending_opens = {
            turn_id: turn
            for turn_id, turn in self._pending_opens.items()
            if turn_id in retained
        }
        self._fallback_parts = {
            turn_id: parts
            for turn_id, parts in self._fallback_parts.items()
            if turn_id in retained
        }
        # Pending events can outlive the short record-retention window.
        self._connected.intersection_update(retained)
        self._refused_opens.intersection_update(retained)

    def _open(self, satellite: str, kind: Literal["voice", "tts_only"]) -> TurnOpen:
        self.prune()
        if current := self.current(satellite):
            self.mark(current.turn_id, "turn_superseded")
            self._close(self.records[current.turn_id], "turn_superseded")
        previous = self._previous.get(satellite)
        parent = (
            previous.turn.turn_id
            if previous is not None
            and previous.closed is not None
            and previous.turn.turn_id in self._connected
            and previous.closed_by == "playback_end"
            and self.clock() - previous.closed < 10
            else None
        )
        turn = TurnOpen(
            str(uuid7()),
            satellite,
            kind,
            parent,
            None,
            self.record_transcripts,
            opened_utc_ns=time.time_ns(),
        )
        self._pending_opens[turn.turn_id] = turn
        self.records[turn.turn_id] = Record(turn, self.clock())
        self.latest[satellite] = self.records[turn.turn_id]
        self._active[satellite] = turn.turn_id
        self.changed()
        return turn

    def changed(self) -> None:
        for listener in tuple(self.listeners):
            listener()

    async def use_fallback(
        self,
        turn_id: str,
        part: str,
        entity_id: str,
        *,
        reason: FallbackReason,
        error_class: str = "None",
        server_audio_samples: int | None = None,
        server_audio_last_chunk_samples: int | None = None,
    ) -> None:
        entity_id = entity_id or "unknown"
        mode = (
            await self.fallback_policy(entity_id)
            if self.fallback_policy and reason != "fallback_unavailable"
            else "unknown"
        )
        self.used(turn_id, part, entity_id, mode)
        if record := self.records.get(turn_id):
            record.fallback_reasons[part.removesuffix("_fallback")] = reason
            if (
                part == "stt_fallback"
                and server_audio_samples is not None
                and server_audio_last_chunk_samples is not None
            ):
                record.server_audio_samples = server_audio_samples
                record.server_audio_last_chunk_samples = server_audio_last_chunk_samples
        self.mark(turn_id, "fallback_used", reason=reason)
        _LOGGER.debug("fallback_used reason=%s error=%s", reason, error_class)

    def used(self, turn_id: str, part: str, provider: str, mode: str) -> None:
        if record := self.records.get(turn_id):
            row = {"part": part, "provider": provider, "destination": mode}
            if row not in record.destinations:
                record.destinations.append(row)
            self.changed()

    def has_speaker_result(self, turn_id: str) -> bool:
        return turn_id in self._speaker_results

    def speaker_result(
        self, turn_id: str, result: dict[str, Any], *, satellite: str | None = None
    ) -> None:
        record = self.records.get(turn_id)
        if record is not None:
            if satellite is not None and satellite != record.turn.satellite:
                return
            satellite = record.turn.satellite
        if satellite is None or turn_id in self._speaker_results:
            return
        # Audio and timing streams can deliver the same result. Keep the recent
        # result IDs separate from records, which can expire before the result.
        self._speaker_results[turn_id] = None
        if len(self._speaker_results) > 128:
            self._speaker_results.pop(next(iter(self._speaker_results)))
        if not result.get("name") and result["destination"] == "local":
            self.speaker_not_identified += 1
            return
        speaker = {
            "name": result.get("name", ""),
            "distance": result["distance"],
            "destination": result["destination"],
        }
        if record is not None:
            record.speaker = speaker
        self.used(turn_id, "speaker", "speaker_plugin", result["destination"])
        if not speaker["name"]:
            if self.speaker_destination is not None:
                self.speaker_destination(speaker)
        elif self.speaker_event is not None:
            self.speaker_event(
                {
                    "turn_id": turn_id,
                    "satellite": satellite,
                    **speaker,
                }
            )

    def observe(self, event: dict[str, Any]) -> None:
        record = self.records.get(event.get("turn_id", ""))
        if record is not None and record.turn.satellite != event["satellite"]:
            return
        if event["stage"] == "speaker_result":
            # The server records the wire result without part/provider fields
            # (server revision b3b1e16, app.py). Storage omits an empty name
            # (store.py:63-68), but its destination can still be cloud.
            data = event.get("data", {})
            if (
                data.get("destination") in {"local", "cloud"}
                and isinstance(data.get("distance"), (int, float))
                and not isinstance(data["distance"], bool)
                and 0 <= data["distance"] <= MAX_SPEAKER_DISTANCE
            ):
                self.speaker_result(
                    event["turn_id"], data, satellite=event["satellite"]
                )
        if record is None:
            return
        stage = event["stage"]
        data = event.get("data", {})
        if stage == "speaker_result":
            record.stages.add(stage)
        keep_local_end = (
            stage == "end_decision"
            and record.timings.get(stage, {}).get("decision_source") == "ha_audio_end"
            and data.get("decision_source") != "ha_audio_end"
        )
        if "t_utc_ns" in event and not keep_local_end:
            record.timings[stage] = {
                key: event.get(key)
                for key in ("t_utc_ns", "quality", "uncertainty_ms", "source")
            }
        if stage == "end_decision" and stage in record.timings and not keep_local_end:
            record.timings[stage]["decision_source"] = data.get("decision_source") or (
                "server_detector"
                if event.get("source") == "server"
                else event.get("source", "unknown")
            )
        if stage != "speaker_result" and data.get("part") in {
            "stt",
            "tts",
            "speaker",
            "stt_fallback",
            "tts_fallback",
        }:
            part = data["part"]
            mode = data.get("destination", "unknown")
            provider = data.get("provider", "unknown")
            if mode in {"local", "cloud", "unknown"} and isinstance(provider, str):
                placeholder = next(
                    (
                        row
                        for row in record.destinations
                        if row["part"] == part and row["provider"] == "server"
                    ),
                    None,
                )
                if placeholder is not None:
                    placeholder.update(provider=provider, destination=mode)
                else:
                    self.used(record.turn.turn_id, part, provider, mode)
        self.device_event(
            event["satellite"],
            event.get("turn_id"),
            stage,
            t_utc_ns=event.get("t_utc_ns"),
        )
        self.changed()

    def open_voice(self, satellite: str) -> TurnOpen:
        return self._open(satellite, "voice")

    def open_tts(self, satellite: str) -> TurnOpen:
        current = self.current(satellite)
        if current and current.turn_type == "voice":
            if {"stt_final", "stt_final_received"} & self.records[
                current.turn_id
            ].stages:
                return current
        return self._open(satellite, "tts_only")

    def mark(
        self,
        turn_id: str,
        stage: str,
        *,
        decision_source: str | None = None,
        reason: FallbackReason | None = None,
        transcript: str | None = None,
    ) -> None:
        record = self.records.get(turn_id)
        if record is None or self._events_stopped:
            return
        if stage == "fallback_used":
            if reason is None:
                raise ValueError("fallback reason required")
            self.fallback_reasons[reason] += 1
        # An administrative close must not use the next turn's open time.
        if stage != "turn_superseded":
            record.last_activity = self.clock()
        if stage in {"stt_failed", "tts_failed", "fallback_used"}:
            self.failures[stage] = self.failures.get(stage, 0) + 1
        record.stages.add(stage)
        if stage in {"stt_failed", "tts_failed"}:
            # The server uses fallback markers, not destination rows.
            part = stage.removesuffix("_failed")
            if part not in self._fallback_parts.get(turn_id, set()) and not any(
                event.turn_id == turn_id
                and event.stage == "fallback_used"
                and event.data.get("part") == part
                for event in self._pending
            ):
                self.changed()
                return
        data: dict[str, object] = {}
        if (
            stage == "stt_final"
            and record.turn.record_transcripts
            and transcript is not None
        ):
            data["transcript"] = transcript
        if decision_source is not None:
            data["decision_source"] = decision_source
        if reason is not None:
            data["reason"] = reason
        if (
            stage == "fallback_used"
            and record.destinations
            and record.destinations[-1]["part"].endswith("_fallback")
        ):
            data["part"] = record.destinations[-1]["part"].removesuffix("_fallback")
        try:
            event = TimingEvent(
                turn_id,
                record.turn.satellite,
                "integration",
                stage,
                time.time_ns(),
                "proxy" if decision_source is not None else "measured",
                None,
                data=data,
            )
        except ValueError:
            if stage != "fallback_used" or reason != "fallback_unavailable":
                raise
            # Older clients refuse this cause. Keep the failure local until
            # the client can validate its fallback marker.
            self.changed()
            return
        self._queue_event(event)
        boundary_changed = record.note_reply_boundary(stage, event.t_utc_ns)
        timing = {
            "t_utc_ns": self._pending[-1].t_utc_ns,
            "quality": self._pending[-1].quality,
            "uncertainty_ms": None,
            "source": "integration",
            "decision_source": decision_source,
            **({"reason": data["reason"]} if "reason" in data else {}),
        }
        if not (
            decision_source == "server_detector"
            and record.timings.get(stage, {}).get("source") == "server"
        ):
            record.timings[stage] = timing
        if (
            boundary_changed
            and record.turn.turn_type == "voice"
            and record.playback_starts
            and record.playback_ends
            and record.last_activity is not None
            and self.current(record.turn.satellite) == record.turn
        ):
            self._close_reply_playback(record, record.last_activity)
        self.changed()

    def satellite_state(self, satellite: str, state: str) -> None:
        if turn := self.current(satellite):
            self.records[turn.turn_id].last_activity = self.clock()
            self.records[turn.turn_id].stages.add("satellite_state")
            self._queue_event(
                TimingEvent(
                    turn.turn_id,
                    satellite,
                    "ha_state",
                    "satellite_state",
                    time.time_ns(),
                    "proxy",
                    None,
                    data={"state": state},
                )
            )

    def device_event(
        self,
        satellite: str,
        turn_id: str | None,
        stage: str,
        *,
        t_utc_ns: int | None = None,
    ) -> None:
        turn = self.current(satellite)
        if turn is None or turn.turn_id != turn_id:
            return
        record = self.records[turn.turn_id]
        record.stages.add(stage)
        received_at = self.clock()
        record.last_activity = received_at
        boundary_changed = t_utc_ns is not None and record.note_reply_boundary(
            stage, t_utc_ns
        )
        if turn.turn_type == "tts_only":
            if stage == "playback_end":
                self._close(record, "playback_end")
            return
        if t_utc_ns is not None and stage in {"playback_start", "playback_end"}:
            markers = (
                record.playback_starts
                if stage == "playback_start"
                else record.playback_ends
            )
            markers.setdefault(t_utc_ns, received_at)
            if len(markers) > _PLAYBACK_MARKER_LIMIT:
                del markers[min(markers)]
        elif not boundary_changed:
            return
        self._close_reply_playback(record, received_at)

    def _close_reply_playback(self, record: Record, received_at: float) -> None:
        boundary = record.reply_boundary_utc_ns
        if boundary is None:
            return
        start = min((t for t in record.playback_starts if t > boundary), default=None)
        if start is None:
            return
        end = min((t for t in record.playback_ends if t >= start), default=None)
        if end is not None:
            # The parent window starts when the ledger can pair the markers.
            self._close(record, "playback_end", closed_at=received_at)

    async def connect(
        self, turn: TurnOpen, *, timing: TTSStartTiming | None = None
    ) -> bool:
        record = self.records.get(turn.turn_id)
        if self.save is not None:
            if timing is None:
                await self.save()
            else:
                with timing.save(
                    "connect_save", "connect_turn_store_lock_wait"
                ) as wait:
                    await self.save(lock_wait=wait)
        if record is None or self.current(turn.satellite) != turn:
            return False
        if turn.turn_id in self._connected:
            return True
        if turn.turn_id in self._refused_opens:
            return False
        # Maintenance can open this turn before its entity connects.
        if opened := self._opening.get(turn.turn_id):
            with (
                timing.measure("concurrent_open_wait")
                if timing is not None
                else nullcontext()
            ):
                async with asyncio.timeout(10):
                    await opened.wait()
            return (
                turn.turn_id in self._connected and self.current(turn.satellite) == turn
            )
        self._opening[turn.turn_id] = asyncio.Event()
        try:
            with timing.measure("open_post") if timing is not None else nullcontext():
                async with asyncio.timeout(10):
                    await self.auth.request(self.client.open_turn, turn)
            self._pending_opens.pop(turn.turn_id, None)
            self._connected.add(turn.turn_id)
            self.schedule_events()
            return self.current(turn.satellite) == turn
        except (ProtocolError, TimeoutError, OSError) as error:
            record.open_failure = (
                "open_refused"
                if isinstance(error, ProtocolError) and error.kind == "refused"
                else "open_error"
            )
            record.open_error_class = type(error).__name__
            return False
        finally:
            self._opening.pop(turn.turn_id).set()

    def _queue_event(self, event: TimingEvent) -> None:
        if self._events_stopped:
            return
        if len(self._pending) >= MAX_PENDING_TIMING_EVENTS:
            self._pending.pop(0)
            self.timing_events_dropped += 1
        self._pending.append(event)

    def schedule_events(self, *, retry: bool = False) -> None:
        if self._events_stopped:
            return
        if retry:
            self._events_failed = False
            self._retry_opens = True
        if self._events_failed or (
            self._event_sender is not None and not self._event_sender.done()
        ):
            return
        if any(
            event.turn_id in self._connected or event.turn_id in self._refused_opens
            for event in self._pending
        ) or (self._retry_opens and self._pending_opens):
            self._event_sender = self.create_event_task(self.flush())

    async def flush(self) -> None:
        while not self._events_stopped:
            if self._retry_opens:
                turn = next(
                    (
                        t
                        for key, t in self._pending_opens.items()
                        if key not in self._opening
                    ),
                    None,
                )
                if turn is not None:
                    if self.latest[turn.satellite].turn != turn:
                        self._pending_opens.pop(turn.turn_id)
                        self.turn_opens_dropped += 1
                        reason = "stale_turn_open"
                        self.failures[reason] = self.failures.get(reason, 0) + 1
                        pending = len(self._pending)
                        self._pending = [
                            event
                            for event in self._pending
                            if event.turn_id != turn.turn_id
                        ]
                        self.timing_events_dropped += pending - len(self._pending)
                        continue
                    self._opening[turn.turn_id] = asyncio.Event()
                    try:
                        async with asyncio.timeout(TIMING_EVENT_TIMEOUT):
                            await self.auth.request(self.client.open_turn, turn)
                    except ProtocolError as error:
                        if error.kind != "refused":
                            self._events_failed = True
                            self._retry_opens = False
                            return
                        # A conflicting or too-old open can have accepted events.
                        # The server must check each queued event.
                        self.turn_opens_dropped += 1
                        self._refused_opens.add(turn.turn_id)
                        if record := self.records.get(turn.turn_id):
                            record.open_failure = "open_refused"
                            record.open_error_class = type(error).__name__
                    except TimeoutError, OSError:
                        self._events_failed = True
                        self._retry_opens = False
                        return
                    else:
                        self._connected.add(turn.turn_id)
                    finally:
                        self._opening.pop(turn.turn_id).set()
                    self._pending_opens.pop(turn.turn_id, None)
            event = next(
                (
                    e
                    for e in self._pending
                    if e.turn_id in self._connected or e.turn_id in self._refused_opens
                ),
                None,
            )
            if event is None:
                if self._retry_opens and any(
                    key not in self._opening for key in self._pending_opens
                ):
                    continue
                self._retry_opens = False
                return
            if event.stage in {"stt_failed", "tts_failed"} and (
                event.stage.removesuffix("_failed")
                not in self._fallback_parts.get(event.turn_id or "", set())
            ):
                # A removed fallback marker leaves no accepted failure owner.
                self._pending = [item for item in self._pending if item is not event]
                continue
            try:
                async with asyncio.timeout(TIMING_EVENT_TIMEOUT):
                    await self.auth.request(self.client.event, event)
            except ProtocolError as error:
                if error.kind == "refused":
                    retained = any(item is event for item in self._pending)
                    self._pending = [
                        item for item in self._pending if item is not event
                    ]
                    self.timing_events_dropped += int(retained)
                    continue
                self._events_failed = True
                return
            except TimeoutError, OSError:
                self._events_failed = True
                return
            if (
                event.stage == "fallback_used"
                and event.turn_id is not None
                and isinstance(part := event.data.get("part"), str)
                and part in {"stt", "tts"}
            ):
                self._fallback_parts.setdefault(event.turn_id, set()).add(part)
            # The queue can remove an in-flight event when it reaches its limit.
            self._pending = [item for item in self._pending if item is not event]

    async def stop_events(self) -> None:
        self._events_stopped = True
        if self._event_sender is not None:
            self._event_sender.cancel()
            await asyncio.gather(self._event_sender, return_exceptions=True)
            self._event_sender = None
        self._pending.clear()
        self._pending_opens.clear()
        self._fallback_parts.clear()
        self._refused_opens.clear()

    def snapshot(self) -> list[dict[str, str]]:
        return [
            {"turn_id": turn_id, "satellite": satellite}
            for satellite, turn_id in self._active.items()
        ]

    async def restore(self, rows: list[dict[str, str]]) -> None:
        for row in rows:
            try:
                # docs/design.md: each timing event request has a 2 s limit.
                async with asyncio.timeout(TIMING_EVENT_TIMEOUT):
                    await self.auth.request(
                        self.client.event,
                        TimingEvent(
                            row["turn_id"],
                            row["satellite"],
                            "integration",
                            "turn_superseded",
                            time.time_ns(),
                            "measured",
                            None,
                            data={"reason": "restart"},
                        ),
                    )
            except ProtocolError, TimeoutError, OSError:
                pass
