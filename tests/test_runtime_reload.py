import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntryState,
    ConfigEntryStore,
)
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_pipeline_contract import pipeline_hass  # noqa: F401

VOICE_MAC = (dr.CONNECTION_NETWORK_MAC, "02:00:00:00:00:01")


@pytest.fixture
async def runtime_entry(
    pipeline_hass,  # noqa: F811
    client,
    enable_custom_integrations,
    request,
):
    hass = pipeline_hass
    satellite = getattr(request, "param", "satellite-a")

    async def events(*args, **kwargs):
        await asyncio.Event().wait()
        yield

    client.events = events
    voice_entry = MockConfigEntry(domain="esphome")
    voice_entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    linked = devices.async_get_or_create(
        config_entry_id=voice_entry.entry_id,
        connections={VOICE_MAC},
        name="Voice satellite",
        manufacturer="Test manufacturer",
    )
    entry = MockConfigEntry(
        domain="assist_live",
        title="assist-live",
        data={
            "url": "https://server.example",
            "token": "test-only",
            "fallback_stt": "stt.contract_stt",
            "fallback_tts": "tts.contract_tts",
            "satellites": {linked.id: satellite, "absent-device": "satellite-b"},
            "pipeline_selects": {},
        },
    )
    entry.add_to_hass(hass)
    old_device = devices.async_get_or_create(
        config_entry_id=entry.entry_id, connections={VOICE_MAC}
    )
    old_fallback = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("assist_live", "absent-device")},
        name="satellite-b",
    )
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "assist_satellite",
        "esphome",
        "synthetic-voice",
        config_entry=voice_entry,
        device_id=linked.id,
        suggested_object_id="synthetic_voice",
    )
    old_ids = {
        f"satellite-{key}_{suffix}": registry.async_get_or_create(
            domain,
            "assist_live",
            f"{name}_{suffix}",
            config_entry=entry,
            device_id=device.id,
            suggested_object_id=f"assist_live_satellite_{key}{object_suffix}",
        ).entity_id
        for key, device, name in (
            ("a", old_device, satellite),
            ("b", old_fallback, "satellite-b"),
        )
        for domain, suffix, object_suffix in (
            ("stt", "stt", ""),
            ("tts", "tts", ""),
            ("sensor", "last_turn_latency", "_last_turn_latency"),
        )
    }
    with patch("custom_components.assist_live.AssistLiveClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        try:
            yield hass, entry, linked, old_ids
        finally:
            if entry.state is ConfigEntryState.LOADED:
                assert await hass.config_entries.async_unload(entry.entry_id)


async def test_latency_sensor_reports_server_outage_but_speech_fallbacks_stay_available(
    runtime_entry, client
):
    from assist_live_client.models import HealthCapabilities

    hass, entry, _, old_ids = runtime_entry
    await hass.async_block_till_done()
    runtime = entry.runtime_data
    now = 0.0
    runtime.clock = lambda: now
    runtime._health_due = 5.0
    latency = old_ids["satellite-a_last_turn_latency"]

    def assert_states(expected_latency):
        assert hass.states.get(latency).state == expected_latency
        for suffix in ("stt", "tts"):
            assert (
                hass.states.get(old_ids[f"satellite-a_{suffix}"]).state
                != STATE_UNAVAILABLE
            )

    assert_states(STATE_UNAVAILABLE)
    now += 5
    client.health_capabilities.return_value = HealthCapabilities(True, True, True)
    await runtime.refresh_health()
    assert_states(STATE_UNKNOWN)
    now += 30
    client.health_capabilities.side_effect = OSError
    await runtime.refresh_health()
    assert_states(STATE_UNAVAILABLE)


async def test_final_turn_store_fault_keeps_options_reload_working(
    runtime_entry, caplog
):
    hass, entry, linked, old_ids = runtime_entry
    prior = entry.runtime_data
    await hass.async_block_till_done()
    prior.cursors["satellite-a"] = 42
    write = Store._async_write_data
    attempts = []

    async def fail_turn_saves(store, data):
        if store.key == prior.store.key:
            attempts.append(data)
            raise WriteError("synthetic turn store fault")
        await write(store, data)

    with patch.object(Store, "_async_write_data", fail_turn_saves):
        hass.config_entries.async_update_entry(
            entry, options={"fallback_stt": "stt.alternate_stt"}
        )
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        runtime = entry.runtime_data
        assert runtime is not prior
        assert runtime.stt[linked.id].fallback_entity_id == "stt.alternate_stt"
        assert runtime.stt[linked.id].entity_id == old_ids["satellite-a_stt"]
        assert runtime.cursors == {"satellite-a": 42}
        assert len(attempts) >= 2
        assert "Final turn store save failed" in caplog.text

    runtime._store_retry_due = 0
    runtime.cursors["satellite-a"] = 50
    await runtime._maintenance(None)
    saved = await runtime.store.async_load()
    assert saved["cursors"] == {"satellite-a": 50}
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data is not runtime
    assert entry.runtime_data.cursors == {"satellite-a": 50}


@pytest.mark.parametrize(
    ("runtime_entry", "link_available"),
    [("satellite-a", True), ("0-satellite", True), ("satellite-a", False)],
    indirect=["runtime_entry"],
)
async def test_before_fault_trial_uses_matching_diagnostics_during_outage(
    runtime_entry, link_available, client, tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from assist_live_client.models import HealthCapabilities
    from homeassistant.components.stt import SpeechResult
    from homeassistant.components.stt import SpeechResultState as ResultState
    from test_stt_forward import Fallback, audio, metadata

    from custom_components.assist_live import ledger
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )
    from tests.test_fault_hardware import arguments, cancel_fakes, hardware_module
    from tools import fault_runner

    hass, entry, linked, old_ids = runtime_entry
    runtime = entry.runtime_data
    satellite = entry.data["satellites"][linked.id]
    client.health_capabilities.return_value = HealthCapabilities(True, True, True)
    runtime._health_due = 0
    await runtime.refresh_health()
    latency = old_ids["satellite-a_last_turn_latency"]
    assert hass.states.get(latency).state == STATE_UNKNOWN
    start_ns = 1_767_225_600_000_000_000
    now_ns = start_ns - 1
    monkeypatch.setattr(ledger, "time", SimpleNamespace(time_ns=lambda: now_ns))
    previous = runtime.ledger.open_voice(satellite)
    state = cancel_fakes(tmp_path, monkeypatch)
    state["trial_finished"] = True
    state["latency_unique_id"] = er.async_get(hass).async_get(latency).unique_id
    state["latency_device_id"] = linked.id if link_available else None
    state["pipeline_event_time"] = lambda stage: (
        "2026-01-01T00:00:00+00:00"
        if stage == "run-start"
        else "2026-01-01T00:00:02+00:00"
    )

    def latency_state():
        current = hass.states.get(latency)
        return {"state": current.state, "attributes": dict(current.attributes)}

    state["latency_state"] = latency_state

    snapshots = []

    async def snapshot(*args):
        archived = (tmp_path / "archived.wav").exists()
        snapshots.append((state["server_running"], archived))
        data = await async_get_config_entry_diagnostics(hass, entry)
        if archived:
            data["fallback_reasons"]["health_error"] += 1
        return data

    monkeypatch.setattr(fault_runner, "fallback_snapshot", snapshot)
    launch = asyncio.create_subprocess_exec

    class Server(state["server"]):
        async def stop(self):
            await super().stop()
            client.health_capabilities.side_effect = OSError
            runtime._health_due = 0
            await runtime.refresh_health()

    async def playback(*args, **kwargs):
        nonlocal now_ns
        now_ns = start_ns + 1_000_000_000
        assert not state["server_running"]
        assert hass.states.get(latency).state == STATE_UNAVAILABLE
        runtime.ledger.open_voice("satellite-b")
        fallback = Fallback()
        fallback.async_process_audio_stream = AsyncMock(
            return_value=SpeechResult("test transcript", ResultState.SUCCESS)
        )
        with patch(
            "homeassistant.components.stt.async_get_speech_to_text_entity",
            return_value=fallback,
        ):
            result = await runtime.stt[linked.id].async_process_audio_stream(
                metadata(), audio([bytes(320)])
            )
        assert result.text == "test transcript"
        assert hass.states.get(latency).state == STATE_UNAVAILABLE
        assert "turn_id" not in hass.states.get(latency).attributes
        state["gets"] = 1
        return await launch(*args, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", playback)
    hardware = hardware_module().Hardware(arguments(tmp_path))
    hardware.device_id = "physical"
    hardware.mute_entity = "switch.mute"
    row = await hardware.trial(
        None,
        state["token"],
        "source",
        state["label"],
        state["pcm"],
        "before",
        Server(),
        stop_latency_seconds=0.1,
        stop_margin_seconds=0.02,
        sensor="sensor.turn",
    )
    turn = runtime.ledger.latest[satellite].turn
    assert turn.turn_id != previous.turn_id
    if not link_available:
        record = next(
            item for item in row["fallback_turns"] if item["turn_id"] == turn.turn_id
        )
        assert record["satellite"] == "satellite 1"
        assert row["turn_id"] is None
        assert (
            "ValueError: unique hardware turn ID unavailable" in row["failure_messages"]
        )
        return
    assert row["turn_id"] == turn.turn_id, row["failure_messages"]
    assert row["turn_id_source"] == "diagnostics"
    assert row["turn_audio"]["turn_id"] == turn.turn_id
    assert row["failure_cause"] == "health_error"
    assert snapshots == [(True, False), (False, False), (False, True)]
    assert row["fallback_reasons_after"]["health_error"] == 2


@pytest.mark.parametrize(
    ("url", "same_endpoint"),
    [("https://new.example", False), ("https://SERVER.example:443", True)],
)
async def test_reconfigure_reloads_a_loaded_entry_without_replacing_entities(
    runtime_entry, client, caplog, url, same_endpoint
):
    hass, entry, linked, old_ids = runtime_entry
    old_runtime = entry.runtime_data
    await hass.async_block_till_done()
    old_runtime.cursors["satellite-a"] = 42
    turn = old_runtime.ledger.open_voice("satellite-a")
    await old_runtime._save()
    if not same_endpoint:
        await old_runtime.store.async_save(
            {
                "version": 1,
                "turns": [{"turn_id": turn.turn_id, "satellite": "satellite-a"}],
                "cursors": {"satellite-a": 42},
            }
        )
    subscriptions = {}

    async def events(satellite, *, after_event_id):
        subscriptions[satellite] = after_event_id
        if satellite == "satellite-a" and after_event_id == 0:
            yield {
                "event_id": 1,
                "event": {
                    "satellite": satellite,
                    "stage": "wake_detected",
                    "turn_id": None,
                },
            }
        await asyncio.Event().wait()

    client.events = events
    validator = AsyncMock()
    validator.bindings.return_value = [
        {"satellite": "satellite-a"},
        {"satellite": "satellite-b"},
    ]
    with (
        patch(
            "custom_components.assist_live.config_flow.AssistLiveClient",
            return_value=validator,
        ),
        patch(
            "custom_components.assist_live.AssistLiveClient", return_value=client
        ) as create_runtime,
        patch.object(
            hass.config_entries, "async_reload", wraps=hass.config_entries.async_reload
        ) as reload,
    ):
        flows = hass.config_entries.flow
        form = await flows.async_init(
            "assist_live",
            context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await flows.async_configure(form["flow_id"], {"url": url})
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
    create_runtime.assert_called_once_with(
        url, "test-only", session=async_get_clientsession(hass)
    )
    reload.assert_awaited_once_with(entry.entry_id)
    assert "should use it for scheduling a reload" not in caplog.text
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is not old_runtime
    assert entry.runtime_data.stt[linked.id].entity_id == old_ids["satellite-a_stt"]
    assert entry.runtime_data.tts[linked.id].entity_id == old_ids["satellite-a_tts"]
    assert all(hass.states.get(entity_id) is not None for entity_id in old_ids.values())
    assert subscriptions == {
        "satellite-a": 42 if same_endpoint else 0,
        "satellite-b": 0,
    }
    assert entry.runtime_data.cursors == {"satellite-a": 42 if same_endpoint else 1}
    assert [
        (call.args[0].turn_id, call.args[0].stage)
        for call in client.event.await_args_list
    ] == ([(turn.turn_id, "turn_superseded")] if same_endpoint else [])
    if not same_endpoint:
        legacy = await Store(hass, 1, old_runtime.store.key).async_load()
        assert legacy["endpoint_generation"] == 0 < entry.data["endpoint_generation"]
        assert legacy["turns"] == [
            {"turn_id": turn.turn_id, "satellite": "satellite-a"}
        ]
        assert legacy["cursors"] == {"satellite-a": 42}
        subscriptions.clear()
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert subscriptions == {"satellite-a": 1, "satellite-b": 0}


@pytest.mark.parametrize("old_writer", [False, True], ids=["bound", "legacy"])
async def test_crash_with_stale_config_does_not_import_another_endpoints_state(
    runtime_entry, client, old_writer
):
    hass, entry, _, _ = runtime_entry
    config_store = hass.config_entries._store
    await config_store.async_save(hass.config_entries._data_to_save())
    runtime = entry.runtime_data
    runtime.cursors["satellite-a"] = 42
    turn_a = runtime.ledger.open_voice("satellite-a")
    await runtime._save()
    validator = AsyncMock()
    validator.bindings.return_value = [
        {"satellite": s} for s in entry.data["satellites"].values()
    ]

    async def reconfigure(url):
        flows = hass.config_entries.flow
        form = await flows.async_init(
            "assist_live",
            context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await flows.async_configure(form["flow_id"], {"url": url})
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()

    with (
        patch(
            "custom_components.assist_live.config_flow.AssistLiveClient",
            return_value=validator,
        ),
        patch("custom_components.assist_live.AssistLiveClient", return_value=client),
        patch.object(config_store, "async_delay_save"),
    ):
        await reconfigure("https://second.example")
        runtime = entry.runtime_data
        runtime.cursors["satellite-a"] = 500
        turn = runtime.ledger.open_voice("satellite-a")
        await runtime._save()
        assert await hass.config_entries.async_unload(entry.entry_id)
        if old_writer:
            await runtime.store.async_save(
                {
                    "version": 1,
                    "turns": [{"turn_id": turn.turn_id, "satellite": "satellite-a"}],
                    "cursors": {"satellite-a": 500},
                    "endpoint_generation": 1,
                }
            )

        disk = await ConfigEntryStore(hass).async_load()
        original = next(
            row["data"] for row in disk["entries"] if row["entry_id"] == entry.entry_id
        )
        assert original["url"] == "https://server.example"
        hass.config_entries.async_update_entry(entry, data=original)
        client.event.reset_mock()
        assert await hass.config_entries.async_setup(entry.entry_id)
        assert entry.runtime_data.cursors == {"satellite-a": 42}
        assert [call.args[0].turn_id for call in client.event.await_args_list] == [
            turn_a.turn_id
        ]
        client.event.reset_mock()
        await reconfigure("https://third.example")

    assert entry.data["endpoint_generation"] == 2
    assert entry.runtime_data.cursors == {}
    assert all(
        call.args[0].turn_id != turn.turn_id for call in client.event.await_args_list
    )


@pytest.mark.parametrize("duplicate_during", ["validation", "store_write"])
async def test_duplicate_reconfigure_preserves_current_turn_store(
    runtime_entry, duplicate_during
):
    hass, entry, _, _ = runtime_entry
    runtime = entry.runtime_data
    runtime.cursors["satellite-a"] = 42
    runtime.ledger.open_voice("satellite-a")
    await runtime._save()
    snapshot = await runtime.store.async_load()
    if duplicate_during == "store_write":
        snapshot = {
            key: value
            for key, value in snapshot.items()
            if key != "endpoint_generation"
        }
        await runtime.store.async_save(snapshot)
    url = "https://second.example"
    duplicate = MockConfigEntry(
        domain="assist_live", data={"url": url, "token": entry.data["token"]}
    )
    validator = AsyncMock()
    validator.bindings.return_value = [
        {"satellite": s} for s in entry.data["satellites"].values()
    ]
    save = Store.async_save

    async def save_with_competing_entry(store, data):
        await save(store, data)
        if (
            duplicate_during == "store_write"
            and store.key == runtime.store.key
            and hass.config_entries.async_get_entry(duplicate.entry_id) is None
        ):
            duplicate.add_to_hass(hass)

    if duplicate_during == "validation":
        validator.close.side_effect = lambda: duplicate.add_to_hass(hass)

    with (
        patch(
            "custom_components.assist_live.config_flow.AssistLiveClient",
            return_value=validator,
        ),
        patch.object(Store, "async_save", save_with_competing_entry),
        patch.object(hass.config_entries, "async_schedule_reload"),
    ):
        flows = hass.config_entries.flow
        form = await flows.async_init(
            "assist_live",
            context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await flows.async_configure(form["flow_id"], {"url": url})

    assert result["reason"] == "already_configured"
    assert entry.data["url"] == "https://server.example"
    assert await Store(hass, 1, runtime.store.key).async_load() == snapshot


@pytest.mark.parametrize("generation", [None, 4, 3], ids=["v1", "match", "mismatch"])
async def test_legacy_turn_store_is_bound_once_on_upgrade(
    runtime_entry, client, generation
):
    hass, entry, _, _ = runtime_entry
    satellite = "satellite-a"
    turn = entry.runtime_data.ledger.open_voice(satellite)
    assert await hass.config_entries.async_unload(entry.entry_id)
    snapshot = {
        "version": 1,
        "turns": [{"turn_id": turn.turn_id, "satellite": satellite}],
        "cursors": {satellite: 42},
    }
    suffix = "turns"
    if generation is not None:
        snapshot["endpoint_generation"] = generation
        suffix = "turns_endpoint"
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, "endpoint_generation": 4, "endpoint_storage": True},
        )
    await Store(hass, 1, f"assist_live.{entry.entry_id}.{suffix}").async_save(snapshot)
    client.event.reset_mock()
    assert await hass.config_entries.async_setup(entry.entry_id)
    restored = generation != 3
    assert entry.runtime_data.cursors == ({satellite: 42} if restored else {})
    assert [
        (call.args[0].turn_id, call.args[0].data.get("reason"))
        for call in client.event.await_args_list
    ] == ([(turn.turn_id, "restart")] if restored else [])
    saved = await entry.runtime_data.store.async_load()
    assert saved["endpoint_generation"] == (0 if generation is None else 4)

    # Change only the URL while the old generation and store remain in place.
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "url": "https://other.example"}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.runtime_data.cursors == {}


async def test_satellite_state_updates_only_its_own_turn(runtime_entry):
    hass, entry, _, _ = runtime_entry
    runtime = entry.runtime_data
    a = runtime.ledger.open_voice("satellite-a")
    b = runtime.ledger.open_voice("satellite-b")
    hass.states.async_set("assist_satellite.synthetic_voice", "responding")
    await hass.async_block_till_done()
    assert "satellite_state" in runtime.ledger.records[a.turn_id].stages
    assert "satellite_state" not in runtime.ledger.records[b.turn_id].stages
    runtime.ledger.open_voice("satellite-a")
    hass.states.async_remove("assist_satellite.synthetic_voice")
    await hass.async_block_till_done()
    assert "satellite_state" not in runtime.ledger.latest["satellite-a"].stages


async def test_scheme_change_does_not_resume_scoped_state(runtime_entry, client):
    hass, entry, _, _ = runtime_entry
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "url": "http://server.example:8443/prefix",
            "endpoint_generation": 1,
            "endpoint_storage": True,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    runtime = entry.runtime_data
    turn = runtime.ledger.open_voice("satellite-a")
    runtime.cursors[turn.satellite] = 42
    assert await hass.config_entries.async_unload(entry.entry_id)
    saved = await runtime.store.async_load()
    assert saved["cursors"] == {turn.satellite: 42}
    assert saved["turns"] == [{"satellite": turn.satellite, "turn_id": turn.turn_id}]

    subscriptions = {}

    async def events(satellite, *, after_event_id):
        subscriptions[satellite] = after_event_id
        await asyncio.Event().wait()
        yield

    client.events = events
    client.event.reset_mock()
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "url": "https://server.example:8443/prefix",
            "endpoint_generation": 2,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert subscriptions == {"satellite-a": 0, "satellite-b": 0}
    assert entry.runtime_data.cursors == {}
    client.event.assert_not_awaited()


async def test_stale_generation_runtime_cannot_save(runtime_entry):
    hass, entry, _, _ = runtime_entry
    runtime = entry.runtime_data
    await runtime._save(cursor=("satellite-a", 42))
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "endpoint_generation": 2}
    )
    await runtime._save(cursor=("satellite-a", 99))

    assert (await runtime.store.async_load())["cursors"] == {"satellite-a": 42}


