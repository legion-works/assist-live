from itertools import permutations
from uuid import UUID

import pytest


def observe(ledger, turn, stage, t_utc_ns, *, source="device"):
    ledger.observe(
        {
            "turn_id": turn.turn_id,
            "satellite": turn.satellite,
            "stage": stage,
            "source": source,
            "t_utc_ns": t_utc_ns,
            "quality": "proxy" if source == "device" else "measured",
        }
    )


@pytest.mark.parametrize("delayed_start", [False, True])
async def test_early_playback_does_not_split_voice_reply(
    ledger, client, drain_timing_events, monkeypatch, delayed_start
):
    monkeypatch.setattr("custom_components.assist_live.ledger.time.time_ns", lambda: 10)
    turn = ledger.open_voice("satellite-a")
    assert await ledger.connect(turn)
    record = ledger.records[turn.turn_id]

    if delayed_start:
        ledger.mark(turn.turn_id, "stt_final_received")
    observe(ledger, turn, "playback_start", 9)
    observe(ledger, turn, "playback_end", 11 if delayed_start else 9)
    assert ledger.current(turn.satellite) == turn
    assert record.closed_by is None
    assert record.timings["playback_start"]["t_utc_ns"] == 9
    assert "playback_end" in record.stages

    if not delayed_start:
        ledger.mark(turn.turn_id, "stt_final_received")
    ledger.satellite_state(turn.satellite, "responding")
    assert ledger.open_tts(turn.satellite) == turn
    ledger.mark(turn.turn_id, "tts_first_text")
    ledger.schedule_events()
    await drain_timing_events(ledger)
    events = [call.args[0] for call in client.event.await_args_list]
    assert [(event.stage, event.turn_id, event.data) for event in events] == [
        ("stt_final_received", turn.turn_id, {}),
        ("satellite_state", turn.turn_id, {"state": "responding"}),
        ("tts_first_text", turn.turn_id, {}),
    ]
    client.open_turn.assert_awaited_once_with(turn)

    observe(ledger, turn, "playback_start", 12)
    assert ledger.current(turn.satellite) == turn
    observe(ledger, turn, "playback_end", 13)
    assert ledger.current(turn.satellite) is None
    assert record.closed_by == "playback_end"
    assert list(ledger.records) == [turn.turn_id]


@pytest.mark.parametrize("boundary", ["stt_final", "tts_text_received"])
def test_voice_playback_end_requires_start(ledger, boundary):
    turn = ledger.open_voice("satellite-a")
    observe(ledger, turn, boundary, 10, source="server")
    observe(ledger, turn, "playback_end", 11)
    assert ledger.current(turn.satellite) == turn
    observe(ledger, turn, "playback_start", 12)
    assert ledger.current(turn.satellite) == turn
    observe(ledger, turn, "playback_end", 13)
    assert ledger.current(turn.satellite) is None


@pytest.mark.parametrize("followup_time, has_parent", [(13.999, True), (14.0, False)])
async def test_end_first_reply_uses_pair_completion_time(
    ledger, followup_time, has_parent
):
    now = 0.0
    ledger.clock = lambda: now
    turn = ledger.open_voice("satellite-a")
    assert await ledger.connect(turn)
    observe(ledger, turn, "stt_final", 10, source="server")

    now = 1.0
    observe(ledger, turn, "playback_end", 30)
    assert ledger.current(turn.satellite) == turn
    assert ledger.open_tts(turn.satellite) == turn

    now = 4.0
    observe(ledger, turn, "playback_start", 20)
    assert ledger.current(turn.satellite) is None
    assert ledger.records[turn.turn_id].closed_by == "playback_end"

    now = followup_time
    followup = ledger.open_voice(turn.satellite)
    assert followup.parent_turn_id == (turn.turn_id if has_parent else None)


@pytest.mark.parametrize("boundary_source", ["server", "local", "earlier_server"])
@pytest.mark.parametrize("followup_time, has_parent", [(13.999, True), (14.0, False)])
async def test_late_reply_boundary_completes_buffered_pair_once(
    ledger, monkeypatch, boundary_source, followup_time, has_parent
):
    now = 0.0
    ledger.clock = lambda: now
    turn = ledger.open_voice("satellite-a")
    assert await ledger.connect(turn)
    record = ledger.records[turn.turn_id]
    if boundary_source == "earlier_server":
        observe(ledger, turn, "stt_final", 25, source="server")
    now = 1.0
    observe(ledger, turn, "playback_start", 20)
    now = 2.0
    observe(ledger, turn, "playback_end", 30)
    assert ledger.current(turn.satellite) == turn

    now = 4.0
    if boundary_source == "local":
        monkeypatch.setattr(
            "custom_components.assist_live.ledger.time.time_ns", lambda: 10
        )
        ledger.mark(turn.turn_id, "stt_final_received")
    else:
        observe(ledger, turn, "stt_final", 10, source="server")
    assert record.closed == 4.0
    assert record.closed_by == "playback_end"
    assert ledger.current(turn.satellite) is None

    now = 5.0
    observe(ledger, turn, "stt_final", 9, source="server")
    assert record.closed == 4.0
    now = followup_time
    followup = ledger.open_voice(turn.satellite)
    assert followup.parent_turn_id == (turn.turn_id if has_parent else None)


