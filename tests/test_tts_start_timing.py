import asyncio
import logging
from contextlib import aclosing

import pytest
from assist_live_client.models import TTSAudio, TTSFormat
from homeassistant.components.tts import TTSAudioRequest, TTSAudioResponse
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_tts_early_start import HeldServer
from test_tts_forward import Fallback, entity, text
from test_tts_stream import capable

from custom_components.assist_live import Runtime
from custom_components.assist_live.turn_storage import turn_store_lock

LOGGER = "custom_components.assist_live.tts_timing"


def warnings(caplog):
    return [
        row.getMessage()
        for row in caplog.records
        if row.name == LOGGER and row.levelno == logging.WARNING
    ]


@pytest.mark.parametrize("write_error", [False, True])
async def test_tts_lock_timing_does_not_log_under_store_lock(
    hass, client, caplog, write_error
):
    entry = MockConfigEntry(
        domain="assist_live",
        data={"satellites": {}, "url": "https://server.example"}
        if write_error
        else {"satellites": {}},
    )
    runtime = Runtime(hass, entry, client)
    now = 0.0
    runtime.clock = runtime.ledger.clock = lambda: now
    held = []

    async def fail_save(data):
        nonlocal now
        now += 2.5
        raise OSError("synthetic store failure")

    if write_error:
        runtime.store.async_save = fail_save

    class ObserveLock(logging.Handler):
        def emit(self, record):
            if "stage=turn_store_lock_wait " in record.getMessage():
                held.append(turn_store_lock(hass, entry.entry_id).locked())

    logger = logging.getLogger(LOGGER)
    observer = ObserveLock()
    logger.addHandler(observer)
    try:
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            forward = entity(client, runtime.ledger, Fallback())
            request = TTSAudioRequest("en", {}, text())
            if write_error:
                with pytest.raises(OSError, match="synthetic store failure"):
                    await forward.async_stream_tts_audio(request)
            else:
                response = await forward.async_stream_tts_audio(request)
                assert [chunk async for chunk in response.data_gen] == [b"fallback"]
    finally:
        logger.removeHandler(observer)
    assert held == [False]
    if write_error:
        logs = warnings(caplog)
        assert len(logs) == 1
        assert "stage=start_error elapsed_ms=2500" in logs[0]
        assert "store_save_ms=2500" in logs[0]
        assert " turn_store_lock_wait_ms=0" in logs[0]
        assert "synthetic store failure" not in caplog.text


async def test_tts_lock_timing_does_not_attribute_child_runtime(hass, client, caplog):
    first = Runtime(
        hass, MockConfigEntry(domain="assist_live", data={"satellites": {}}), client
    )
    second = Runtime(
        hass, MockConfigEntry(domain="assist_live", data={"satellites": {}}), client
    )
    release = asyncio.Event()
    tasks = []

    async def unrelated_save():
        await release.wait()
        await second._save()

    async def save(**kwargs):
        tasks.append(asyncio.create_task(unrelated_save()))
        await first._save(**kwargs)

    first.ledger.save = save
    forward = entity(client, first.ledger, Fallback())
    try:
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            response = await forward.async_stream_tts_audio(
                TTSAudioRequest("en", {}, text())
            )
            assert [chunk async for chunk in response.data_gen] == [b"fallback"]
    finally:
        release.set()
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            await asyncio.gather(*tasks)

    turn_id = first.ledger.current("satellite-a").turn_id
    lock_records = [
        row.getMessage()
        for row in caplog.records
        if row.name == LOGGER and "stage=turn_store_lock_wait " in row.getMessage()
    ]
    assert len(lock_records) == 1
    assert f"turn_id={turn_id} " in lock_records[0]