async def test_mismatched_unsaved_state_does_not_shadow_disk(runtime_entry):
    from custom_components.assist_live.endpoint import endpoint_id
    from custom_components.assist_live.turn_storage import turn_store

    hass, entry, _, _ = runtime_entry
    prior = entry.runtime_data
    prior.cursors["satellite-a"] = 42
    with patch.object(prior.store, "async_save", side_effect=WriteError("test")):
        assert await hass.config_entries.async_unload(entry.entry_id)

    url = "https://other.example"
    await turn_store(hass, entry.entry_id, scoped=True).async_save(
        {
            "version": 1,
            "endpoint_id": endpoint_id(url),
            "endpoint_generation": 1,
            "turns": [],
            "cursors": {"satellite-a": 51},
        }
    )
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            "url": url,
            "endpoint_generation": 1,
            "endpoint_storage": True,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)

    assert entry.runtime_data.cursors == {"satellite-a": 51}


async def test_scoped_runtime_uses_legacy_metadata_only(runtime_entry):
    from custom_components.assist_live.turn_storage import turn_store

    hass, entry, _, _ = runtime_entry
    satellite = "satellite-a"
    prior = entry.runtime_data
    prior.cursors[satellite] = 84
    prior.fallback_metadata["stt"] = {
        "entity_id": entry.data["fallback_stt"],
        "languages": ["fr"],
    }
    assert await hass.config_entries.async_unload(entry.entry_id)
    legacy = await prior.store.async_load()
    scoped = {**legacy, "cursors": {satellite: 42}, "endpoint_generation": 1}
    del scoped["fallback_metadata"]
    await turn_store(hass, entry.entry_id, scoped=True).async_save(scoped)
    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, "endpoint_generation": 1, "endpoint_storage": True},
    )
    assert await hass.config_entries.async_setup(entry.entry_id)

    assert entry.runtime_data.cursors == {satellite: 42}
    assert entry.runtime_data.fallback_metadata["stt"]["languages"] == ["fr"]