@pytest.mark.parametrize("boundary_source", ["server", "local"])
def test_reply_boundary_at_turn_limit_does_not_close_on_playback(
    ledger, monkeypatch, boundary_source
):
    now = 0.0
    ledger.clock = lambda: now
    turn = ledger.open_voice("satellite-a")
    record = ledger.records[turn.turn_id]
    now = 1.0
    observe(ledger, turn, "playback_start", 20)
    observe(ledger, turn, "playback_end", 30)
    now = 120.0
    if boundary_source == "local":
        monkeypatch.setattr(
            "custom_components.assist_live.ledger.time.time_ns", lambda: 10
        )
        ledger.mark(turn.turn_id, "stt_final_received")
    else:
        observe(ledger, turn, "stt_final", 10, source="server")
    assert ledger.current(turn.satellite) is None
    assert record.closed_by == "turn_limit"


@pytest.mark.parametrize("start", [None, 5])
def test_unmatched_or_early_playback_end_does_not_close(ledger, start):
    now = 0.0
    ledger.clock = lambda: now
    turn = ledger.open_voice("satellite-a")
    record = ledger.records[turn.turn_id]
    observe(ledger, turn, "stt_final", 10, source="server")
    observe(ledger, turn, "playback_end", 30)
    if start is not None:
        observe(ledger, turn, "playback_start", start)
        assert ledger.current(turn.satellite) == turn
        observe(ledger, turn, "playback_start", 40)
    assert ledger.current(turn.satellite) == turn

    now = 120.0
    assert ledger.current(turn.satellite) is None
    assert record.closed_by == "turn_limit"


@pytest.mark.parametrize(
    "order",
    list(permutations((2, 8, 20, 30))),
    ids=lambda order: "-".join(map(str, order)),
)
async def test_interleaved_early_and_reply_playback_closes_once(ledger, order):
    now = 0.0
    ledger.clock = lambda: now
    turn = ledger.open_voice("satellite-a")
    assert await ledger.connect(turn)
    record = ledger.records[turn.turn_id]
    observe(ledger, turn, "stt_final", 10, source="server")

    pair_received_at = max(order.index(20), order.index(30)) + 1
    for now, timestamp in enumerate(order, 1):
        stage = "playback_start" if timestamp in (2, 20) else "playback_end"
        observe(ledger, turn, stage, timestamp)
        if now < pair_received_at:
            assert ledger.current(turn.satellite) == turn
            assert record.closed is None
        else:
            assert ledger.current(turn.satellite) is None
            assert record.closed == pair_received_at
            assert record.closed_by == "playback_end"

    now = pair_received_at + 9.999
    assert ledger.open_voice(turn.satellite).parent_turn_id == turn.turn_id


@pytest.mark.parametrize("order", [(2, 8), (8, 2)])
def test_early_only_playback_does_not_close_in_either_order(ledger, order):
    turn = ledger.open_voice("satellite-a")
    observe(ledger, turn, "stt_final", 10, source="server")
    for timestamp in order:
        stage = "playback_start" if timestamp == 2 else "playback_end"
        observe(ledger, turn, stage, timestamp)
        assert ledger.current(turn.satellite) == turn


def test_tts_failure_is_not_reply_boundary(ledger):
    ledger.clock = lambda: 0.0
    turn = ledger.open_voice("satellite-a")
    observe(ledger, turn, "tts_failed", 10, source="server")
    observe(ledger, turn, "playback_start", 20)
    observe(ledger, turn, "playback_end", 30)
    assert ledger.current(turn.satellite) == turn


def test_playback_start_tied_with_reply_boundary_does_not_close(ledger):
    ledger.clock = lambda: 0.0
    turn = ledger.open_voice("satellite-a")
    observe(ledger, turn, "stt_final", 10, source="server")
    observe(ledger, turn, "playback_start", 10)
    observe(ledger, turn, "playback_end", 30)
    assert ledger.current(turn.satellite) == turn