@pytest.mark.parametrize(
    ("save_delay", "open_delay", "audio_delay", "slow_step", "checkpoint"),
    [
        (2.5, 0, 0, "store_save", "first_text"),
        (0, 2.5, 0, "open_post", "first_text"),
        (0, 0, 2.5, "first_server_audio", "stream_return"),
        (0, 0, 0, None, None),
        (2, 0, 0, None, None),
    ],
)
async def test_tts_start_timing(
    client, ledger, caplog, save_delay, open_delay, audio_delay, slow_step, checkpoint
):
    capable(client)
    now = 0.0
    saves = 0
    ledger.clock = lambda: now

    async def save(*, lock_wait=None):
        nonlocal now, saves
        saves += 1
        if saves == 1:
            now += save_delay

    async def open_turn(turn):
        nonlocal now
        now += open_delay

    async def synth(turn_id, parts, voice, *, text_positions=False):
        nonlocal now
        assert await anext(parts) == "First sentence. "
        yield TTSFormat("pcm_s16le", 16000, 1, 2)
        now += audio_delay
        yield TTSAudio(b"\x01\x00")

    ledger.save = save
    client.open_turn.side_effect = open_turn
    client.tts_stream = synth
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        response = await entity(client, ledger, Fallback()).async_stream_tts_audio(
            TTSAudioRequest("en", {"voice": "test-voice"}, text())
        )
        assert [chunk async for chunk in response.data_gen][-1] == b"\x01\x00"

    logs = warnings(caplog)
    if slow_step is not None:
        assert len(logs) == 1
        assert f"{slow_step}_ms=2500" in logs[0]
        assert f"stage={checkpoint} elapsed_ms=2500" in logs[0]
    else:
        assert not logs
    turn = ledger.current("satellite-a")
    timing = [row.getMessage() for row in caplog.records if row.name == LOGGER]
    for stage in (
        "store_save",
        "health",
        "connect_save",
        "open_post",
        "connect",
        "first_text",
        "server_format",
        "first_server_audio",
        "stream_return",
    ):
        assert any(f"stage={stage} elapsed_ms=" in line for line in timing)
    assert all(
        f"turn_id={turn.turn_id} satellite=satellite 1" in line for line in timing
    )
    assert not any(
        value in line
        for value in ("satellite-a", "test-voice", "First sentence.")
        for line in timing
    )


@pytest.mark.parametrize("step", ["store_save", "connect_save"])
async def test_tts_start_timing_includes_store_lock_wait(hass, client, caplog, step):
    entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
    runtime = Runtime(hass, entry, client)
    now = 0.0
    runtime.clock = runtime.ledger.clock = lambda: now
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    ready, proceed, saving = asyncio.Event(), asyncio.Event(), asyncio.Event()
    saves = 0

    async def save(*, lock_wait=None):
        nonlocal saves
        saves += 1
        if saves == (1 if step == "store_save" else 2):
            ready.set()
            await proceed.wait()
            saving.set()
        await runtime._save(lock_wait=lock_wait)

    async def synth(turn_id, parts, voice, *, text_positions=False):
        assert await anext(parts) == "First sentence. "
        yield TTSFormat("pcm_s16le", 16000, 1, 2)
        yield TTSAudio(b"\x01\x00")

    if step == "connect_save":
        capable(client)
        client.tts_stream = synth

    runtime.ledger.save = save
    forward = entity(client, runtime.ledger, Fallback())
    task = asyncio.create_task(
        forward.async_stream_tts_audio(TTSAudioRequest("en", {}, text()))
    )
    await ready.wait()
    async with turn_store_lock(hass, entry.entry_id):
        proceed.set()
        await saving.wait()
        now += 2.5
    response = await task
    assert [chunk async for chunk in response.data_gen][-1] == (
        b"fallback" if step == "store_save" else b"\x01\x00"
    )
    logs = warnings(caplog)
    assert len(logs) == 1
    assert f"{step}_ms=2500" in logs[0]
    lock_stage = "turn_store_lock_wait"
    if step == "connect_save":
        lock_stage = f"connect_{lock_stage}"
    else:
        assert "fallback_start_ms=2500" in logs[0]
        assert "stage=fallback_start elapsed_ms=2500" in caplog.text
    assert f" {lock_stage}_ms=2500" in logs[0]
    assert f"stage={lock_stage} elapsed_ms=2500 step_ms=2500" in caplog.text


async def test_tts_start_timing_warns_for_text_after_stream_return(
    client, ledger, caplog
):
    now = 0.0
    ledger.clock = lambda: now
    release = asyncio.Event()

    async def delayed_text():
        await release.wait()
        yield "Synthetic reply."

    class StreamingFallback(Fallback):
        async def async_stream_tts_audio(self, request):
            async def output():
                async for part in request.message_gen:
                    yield part.encode()

            return TTSAudioResponse("wav", output())

    response = await entity(client, ledger, StreamingFallback()).async_stream_tts_audio(
        TTSAudioRequest("en", {}, delayed_text())
    )
    assert not warnings(caplog)
    now += 2.5
    release.set()
    assert [chunk async for chunk in response.data_gen] == [b"Synthetic reply."]
    logs = warnings(caplog)
    assert len(logs) == 1
    assert "stage=first_text elapsed_ms=2500" in logs[0]
    assert "stream_return_ms=0" in logs[0]