async def test_cancelled_store_write_finishes_before_next_save(runtime_entry):
    _, entry, _, _ = runtime_entry
    runtime = entry.runtime_data
    entered, release, writing_next = asyncio.Event(), asyncio.Event(), asyncio.Event()
    save = runtime.store.async_save

    async def write_on_a(data):
        entered.set()
        await release.wait()
        await save(data)

    async def next_save():
        writing_next.set()
        runtime.cursors["satellite-a"] = 43
        await runtime._save()

    runtime.cursors["satellite-a"] = 42
    writer = None

    async def save_on_a(data):
        nonlocal writer
        if data["cursors"] == {"satellite-a": 42}:
            writer = asyncio.create_task(write_on_a(data))
            await asyncio.shield(writer)
        else:
            await save(data)

    with patch.object(runtime.store, "async_save", side_effect=save_on_a):
        saving = asyncio.create_task(runtime._save())
        await entered.wait()
        saving.cancel()
        subsequent_save = asyncio.create_task(next_save())
        try:
            await writing_next.wait()
            assert not saving.done(), (
                "the write lock was released before the write ended"
            )
        finally:
            release.set()
            await asyncio.gather(saving, return_exceptions=True)
            await subsequent_save
            assert writer is not None
            await writer

    assert saving.cancelled()
    assert (await runtime.store.async_load())["cursors"] == {"satellite-a": 43}