async def test_playback_end_tied_with_start_closes(ledger):
    ledger.clock = lambda: 0.0
    turn = ledger.open_voice("satellite-a")
    assert await ledger.connect(turn)
    observe(ledger, turn, "stt_final", 10, source="server")
    observe(ledger, turn, "playback_start", 20)
    observe(ledger, turn, "playback_end", 20)
    assert ledger.current(turn.satellite) is None
    assert ledger.open_voice(turn.satellite).parent_turn_id == turn.turn_id


def test_post_boundary_end_cannot_close_a_later_start(ledger):
    now = 0.0
    ledger.clock = lambda: now
    turn = ledger.open_voice("satellite-a")
    record = ledger.records[turn.turn_id]
    observe(ledger, turn, "stt_final", 10, source="server")
    observe(ledger, turn, "playback_end", 30)
    observe(ledger, turn, "playback_start", 40)
    assert ledger.current(turn.satellite) == turn
    now = 1.0
    observe(ledger, turn, "playback_end", 50)
    assert ledger.current(turn.satellite) is None
    assert record.closed == 1.0

    now = 2.0
    observe(ledger, turn, "playback_start", 20)
    assert record.closed == 1.0


def test_pending_playback_markers_keep_latest_eight_by_event_time(ledger):
    turn = ledger.open_voice("satellite-a")
    record = ledger.records[turn.turn_id]
    for timestamp in (9, 7, 3, 6, 4, 10, 5, 8, 2, 1):
        observe(ledger, turn, "playback_start", timestamp)
        observe(ledger, turn, "playback_end", timestamp + 10)

    assert set(record.playback_starts) == set(range(3, 11))
    assert set(record.playback_ends) == set(range(13, 21))


async def test_announcement_playback_end_can_close_without_stt_or_start(ledger):
    turn = ledger.open_tts("satellite-a")
    assert turn.turn_type == "tts_only"
    assert await ledger.connect(turn)
    observe(ledger, turn, "playback_end", 10)
    assert ledger.current(turn.satellite) is None
    followup = ledger.open_voice(turn.satellite)
    assert followup.turn_type == "voice"
    assert followup.parent_turn_id == turn.turn_id


async def test_voice_overlap_announcement_followup_and_idle(ledger, reply_playback):
    a = ledger.open_voice("satellite-a")
    b = ledger.open_voice("satellite-b")
    assert UUID(a.turn_id).version == 7
    assert a.conversation_id is None
    assert await ledger.connect(a)
    ledger.satellite_state("satellite-a", "idle")
    assert ledger.current("satellite-a") == a
    ledger.device_event("satellite-a", b.turn_id, "playback_end")
    assert ledger.current("satellite-b") == b
    assert ledger.current("satellite-a") == a
    ledger.device_event("satellite-b", b.turn_id, "wake_detected")
    observe(ledger, a, "stt_final", 10, source="server")
    reply_playback(ledger, a, "stt_final")
    assert ledger.current("satellite-a") is None
    assert ledger.current("satellite-b") == b
    followup = ledger.open_voice("satellite-a")
    assert followup.parent_turn_id == a.turn_id
    announcement = ledger.open_tts("satellite-a")
    assert announcement.turn_type == "tts_only"
    assert ledger.records[followup.turn_id].status == "incomplete"
    voice = ledger.open_voice("satellite-a")
    ledger.mark(voice.turn_id, "stt_final")
    assert ledger.open_tts("satellite-a") == voice
    ledger.open_voice("satellite-a")
    assert ledger.records[voice.turn_id].status == "incomplete"


def test_deadline_and_parent_window(client):
    from custom_components.assist_live.ledger import TurnLedger

    now = [0.0]
    ledger = TurnLedger(client, clock=lambda: now[0])
    first = ledger.open_voice("satellite-a")
    record = ledger.records[first.turn_id]
    now[0] = 119.999
    assert ledger.current("satellite-a") == first
    now[0] = 120
    assert ledger.current("satellite-a") is None
    assert record.status == "incomplete"
    assert record.closed == 0.0
    now[0] = 131
    assert ledger.open_voice("satellite-a").parent_turn_id is None


async def test_connect_timeout_and_restart(ledger, client):
    from custom_components.assist_live.ledger import TurnLedger

    turn = ledger.open_voice("satellite-a")
    assert await ledger.connect(turn)
    client.open_turn.assert_awaited_once_with(turn)
    saved = ledger.snapshot()
    restarted = TurnLedger(client)
    await restarted.restore(saved)
    assert restarted.current("satellite-a") is None
    event = client.event.call_args.args[0]
    assert event.turn_id == turn.turn_id
    assert event.stage == "turn_superseded"
    assert event.data == {"reason": "restart"}


