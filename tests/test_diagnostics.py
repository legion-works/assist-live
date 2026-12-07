import base64
import hashlib
import ipaddress
import json
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    _get_diagnostics_for_config_entry,
    get_diagnostics_for_config_entry,
)
from test_pipeline_contract import pipeline_hass  # noqa: F401

UNLOADED_ENTRY_DATA = {
    "url": "https://server.example",
    "token": "planted-sensitive-token",
    "fallback_stt": "stt.contract_stt",
    "fallback_tts": "tts.contract_tts",
    "satellites": {"device-a": "satellite-a"},
    "pipeline_selects": {},
    "record_transcripts": True,
}
UNLOADED_ENTRY_OPTIONS = {
    "fallback_tts_voice": "planted-private-voice",
    "local_decisions": {
        "stt.planted_private_entity": {
            "destination": "local",
            "recorded_at": "2026-01-01T00:00:00+00:00",
        }
    },
    "local_only": False,
}


def unloaded_entry():
    return MockConfigEntry(
        domain="assist_live",
        data=UNLOADED_ENTRY_DATA,
        options=UNLOADED_ENTRY_OPTIONS,
    )


def assert_entry_state_only(result):
    assert result["loaded"] is False
    assert result["entry"]["data"]["record_transcripts"] is True
    for key in ("url", "token", "fallback_stt", "fallback_tts", "satellites"):
        assert result["entry"]["data"][key] == "**REDACTED**", key
    assert result["entry"]["options"] == {
        "fallback_tts_voice": "**REDACTED**",
        "local_decisions": "**REDACTED**",
        "local_only": False,
    }
    assert "turns" not in result and "failures" not in result
    serialized = json.dumps(result)
    for value in (
        "server.example",
        "planted-sensitive-token",
        "device-a",
        "planted-private-voice",
        "planted_private_entity",
    ):
        assert value not in serialized, value


# HA 2026.10.4 http/const.py:76 stores a request value with a string key.
# Then aiohttp gives a warning. The pytest filter makes that warning an
# HTTP 500. This mark applies only to the tests that send an HTTP request.
HTTP_REQUEST_KEY_WARNING = pytest.mark.filterwarnings(
    "ignore:It is recommended to use web.RequestKey"
    ":aiohttp.web_exceptions.NotAppKeyWarning"
)


async def hanging_events(*args, **kwargs):
    import asyncio

    await asyncio.Event().wait()
    yield