async def test_turn_store_lock_does_not_block_another_entry(hass):
    from custom_components.assist_live.turn_storage import turn_store_lock

    first = MockConfigEntry(domain="assist_live")
    second = MockConfigEntry(domain="assist_live")
    async with turn_store_lock(hass, first.entry_id):
        assert turn_store_lock(hass, first.entry_id).locked()
        assert not turn_store_lock(hass, second.entry_id).locked()


@pytest.mark.parametrize(
    ("generation", "legacy_generation", "next_generation"),
    [(True, True, 1), (-1, -1, 1), (4, 2, 5)],
    ids=["boolean", "negative", "already_marked"],
)
async def test_reconfigure_preserves_legacy_snapshot_and_advances_valid_generation(
    runtime_entry, generation, legacy_generation, next_generation
):
    from custom_components.assist_live.turn_storage import turn_store

    hass, entry, _, _ = runtime_entry
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "endpoint_generation": generation}
    )
    snapshot = {
        "version": 1,
        "turns": [],
        "cursors": {"satellite-a": 42},
        "endpoint_generation": legacy_generation,
    }
    legacy = turn_store(hass, entry.entry_id)
    await legacy.async_save(snapshot)
    await turn_store(hass, entry.entry_id, scoped=True).async_save(snapshot)

    validator = AsyncMock()
    validator.bindings.return_value = [
        {"satellite": satellite} for satellite in entry.data["satellites"].values()
    ]
    with (
        patch(
            "custom_components.assist_live.config_flow.AssistLiveClient",
            return_value=validator,
        ),
        patch.object(hass.config_entries, "async_schedule_reload"),
    ):
        flows = hass.config_entries.flow
        form = await flows.async_init(
            "assist_live",
            context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await flows.async_configure(
            form["flow_id"], {"url": "https://other.example"}
        )

    assert result["reason"] == "reconfigure_successful"
    assert entry.data["endpoint_generation"] == next_generation
    assert await legacy.async_load() == snapshot


async def test_reconfigure_rejects_concurrent_url_change(runtime_entry):
    hass, entry, _, _ = runtime_entry
    newer_url = "https://second.example"
    validator = AsyncMock()

    async def bindings():
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "url": newer_url}
        )
        return [{"satellite": key} for key in entry.data["satellites"].values()]

    validator.bindings.side_effect = bindings
    with (
        patch(
            "custom_components.assist_live.config_flow.AssistLiveClient",
            return_value=validator,
        ),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        flows = hass.config_entries.flow
        form = await flows.async_init(
            "assist_live",
            context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await flows.async_configure(
            form["flow_id"], {"url": "https://third.example"}
        )

    assert result.get("errors") == {"base": "server_changed"}
    assert entry.data["url"] == newer_url
    reload.assert_not_called()


@pytest.mark.parametrize("state", [STATE_UNAVAILABLE, STATE_UNKNOWN])
async def test_satellite_listener_ignores_non_protocol_states(
    runtime_entry, caplog, state
):
    hass, entry, _, _ = runtime_entry
    ledger = entry.runtime_data.ledger
    turn = ledger.open_voice("satellite-a")

    hass.states.async_set("assist_satellite.synthetic_voice", state)
    await hass.async_block_till_done()

    assert not [record.exc_info for record in caplog.records if record.exc_info]
    assert "satellite_state" not in ledger.records[turn.turn_id].stages
    assert not any(event.stage == "satellite_state" for event in ledger._pending)


async def test_setup_removes_empty_legacy_devices(runtime_entry):
    hass, entry, linked, old_ids = runtime_entry
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    assert devices.async_get_device_by_connection(VOICE_MAC, entry.entry_id) is None
    assert (
        devices.async_get_device_by_identifier(
            ("assist_live", "absent-device"), entry.entry_id
        )
        is None
    )
    assert devices.async_get(linked.id) == linked
    voice = registry.async_get("assist_satellite.synthetic_voice")
    assert voice.device_id == linked.id
    assert voice.config_entry_id == linked.config_entry_id != entry.entry_id
    assert {
        row.unique_id: row.entity_id
        for row in er.async_entries_for_config_entry(registry, entry.entry_id)
    } == old_ids


async def test_setup_removes_stale_device_and_its_owned_entities(runtime_entry):
    hass, entry, linked, old_ids = runtime_entry
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    stale = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("assist_live", "retired")}
    )
    orphan = registry.async_get_or_create(
        "sensor",
        "assist_live",
        "retired_last_turn_latency",
        config_entry=entry,
        device_id=stale.id,
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert devices.async_get(stale.id) is None
    assert registry.async_get(orphan.entity_id) is None
    assert devices.async_get(linked.id) == linked
    assert all(
        registry.async_get(entity_id) is not None for entity_id in old_ids.values()
    )


async def test_setup_removes_empty_fallback_without_removing_linked_device(
    runtime_entry,
):
    hass, entry, linked, _ = runtime_entry
    devices = dr.async_get(hass)
    fallback = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("assist_live", "satellite-a")},
        connections={VOICE_MAC},
    )
    assert fallback.id != linked.id
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert devices.async_get(fallback.id) is None
    assert devices.async_get(linked.id) == linked