async def test_maintenance_drops_stale_open_and_retries_current_open(
    ledger, client, drain_timing_events, reply_playback
):
    client.open_turn.side_effect = [OSError(), None, OSError(), None, None]
    old = ledger.open_voice("satellite-a")
    assert not await ledger.connect(old)
    ledger.mark(old.turn_id, "stt_final_received")
    current = ledger.open_voice("satellite-a")
    assert await ledger.connect(current)
    other = ledger.open_voice("satellite-b")
    assert not await ledger.connect(other)

    ledger.schedule_events(retry=True)
    await drain_timing_events(ledger)
    assert [call.args[0] for call in client.open_turn.await_args_list] == [
        old,
        current,
        other,
        other,
    ], "maintenance sent a stale open"
    assert ledger.failures["stale_turn_open"] == 1
    assert ledger.turn_opens_dropped == 1
    client.event.assert_not_awaited()
    observe(ledger, current, "stt_final", 10, source="server")
    reply_playback(ledger, current, "stt_final")
    assert ledger.open_voice("satellite-a").parent_turn_id == current.turn_id


async def test_connection_deadline(ledger, client, monkeypatch):
    import asyncio

    deadlines = []
    real_timeout = asyncio.timeout

    def timeout(seconds):
        deadlines.append(seconds)
        return real_timeout(0)

    monkeypatch.setattr("custom_components.assist_live.ledger.asyncio.timeout", timeout)

    async def blocked(_):
        await asyncio.Event().wait()

    client.open_turn.side_effect = blocked
    assert not await ledger.connect(ledger.open_voice("satellite-a"))
    assert deadlines == [10]


async def test_ten_thousand_turn_cache_is_bounded(client, reply_playback):
    import asyncio

    from custom_components.assist_live.ledger import TurnLedger

    now = [0.0]
    ledger = TurnLedger(client, clock=lambda: now[0])
    for index in range(10000):
        if index % 50 == 0:
            await asyncio.sleep(0)
        turn = ledger.open_voice("satellite-a")
        assert await ledger.connect(turn)
        observe(ledger, turn, "stt_final", 10, source="server")
        reply_playback(ledger, turn, "stt_final")
        now[0] += 0.0001
    ledger.prune()
    assert len(ledger.records) <= 128
    assert len(ledger._connected) <= 128
    assert ledger._connected <= ledger.records.keys()
    now[0] += 10
    ledger.prune()
    assert ledger.records == {}
    assert not ledger._connected
    assert not ledger._previous
    ledger.mark(turn.turn_id, "tts_first_byte")
    assert not ledger._pending


async def test_closed_record_retention_covers_parent_window(client, reply_playback):
    from custom_components.assist_live.ledger import TurnLedger

    now = [0.0]
    ledger = TurnLedger(client, clock=lambda: now[0])
    first = ledger.open_voice("satellite-a")
    assert await ledger.connect(first)
    observe(ledger, first, "stt_final", 10, source="server")
    reply_playback(ledger, first, "stt_final")
    now[0] = 9.999
    ledger.prune()
    assert first.turn_id in ledger.records
    assert ledger.open_voice("satellite-a").parent_turn_id == first.turn_id
    now[0] = 10
    ledger.prune()
    assert first.turn_id not in ledger.records


async def test_cache_pressure_preserves_other_satellite_parent(ledger, reply_playback):
    first = ledger.open_voice("satellite-b")
    assert await ledger.connect(first)
    observe(ledger, first, "stt_final", 10, source="server")
    reply_playback(ledger, first, "stt_final")
    for _ in range(1000):
        turn = ledger.open_voice("satellite-a")
        observe(ledger, turn, "stt_final", 10, source="server")
        reply_playback(ledger, turn, "stt_final")
    assert len(ledger.records) <= 128
    assert ledger.open_voice("satellite-b").parent_turn_id == first.turn_id


def test_device_end_decision_keeps_source(ledger):
    turn = ledger.open_voice("satellite-a")
    ledger.observe(
        {
            "turn_id": turn.turn_id,
            "satellite": "satellite-a",
            "stage": "end_decision",
            "source": "device",
            "t_utc_ns": 1,
            "quality": "measured",
        }
    )
    assert (
        ledger.records[turn.turn_id].timings["end_decision"]["decision_source"]
        == "device"
    )