@HTTP_REQUEST_KEY_WARNING
@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_after_unload_give_entry_state_only(
    pipeline_hass,  # noqa: F811
    hass_client,
    client,
):
    hass = pipeline_hass
    client.events = hanging_events
    entry = unloaded_entry()
    entry.add_to_hass(hass)
    with patch("custom_components.assist_live.AssistLiveClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        loaded = await get_diagnostics_for_config_entry(hass, hass_client, entry)
        assert "loaded" not in loaded and "failures" in loaded
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert_entry_state_only(
        await get_diagnostics_for_config_entry(hass, hass_client, entry)
    )


@HTTP_REQUEST_KEY_WARNING
@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_after_setup_error_give_entry_state_only(
    pipeline_hass,  # noqa: F811
    hass_client,
    client,
):
    from custom_components.assist_live import Runtime

    hass = pipeline_hass
    client.events = hanging_events
    entry = unloaded_entry()
    entry.add_to_hass(hass)
    with (
        patch("custom_components.assist_live.AssistLiveClient", return_value=client),
        patch.object(Runtime, "_maintenance", side_effect=RuntimeError("test")),
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert_entry_state_only(
        await get_diagnostics_for_config_entry(hass, hass_client, entry)
    )


@HTTP_REQUEST_KEY_WARNING
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("key", ["guest_bedroom", "0-test-name"])
async def test_diagnostics_and_retry_hide_satellite_keys(
    pipeline_hass,  # noqa: F811
    hass_client,
    client,
    caplog,
    key,
):
    from homeassistant.helpers import issue_registry as ir

    hass = pipeline_hass
    entry = MockConfigEntry(
        domain="assist_live",
        data={**UNLOADED_ENTRY_DATA, "satellites": {"absent-device": key}},
    )
    entry.add_to_hass(hass)
    registry = ir.async_get(hass)
    inactive_id = "retired-entry_retired-test-key_events"
    for issue_id, old_key in (
        (f"{entry.entry_id}_{key}_events", key),
        (inactive_id, "retired-test-key"),
        (f"{key}_tts_unknown_tts_voice_retired", key),
    ):
        ir.async_create_issue(
            hass,
            "assist_live",
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=(
                "event_stream_unavailable"
                if issue_id.endswith("_events")
                else "unknown_tts_voice"
            ),
            translation_placeholders={"satellite": old_key},
        )
    inactive_key = ("assist_live", inactive_id)
    registry.issues[inactive_key] = replace(
        registry.issues[inactive_key],
        active=False,
        translation_key=None,
        translation_placeholders=None,
    )
    client.events = hanging_events
    with patch("custom_components.assist_live.AssistLiveClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        runtime = entry.runtime_data
        turn = runtime.ledger.open_voice(key)
        with caplog.at_level("DEBUG", logger="custom_components.assist_live"):
            for _ in range(3):
                runtime._note_failure(key)
        download = await _get_diagnostics_for_config_entry(hass, hass_client, entry)
        issues = [
            (issue_id, issue.translation_placeholders)
            for (domain, issue_id), issue in registry.issues.items()
            if domain == "assist_live"
            and (issue_id.endswith("_events") or "_events_" in issue_id)
        ]
        assert await hass.config_entries.async_unload(entry.entry_id)

    log = "\n".join(
        record.message
        for record in caplog.records
        if record.name.startswith("custom_components.assist_live")
    )
    for source, output in (
        ("download", json.dumps(download)),
        ("issues", json.dumps(issues)),
        ("log", log),
    ):
        for identity in (key, f"{turn.turn_id}:{key}", "retired-test-key"):
            raw = identity.encode()
            assert identity not in output, source
            assert hashlib.sha256(raw).hexdigest() not in output, source
            assert raw.hex() not in output, source
            assert base64.b64encode(raw).decode() not in output, source
    assert "Event retry for satellite 1" in log
    assert issues == [(f"{entry.entry_id}_events_1", {"satellite": "satellite 1"})]
    assert {row["issue_id"] for row in download["issues"]} >= {issues[0][0]}
    diagnostics = download["data"]
    assert set(diagnostics["stt_hints"]) == {"satellite 1"}
    assert [(row["turn_id"], row["satellite"]) for row in diagnostics["turns"]] == [
        (turn.turn_id, "satellite 1")
    ]


@HTTP_REQUEST_KEY_WARNING
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("exposed", [False, True])
async def test_download_hides_hint_digest_for_satellite_named_area(
    pipeline_hass,  # noqa: F811
    hass_client,
    client,
    caplog,
    exposed,
):
    from homeassistant.components.homeassistant import exposed_entities
    from homeassistant.helpers import area_registry as ar

    hass = pipeline_hass
    key = "synthetic_bedroom"
    extra_hint = "synthetic lamp"
    area = ar.async_get(hass).async_create(key)
    if exposed:
        hass.states.async_set("light.hint_fixture", "on", {"friendly_name": extra_hint})
        exposed_entities.async_expose_entity(
            hass, "conversation", "light.hint_fixture", True
        )
    entry = MockConfigEntry(
        domain="assist_live",
        data={**UNLOADED_ENTRY_DATA, "satellites": {"absent-device": key}},
    )
    entry.add_to_hass(hass)
    client.events = hanging_events
    names = [key, extra_hint] if exposed else [key]
    digest = hashlib.sha256(
        json.dumps(names, separators=(",", ":")).encode()
    ).hexdigest()
    with (
        patch("custom_components.assist_live.AssistLiveClient", return_value=client),
        caplog.at_level("DEBUG", logger="custom_components.assist_live"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        try:
            hints = entry.runtime_data.hints
            assert hints.status[key]["digest"] == digest
            first = await _get_diagnostics_for_config_entry(hass, hass_client, entry)
            ar.async_get(hass).async_update(area.id, name="synthetic_replacement")
            hints._collect()
            changed = await _get_diagnostics_for_config_entry(hass, hass_client, entry)
            hints._collect()
            unchanged = await _get_diagnostics_for_config_entry(
                hass, hass_client, entry
            )
            changed_digest = hints.status[key]["digest"]
            assert changed_digest != digest
        finally:
            assert await hass.config_entries.async_unload(entry.entry_id)

    logs = "\n".join(
        record.getMessage()
        for record in caplog.records
        if record.name.startswith("custom_components.assist_live")
    )
    for download in (first, changed, unchanged):
        serialized = json.dumps(download) + logs
        for value in (key, extra_hint, digest, changed_digest):
            assert value not in serialized, "hint_content_or_digest_exposed"
    for download in (first, changed, unchanged):
        assert download["data"]["stt_hints"] == {"satellite 1": {"count": len(names)}}


@HTTP_REQUEST_KEY_WARNING
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("voice", "issue_voice"),
    [
        ("server-retired", "server-retired"),
        (
            "old_tts_unknown_tts_voice_events",
            "old%5Ftts%5Funknown%5Ftts%5Fvoice%5Fevents",
        ),
    ],
)
async def test_stale_tts_voice_download_uses_satellite_position(
    pipeline_hass,  # noqa: F811
    hass_client,
    client,
    voice,
    issue_voice,
):
    from assist_live_client.protocol import ProtocolError
    from homeassistant.components.tts import TTSAudioRequest
    from homeassistant.helpers import issue_registry as ir
    from test_tts_forward import Fallback, text
    from test_tts_voices import health

    hass = pipeline_hass
    key = "synthetic_bedroom"
    entry = MockConfigEntry(
        domain="assist_live",
        data={
            **UNLOADED_ENTRY_DATA,
            "satellites": {"first-device": "first-satellite", "second-device": key},
        },
    )
    entry.add_to_hass(hass)
    client.events = hanging_events
    client.health_capabilities.return_value = health((voice, "Old", "en-US"))

    async def refuse(*args, **kwargs):
        raise ProtocolError("unknown_tts_voice")
        yield

    client.tts_stream = refuse
    with patch("custom_components.assist_live.AssistLiveClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        try:
            forward = entry.runtime_data.tts["second-device"]
            assert forward.unique_id == f"{key}_tts"
            with patch.object(forward, "resolve_fallback", return_value=Fallback()):
                response = await forward.async_stream_tts_audio(
                    TTSAudioRequest("en", {"voice": voice}, text())
                )
                assert [chunk async for chunk in response.data_gen] == [b"fallback"]
            download = await _get_diagnostics_for_config_entry(hass, hass_client, entry)
            assert key not in json.dumps(download), "voice_issue_leaks_key_in_download"
            issue_id = f"{entry.entry_id}_unknown_tts_voice_2_{issue_voice}"
            assert issue_id in {row["issue_id"] for row in download["issues"]}
            issue = ir.async_get(hass).async_get_issue("assist_live", issue_id)
            assert issue.translation_placeholders == {"satellite": "satellite 2"}
        finally:
            assert await hass.config_entries.async_unload(entry.entry_id)


@HTTP_REQUEST_KEY_WARNING
@pytest.mark.usefixtures("enable_custom_integrations")
async def test_yaml_setup_cleans_persisted_legacy_issues_with_all_entries_disabled(
    pipeline_hass,  # noqa: F811
    hass_client,
    hass_storage,
):
    from homeassistant.config_entries import ConfigEntryDisabler
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.setup import async_setup_component

    hass = pipeline_hass
    entry = MockConfigEntry(
        domain="assist_live",
        data=UNLOADED_ENTRY_DATA,
        options=UNLOADED_ENTRY_OPTIONS,
        disabled_by=ConfigEntryDisabler.USER,
    )
    entry.add_to_hass(hass)
    legacy_issues = (
        f"{entry.entry_id}_satellite-a_events",
        "satellite-a_tts_unknown_tts_voice_server-retired",
        "key_tts_unknown_tts_voice_voice_events",
    )
    retained_issues = (
        f"{entry.entry_id}_unknown_tts_voice_1_old%5Ftts%5Funknown%5Ftts%5Fvoice%5Fevents",
        f"{entry.entry_id}_events_1",
        "not_legacy_unknown_tts_voice_voice",
        "not_legacy_tts_unknown_tts_voice_",
        "_tts_unknown_tts_voice_voice",
    )
    hass_storage[ir.STORAGE_KEY] = {
        "version": ir.STORAGE_VERSION_MAJOR,
        "minor_version": ir.STORAGE_VERSION_MINOR,
        "key": ir.STORAGE_KEY,
        "data": {
            "issues": [
                {
                    "created": "2026-01-01T00:00:00+00:00",
                    "dismissed_version": None,
                    "domain": "assist_live",
                    "is_persistent": False,
                    "issue_id": issue_id,
                    **(
                        {"config_entry_id": None}
                        if ir.STORAGE_VERSION_MINOR >= 3
                        else {}
                    ),
                    **(
                        {"config_subentry_id": None}
                        if ir.STORAGE_VERSION_MINOR >= 4
                        else {}
                    ),
                }
                for issue_id in (*legacy_issues, *retained_issues)
            ]
        },
    }
    await ir.async_load(hass)
    registry = ir.async_get(hass)
    assert all(registry.async_get_issue("assist_live", name) for name in legacy_issues)
    assert "assist_live" not in hass.config.components

    assert await async_setup_component(hass, "assist_live", {"assist_live": {}})
    assert not hasattr(entry, "runtime_data")
    remaining = set(registry.issues)
    download = await _get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert {row["issue_id"] for row in download["issues"]} == set(retained_issues)
    assert not any(("assist_live", name) in remaining for name in legacy_issues)
    assert_entry_state_only(download["data"])


@pytest.mark.parametrize("selection", ["explicit", "manual", "preferred"])
async def test_diagnostics_report_the_selected_agent(
    pipeline_hass,  # noqa: F811
    client,
    selection,
):
    from homeassistant.components import assist_pipeline

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    hass = pipeline_hass
    preferred = assist_pipeline.async_get_pipeline(hass)
    other = await assist_pipeline.async_create_default_pipeline(
        hass, "stt.contract_stt", "tts.contract_tts", "Other pipeline"
    )
    assert other is not None
    cloud = preferred if selection == "preferred" else other
    await assist_pipeline.async_update_pipeline(
        hass, cloud, conversation_engine="conversation.synthetic_cloud"
    )
    data = {
        "satellites": {"device-a": "satellite-a"},
        "pipeline_selects": {"device-a": "select.pipeline_a"},
    }
    if selection != "manual":
        saved = other if selection == "preferred" else preferred
        data["pipelines"] = {"device-a": saved.id}
    option = (
        assist_pipeline.OPTION_PREFERRED if selection == "preferred" else other.name
    )
    hass.states.async_set("select.pipeline_a", option)
    entry = MockConfigEntry(domain="assist_live", data=data)
    entry.runtime_data = Runtime(hass, entry, client)

    async def iot_class(hass, entity_id):
        return "cloud_push" if entity_id == "conversation.synthetic_cloud" else None

    with patch(
        "custom_components.assist_live.diagnostics.entity_iot_class",
        side_effect=iot_class,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["agents"] == [
        {"satellite": "satellite 1", "iot_class": "cloud_push", "destination": "cloud"}
    ]
    assert "conversation.synthetic_cloud" not in json.dumps(result)


async def test_diagnostics_do_not_change_fallback_metadata_or_repair(
    pipeline_hass,  # noqa: F811
    client,
):
    from homeassistant.helpers import issue_registry as ir

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )
    from custom_components.assist_live.repairs import fallback_issue
    from custom_components.assist_live.tts import AssistLiveTTS

    hass = pipeline_hass
    fallback = "tts.contract_tts"
    entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
    runtime = entry.runtime_data = Runtime(hass, entry, client)
    metadata = {"entity_id": fallback, "languages": []}
    runtime.fallback_metadata["tts"] = metadata
    forwarder = AssistLiveTTS(
        "satellite-a",
        "device-a",
        client,
        runtime.ledger,
        fallback,
        entry.entry_id,
        metadata,
        position=1,
    )
    forwarder.hass = hass
    runtime.tts["device-a"] = forwarder
    fallback_issue(hass, entry.entry_id, "tts", fallback, True)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert ir.async_get(hass).async_get_issue(
        "assist_live", f"{entry.entry_id}_fallback_tts_unavailable"
    )
    assert metadata == {"entity_id": fallback, "languages": []}
    assert sum(result["tts_fallback"].values()) == 1


async def test_diagnostics_sanitize_decisions_and_exclude_unavailable_engines(
    pipeline_hass,  # noqa: F811
    client,
):
    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )
    from custom_components.assist_live.tts import AssistLiveTTS, fallback_engine

    hass = pipeline_hass
    stt_id, tts_id = "stt.contract_stt", "tts.contract_tts"
    entry = MockConfigEntry(
        domain="assist_live",
        data={"satellites": {}, "fallback_stt": stt_id, "fallback_tts": tts_id},
        options={
            "local_decisions": {
                stt_id: {"destination": "local", "recorded_at": "not a date"}
            }
        },
    )
    runtime = entry.runtime_data = Runtime(hass, entry, client)
    runtime.tts["device-a"] = AssistLiveTTS(
        "satellite-a",
        "device-a",
        client,
        runtime.ledger,
        tts_id,
        entry.entry_id,
        position=1,
    )
    fallback_engine(hass, tts_id)._attr_available = False
    with patch(
        "custom_components.assist_live.diagnostics.entity_iot_class",
        side_effect=["unrecognized.label", None],
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["fallbacks"]["stt"] == {
        "destination": "local",
        "iot_class": "[redacted]",
    }
    assert result["local_decisions"] == [
        {"part": "stt", "destination": "local", "recorded_at": None}
    ]
    assert sum(result["tts_fallback"].values()) == 0


@pytest.mark.parametrize("failure", [TimeoutError(), OSError(), "unhealthy"])
async def test_diagnostics_health_outage_and_recovery(hass, client, failure):
    from assist_live_client.models import HealthCapabilities, TTSVoice

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
    runtime = Runtime(hass, entry, client)
    entry.runtime_data = runtime
    now = [100.0]
    runtime.clock = lambda: now[0]
    first = datetime(2026, 1, 1, tzinfo=UTC)
    recovered = datetime(2026, 1, 1, 0, 3, tzinfo=UTC)
    client.health_capabilities.side_effect = [
        HealthCapabilities(
            True,
            local_only=True,
            destinations={"tts": "local"},
            tts_voices=(TTSVoice("server-us", "US", "en-US"),),
            tts_default_voice="server-us",
        ),
        HealthCapabilities(False, local_only=False)
        if failure == "unhealthy"
        else failure,
        HealthCapabilities(True, local_only=False, destinations={"tts": "cloud"}),
    ]
    with patch("homeassistant.util.dt.utcnow", side_effect=[first, recovered]):
        await runtime.refresh_health()
        healthy = await async_get_config_entry_diagnostics(hass, entry)
        assert healthy["server_healthy"] is True, "current_health_success"
        assert healthy["server_last_healthy"] == first.isoformat(), "success_timestamp"
        expected = {
            "local_only": True,
            "destinations": {"tts": "local"},
            "tts_voice_count": 1,
            "tts_default_voice": "server-us",
        }
        assert healthy["server_last_known"] == expected
        now[0] = 130.0
        await runtime.refresh_health()
        failed = await async_get_config_entry_diagnostics(hass, entry)
        assert failed["server_healthy"] is False, "current_health_not_cached_health"
        assert failed["server_last_healthy"] == first.isoformat(), (
            "outage_keeps_timestamp"
        )
        assert failed["server_last_known"] == expected, "outage_keeps_last_known"
        now[0] = 280.0
        await runtime.refresh_health()
        result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["server_healthy"] is True, "recovery_health"
    assert result["server_last_healthy"] == recovered.isoformat(), (
        "recovery_updates_time"
    )
    assert result["server_last_known"]["local_only"] is False
    assert result["server_last_known"]["destinations"] == {"tts": "cloud"}
    assert (
        not {
            "server_local_only",
            "server_destinations",
            "server_tts_voice_count",
            "server_tts_default_voice",
        }
        & result.keys()
    ), "no_unmarked_response_values"


@pytest.mark.parametrize("failure", [TimeoutError(), "unhealthy"])
async def test_diagnostics_never_healthy_has_no_last_known_values(
    hass, client, failure
):
    from assist_live_client.models import HealthCapabilities

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
    runtime = Runtime(hass, entry, client)
    entry.runtime_data = runtime
    for checked in (False, True):
        if checked:
            client.health_capabilities.side_effect = [
                HealthCapabilities(False, local_only=True)
                if failure == "unhealthy"
                else failure
            ]
            await runtime.refresh_health()
        result = await async_get_config_entry_diagnostics(hass, entry)
        assert result["server_healthy"] is False, "never_healthy"
        assert result["server_last_healthy"] is None, "never_healthy_timestamp"
        assert result["server_last_known"] is None, "never_healthy_values_not_reported"


async def test_diagnostics_exclude_all_content_and_private_configuration(hass, client):
    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    planted = {
        "token": "synthetic-token-content",
        "audio": "synthetic-audio-content",
        "transcript": "synthetic-transcript-content",
        "text": "synthetic-tts-content",
        "name": "synthetic-speaker-content",
        "url": "http://server.invalid",
        "private_address": str(ipaddress.ip_address(0x0A000007)),
        "fallback_stt": "stt.planted-fallback",
        "fallback_tts": "tts.planted-fallback",
        "conversation_entity": "conversation.planted",
    }
    entry = MockConfigEntry(
        domain="assist_live",
        data={
            **planted,
            "satellites": {"device-a": "satellite-a"},
            "pipeline_selects": {"device-a": "select.pipeline_a"},
        },
    )
    runtime = Runtime(hass, entry, client)
    turn = runtime.ledger.open_voice("satellite-a")
    runtime.ledger.records[turn.turn_id].speaker = planted
    runtime.ledger.used(turn.turn_id, "stt_fallback", planted["fallback_stt"], "local")
    runtime.ledger.used(turn.turn_id, "tts_fallback", planted["fallback_tts"], "local")
    runtime.ledger.records[turn.turn_id].audio_format = {
        **planted,
        "codec": "pcm_s16le",
        "rate": 22050,
        "channels": 1,
        "width": 2,
    }
    entry.runtime_data = runtime
    hass.states.async_set("select.pipeline_a", "Pipeline A")
    with (
        patch(
            "custom_components.assist_live.diagnostics.assist_pipeline.async_get_pipelines",
            return_value=[
                SimpleNamespace(
                    id="pipeline-a",
                    name="Pipeline A",
                    conversation_engine=planted["conversation_entity"],
                )
            ],
        ) as pipelines,
        patch(
            "custom_components.assist_live.diagnostics.entity_iot_class",
            return_value="local_push",
        ) as iot,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)
    pipelines.assert_called_once_with(hass)
    assert {call.args[1] for call in iot.call_args_list} == {
        planted["fallback_stt"],
        planted["fallback_tts"],
        planted["conversation_entity"],
    }
    serialized = json.dumps(result)
    for value in planted.values():
        assert value not in serialized
    assert result["agent_boundary"] == "outside_local_only"
    assert [row["provider"] for row in result["turns"][0]["destinations"]] == [
        "ha_entity",
        "ha_entity",
    ]
    assert result["turns"][0]["satellite"] == "satellite 1"


async def test_diagnostics_show_actual_turn_services_and_agent_boundary(hass, client):
    from types import SimpleNamespace
    from unittest.mock import patch

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(
        domain="assist_live",
        data={
            "satellites": {"device-a": "satellite-a"},
            "fallback_stt": "stt.standard",
            "fallback_tts": "tts.standard",
            "pipeline_selects": {"device-a": "select.pipeline_a"},
        },
        options={
            "local_only": True,
            "local_decisions": {
                "stt.standard": {
                    "destination": "local",
                    "recorded_at": "2026-01-01T00:00:00+00:00",
                }
            },
        },
    )
    runtime = Runtime(hass, entry, client)
    turn = runtime.ledger.open_voice("satellite-a")
    runtime.ledger.used(turn.turn_id, "stt", "server", "unknown")
    runtime.ledger.observe(
        {
            "turn_id": turn.turn_id,
            "satellite": "satellite-a",
            "stage": "stt_final",
            "data": {"part": "stt", "provider": "parakeet", "destination": "local"},
        }
    )
    runtime.ledger.used(turn.turn_id, "stt_fallback", "stt.standard", "local")
    runtime.ledger.observe(
        {
            "turn_id": turn.turn_id,
            "satellite": "satellite-a",
            "stage": "tts_first_byte",
            "data": {"part": "tts", "provider": "piper", "destination": "local"},
        }
    )
    record = runtime.ledger.latest["satellite-a"]
    record.voice = "en_US-lessac-medium"
    record.audio_format = {
        "codec": "pcm_s16le",
        "rate": 22050,
        "channels": 1,
        "width": 2,
    }
    entry.runtime_data = runtime
    hass.states.async_set("select.pipeline_a", "Pipeline A")

    async def iot(hass, entity_id):
        return "cloud_push" if entity_id == "conversation.agent" else None

    with (
        patch(
            "custom_components.assist_live.diagnostics.entity_iot_class",
            side_effect=iot,
        ),
        patch(
            "custom_components.assist_live.diagnostics.assist_pipeline.async_get_pipelines",
            return_value=[
                SimpleNamespace(
                    id="pipeline-a",
                    name="Pipeline A",
                    conversation_engine="conversation.agent",
                )
            ],
        ),
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["agents"] == [
        {"satellite": "satellite 1", "iot_class": "cloud_push", "destination": "cloud"}
    ]
    assert result["agent_boundary"] == "outside_local_only"
    assert result["local_decisions"][0]["recorded_at"] == "2026-01-01T00:00:00+00:00"
    assert result["turns"][0]["destinations"] == [
        {"part": "stt", "provider": "parakeet", "destination": "local"},
        {"part": "stt_fallback", "provider": "ha_entity", "destination": "local"},
        {"part": "tts", "provider": "piper", "destination": "local"},
    ]
    assert result["turns"][0]["voice"] == "en_US-lessac-medium"
    assert result["turns"][0]["audio_format"]["rate"] == 22050
    assert result["turns"][0]["tts_text_input"] == "sentence_buffered"


async def test_health_destination_keys_do_not_disclose_content(
    hass, socket_enabled, relaxed_health_timeout
):
    from aiohttp import web
    from aiohttp.test_utils import TestServer
    from assist_live_client import AssistLiveClient

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    planted = [
        "synthetic-token-content",
        "synthetic-transcript-content",
        "https://server.invalid",
        "stt.synthetic-entity",
    ]
    permitted = {"stt": "local", "tts": "cloud", "speaker": "unknown"}

    async def health(request):
        return web.json_response(
            {
                "version": 1,
                "healthy": True,
                "local_only": True,
                "destinations": {**permitted, **dict.fromkeys(planted, "local")},
            }
        )

    app = web.Application()
    app.router.add_get("/health", health)
    async with (
        TestServer(app) as server,
        AssistLiveClient(str(server.make_url("")), "test-only") as client,
    ):
        entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
        runtime = Runtime(hass, entry, client)
        await runtime.refresh_health()
        entry.runtime_data = runtime
        result = await async_get_config_entry_diagnostics(hass, entry)
    serialized = json.dumps(result)
    for value in planted:
        assert value not in serialized
    assert result["server_last_known"]["destinations"] == permitted, (
        "destination_key_allowlist"
    )


@pytest.mark.parametrize("part", ["stt", "tts", "speaker"])
async def test_diagnostics_drop_unrecognized_health_destination_values(
    hass, client, part
):
    from assist_live_client.models import HealthCapabilities

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
    runtime = Runtime(hass, entry, client)
    client.health_capabilities.return_value = HealthCapabilities(
        True,
        destinations={
            part: "synthetic-unrecognized-destination",
            "synthetic-token-content": "local",
        },
    )
    await runtime.refresh_health()
    entry.runtime_data = runtime
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["server_last_known"]["destinations"] == {}, (
        "destination_value_allowlist"
    )


@pytest.mark.parametrize(
    "reason,expected",
    [
        ("not_local_only", "not_local_only"),
        ("destination_not_local", "destination_not_local"),
        ("health_error", "health_error"),
        ("stream_error", "stream_error"),
        ("server_not_local_only", "unknown"),
        ("server_destination_not_local", "unknown"),
        ("synthetic-secret-content", "unknown"),
    ],
)
async def test_fallback_reason_is_visible_per_turn_and_allowlisted(
    hass, client, reason, expected
):
    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(domain="assist_live", data={"satellites": {}})
    runtime = Runtime(hass, entry, client)
    turn = runtime.ledger.open_voice("satellite-a")
    runtime.ledger.records[turn.turn_id].fallback_reasons["stt"] = reason
    runtime.ledger.used(turn.turn_id, "stt_fallback", "stt.standard", "local")
    runtime.ledger.mark(turn.turn_id, "fallback_used", reason="server_unhealthy")
    entry.runtime_data = runtime
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["turns"][0]["destinations"][0]["fallback_reason"] == expected
    assert "synthetic-secret-content" not in json.dumps(result)


async def test_diagnostic_turn_ids_match_latency_sensor_correlation_ids(hass, client):
    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )
    from custom_components.assist_live.sensor import TurnLatencySensor

    entry = MockConfigEntry(
        domain="assist_live",
        data={"satellites": {"device-a": "satellite-a", "device-b": "satellite-b"}},
    )
    runtime = Runtime(hass, entry, client)
    second = runtime.ledger.open_voice("satellite-b")
    first = runtime.ledger.open_voice("satellite-a")
    entry.runtime_data = runtime
    result = await async_get_config_entry_diagnostics(hass, entry)
    by_satellite = {row["satellite"]: row for row in result["turns"]}
    assert first.turn_id != second.turn_id
    for position, turn in enumerate((first, second), 1):
        sensor = TurnLatencySensor(turn.satellite, "device", runtime.ledger)
        assert (
            by_satellite[f"satellite {position}"].get("turn_id")
            == (sensor.extra_state_attributes["turn_id"])
            == turn.turn_id
        )


@pytest.mark.parametrize("binding", ["own", "foreign", "removed"])
async def test_diagnostics_only_links_devices_of_configured_own_sensors(
    hass, client, binding
):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = unloaded_entry()
    entry.add_to_hass(hass)
    owner = entry
    if binding == "foreign":
        owner = unloaded_entry()
        owner.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=owner.entry_id,
        identifiers={("assist_live", "synthetic-device")},
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        "assist_live",
        "satellite-a_last_turn_latency",
        config_entry=owner,
        device_id=device.id,
    )
    runtime = entry.runtime_data = Runtime(hass, entry, client)
    turn = runtime.ledger.open_voice("satellite-a")
    if binding == "removed":
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "satellites": {}}
        )
        runtime.hints.status.clear()

    (row,) = (await async_get_config_entry_diagnostics(hass, entry))["turns"]
    assert row["turn_id"] == turn.turn_id
    assert row["satellite"] == (None if binding == "removed" else "satellite 1")
    assert row["satellite_device_id"] == (device.id if binding == "own" else None)


async def test_diagnostics_ignores_hint_rows_for_removed_satellites(hass, client):
    from custom_components.assist_live import Runtime
    from custom_components.assist_live.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(
        domain="assist_live",
        data={"satellites": {"device-a": "satellite-a", "device-b": "satellite-b"}},
    )
    entry.add_to_hass(hass)
    entry.runtime_data = Runtime(hass, entry, client)
    hass.config_entries.async_update_entry(
        entry, data={"satellites": {"device-a": "satellite-a"}}
    )

    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["stt_hints"] == {"satellite 1": {"count": 0}}