async def test_manual_removal_refuses_legacy_composite_view(runtime_entry):
    from attr import evolve

    from custom_components.assist_live import async_remove_config_entry_device

    hass, entry, linked, _ = runtime_entry
    devices = dr.async_get(hass)
    owned = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("assist_live", "retired")}
    )
    composite = evolve(
        owned,
        id="legacy-composite-id",
        composite_subentries={entry.entry_id: {None}, linked.config_entry_id: {None}},
    )
    assert not await async_remove_config_entry_device(hass, entry, composite)
    assert devices.async_get(linked.id) == linked


async def test_user_can_remove_only_devices_with_no_active_or_foreign_entities(
    runtime_entry,
):
    from custom_components.assist_live import async_remove_config_entry_device

    hass, entry, linked, _ = runtime_entry
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    empty = devices.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("assist_live", "unused")}
    )
    assert await async_remove_config_entry_device(hass, entry, empty)
    assert not await async_remove_config_entry_device(hass, entry, linked)
    foreign = registry.async_get_or_create(
        "sensor",
        "esphome",
        "other-entity",
        config_entry=hass.config_entries.async_get_entry(linked.config_entry_id),
        device_id=empty.id,
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    assert not await async_remove_config_entry_device(hass, entry, empty)
    registry.async_remove(foreign.entity_id)
    orphan = registry.async_get_or_create(
        "stt", "assist_live", "unused_stt", config_entry=entry, device_id=empty.id
    )
    assert await async_remove_config_entry_device(hass, entry, empty)
    assert registry.async_get(orphan.entity_id) is None


async def test_satellite_devices_and_names_keep_existing_registry_ids(runtime_entry):
    hass, entry, linked, old_ids = runtime_entry
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    rows = {
        row.unique_id: row
        for row in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert devices.async_get(linked.id) == linked
    assert rows["satellite-a_tts"].device_id == linked.id
    fallback = devices.async_get_device_by_identifier(
        ("assist_live", "satellite-b"), entry.entry_id
    )
    assert fallback is not None and fallback.id != linked.id
    for suffix, name in (
        ("stt", "STT"),
        ("tts", "TTS"),
        ("last_turn_latency", "Last turn latency"),
    ):
        a = rows[f"satellite-a_{suffix}"]
        b = rows[f"satellite-b_{suffix}"]
        assert a.entity_id == old_ids[a.unique_id]
        assert a.device_id == linked.id
        assert b.device_id == fallback.id
        assert a.has_entity_name and b.has_entity_name
        assert a.original_name == b.original_name == name
        assert hass.states.get(a.entity_id).attributes["friendly_name"] == (
            f"Voice satellite {name}"
        )
        assert hass.states.get(b.entity_id).attributes["friendly_name"] == (
            f"satellite-b {name}"
        )