async def test_tts_start_timing_distinguishes_connect_save_and_concurrent_open(
    client, ledger, caplog
):
    capable(client)
    now = 0.0
    ledger.clock = lambda: now
    opening, release, connecting = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def open_turn(turn):
        opening.set()
        await release.wait()

    saves = 0

    async def save(*, lock_wait=None):
        nonlocal now, saves
        saves += 1
        if saves == 2:
            now += 0.5
            connecting.set()

    async def synth(turn_id, parts, voice, *, text_positions=False):
        assert await anext(parts) == "First sentence. "
        yield TTSFormat("pcm_s16le", 16000, 1, 2)
        yield TTSAudio(b"\x01\x00")

    client.open_turn.side_effect = open_turn
    client.tts_stream = synth
    turn = ledger.open_voice("satellite-a")
    ledger.mark(turn.turn_id, "stt_final")
    other_open = asyncio.create_task(ledger.connect(turn))
    await opening.wait()

    ledger.save = save
    forward = entity(client, ledger, Fallback())
    reply = asyncio.create_task(
        forward.async_stream_tts_audio(TTSAudioRequest("en", {}, text()))
    )
    await connecting.wait()
    now += 2.0
    release.set()
    assert await other_open
    response = await reply
    assert [chunk async for chunk in response.data_gen][-1] == b"\x01\x00"
    client.open_turn.assert_awaited_once_with(turn)
    logs = warnings(caplog)
    assert len(logs) == 1
    assert "connect_ms=2500" in logs[0]
    assert "connect_save_ms=500" in logs[0]
    assert "concurrent_open_wait_ms=2000" in logs[0]
    assert "open_post_ms=-" in logs[0]


async def test_early_silence_and_server_audio_timing_exclude_reader_delay(
    client, ledger, caplog, monkeypatch
):
    monkeypatch.setattr("custom_components.assist_live.tts.EARLY_START_DELAY", 0)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    server = HeldServer(client)
    now = 0.0
    ledger.clock = lambda: now
    forward = entity(client, ledger, Fallback())
    response = await forward.async_stream_tts_audio(TTSAudioRequest("en", {}, text()))
    async with aclosing(response.data_gen) as output:
        assert "stage=early_silence elapsed_ms=0" in caplog.text
        await server.waiting.wait()
        now = 1.1
        server.release.set()
        await asyncio.shield(server.step)
        now = 9.0
        assert [chunk async for chunk in output][-1] == b"\x01\x00\xff\xff"

    audio_records = [
        row.getMessage()
        for row in caplog.records
        if row.name == LOGGER and "stage=first_server_audio " in row.getMessage()
    ]
    assert len(audio_records) == 1
    assert "elapsed_ms=1100" in audio_records[0]
    assert not warnings(caplog)


async def test_slow_tts_start_warns_on_superseded_turn(client, ledger, caplog):
    capable(client)
    now = 0.0
    ledger.clock = lambda: now

    async def open_turn(turn):
        nonlocal now
        now += 2.5
        ledger.open_voice(turn.satellite)

    client.open_turn.side_effect = open_turn
    forward = entity(client, ledger, Fallback())
    with pytest.raises(HomeAssistantError) as failure:
        await forward.async_stream_tts_audio(TTSAudioRequest("en", {}, text()))
    assert failure.value.translation_key == "tts_turn_superseded"
    logs = warnings(caplog)
    assert len(logs) == 1
    assert "stage=turn_superseded elapsed_ms=2500" in logs[0]
    assert "open_post_ms=2500" in logs[0]
    original = client.open_turn.await_args.args[0]
    assert f"turn_id={original.turn_id} " in logs[0]


async def test_slow_fallbacks_on_one_voice_turn_warn_once(client, ledger, caplog):
    now = 0.0
    ledger.clock = lambda: now

    async def save(*, lock_wait=None):
        nonlocal now
        now += 2.5

    ledger.save = save
    turn = ledger.open_voice("satellite-a")
    ledger.mark(turn.turn_id, "stt_final")
    forward = entity(client, ledger, Fallback())
    for _ in range(2):
        response = await forward.async_stream_tts_audio(
            TTSAudioRequest("en", {}, text())
        )
        assert [chunk async for chunk in response.data_gen] == [b"fallback"]
    assert ledger.current("satellite-a") == turn
    logs = warnings(caplog)
    assert len(logs) == 1
    assert f"turn_id={turn.turn_id} " in logs[0]
    assert "fallback_start_ms=2500" in logs[0]


async def test_slow_tts_start_warns_when_fallback_fails(client, ledger, caplog):
    now = 0.0
    ledger.clock = lambda: now

    class FailedFallback(Fallback):
        async def async_stream_tts_audio(self, request):
            nonlocal now
            assert await anext(request.message_gen) == "First sentence. "
            now += 2.5
            raise OSError("synthetic fallback failure")

    forward = entity(client, ledger, FailedFallback())
    with pytest.raises(OSError, match="synthetic fallback failure"):
        await forward.async_stream_tts_audio(TTSAudioRequest("en", {}, text()))
    logs = warnings(caplog)
    assert len(logs) == 1
    assert "stage=start_error elapsed_ms=2500" in logs[0]
    assert "fallback_start_ms=0" in logs[0]
    assert "first_text_ms=0" in logs[0]
    assert "stream_return_ms=-" in logs[0]
    assert "synthetic fallback failure" not in caplog.text
