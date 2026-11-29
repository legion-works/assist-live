import asyncio
import copy
import hashlib
import importlib
import json
import random
import statistics
import struct
import time
import wave
from argparse import Namespace
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.test_fault_runner import set_reasons, trial
from tools import fault_runner


def hardware_module():
    assert importlib.util.find_spec("tools.fault_hardware"), "HARDWARE_DRIVER_REQUIRED"
    return importlib.import_module("tools.fault_hardware")


def wav_file(path, pcm):
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        output.writeframes(pcm)
    return path


def arguments(tmp_path):
    return Namespace(
        hardware=True,
        satellite="assist_satellite.test",
        playback_sink="test-sink",
        wake_audio=wav_file(tmp_path / "wake.wav", bytes(3200)),
        ha_container="test-ha",
        turn_audio_archive=tmp_path / "archive",
    )


@pytest.mark.parametrize(
    "missing",
    ["satellite", "playback_sink", "wake_audio", "ha_container", "turn_audio_archive"],
)
def test_hardware_cli_requires_every_explicit_argument(missing, tmp_path, capsys):
    options = {
        "--satellite": "assist_satellite.test",
        "--playback-sink": "test-sink",
        "--wake-audio": str(tmp_path / "wake.wav"),
        "--ha-container": "test-ha",
        "--turn-audio-archive": str(tmp_path / "archive"),
    }
    options.pop("--" + missing.replace("_", "-"))
    argv = [
        "--hardware",
        "--output",
        str(tmp_path / "result.json"),
        "--token-file",
        "authentication.json",
        "--pipeline",
        "test",
        "--audio-root",
        str(tmp_path),
        "--temporary-agent-pipeline",
        *(value for pair in options.items() for value in pair),
    ]
    with pytest.raises(SystemExit) as error:
        fault_runner.main(argv)
    assert error.value.code == 2, "MISSING_HARDWARE_ARGUMENT_REFUSED"
    assert "hardware requires" in capsys.readouterr().err, "EXPLICIT_ARGUMENT_ERROR"


@pytest.mark.parametrize("location", ["inside", "outside", "symlink"])
@pytest.mark.parametrize("check", [False, True])
def test_hardware_cli_keeps_output_outside_repository(
    tmp_path, monkeypatch, capsys, location, check
):
    root = tmp_path / "repository"
    reports = root / "docs/reports"
    reports.mkdir(parents=True)
    link = tmp_path / "linked-reports"
    link.symlink_to(reports, target_is_directory=True)
    output = {
        "inside": reports / "trial.json",
        "outside": tmp_path / "trial.json",
        "symlink": link / "trial.json",
    }[location]
    monkeypatch.setattr(fault_runner, "ROOT", root)
    calls = []

    async def run(args):
        calls.append(args.output)
        return {"qualification": {"sufficient": True, "eligible": 1, "candidates": 1}}

    monkeypatch.setattr(fault_runner, "run", run)
    argv = [
        "--hardware",
        "--qualify-only",
        "--satellite",
        "assist_satellite.test",
        "--playback-sink",
        "test-sink",
        "--wake-audio",
        str(tmp_path / "wake.wav"),
        "--ha-container",
        "test-ha",
        "--turn-audio-archive",
        str(tmp_path / "archive"),
        "--token-file",
        "unused",
        "--pipeline",
        "test",
        "--audio-root",
        str(tmp_path),
        "--temporary-agent-pipeline",
        "--output",
        str(output),
        *(["--check"] if check else []),
    ]
    status = fault_runner.main(argv)
    text = capsys.readouterr().out
    if location == "outside":
        assert status == 0, "EXTERNAL_HARDWARE_OUTPUT_ALLOWED"
        assert calls == [output]
    else:
        assert status == 1, "HARDWARE_REPOSITORY_OUTPUT_REFUSED"
        assert "HARDWARE_OUTPUT_IN_REPOSITORY" in text, "NAMED_HARDWARE_OUTPUT_ERROR"
        assert calls == [], "HARDWARE_OUTPUT_REFUSED_BEFORE_RUN"
    assert not output.exists()


async def test_hardware_run_refuses_repository_output_before_preflight(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(fault_runner, "ROOT", tmp_path)
    monkeypatch.setattr(
        hardware_module(),
        "Hardware",
        Mock(side_effect=AssertionError("HARDWARE_OUTPUT_REFUSED_BEFORE_PREFLIGHT")),
    )
    args = Namespace(
        output=tmp_path / "docs/reports/trial.json",
        simulate=False,
        hardware=True,
        check=True,
    )
    with pytest.raises(ValueError, match="HARDWARE_OUTPUT_IN_REPOSITORY"):
        await fault_runner.run(args)


@pytest.mark.parametrize("location", ["inside", "outside", "symlink"])
def test_simulated_output_rule_stays_external(tmp_path, monkeypatch, location):
    root = tmp_path / "repository"
    root.mkdir()
    link = tmp_path / "linked-repository"
    link.symlink_to(root, target_is_directory=True)
    monkeypatch.setattr(fault_runner, "ROOT", root)
    output = {
        "inside": root / "trial.json",
        "outside": tmp_path / "trial.json",
        "symlink": link / "trial.json",
    }[location]
    if location == "outside":
        fault_runner.validate_output(output, simulated=True, check=True)
    else:
        with pytest.raises(ValueError, match="SIMULATED_OUTPUT_IN_REPOSITORY"):
            fault_runner.validate_output(output, simulated=True, check=True)


@pytest.fixture
def satellite_bench(tmp_path):
    calls = []
    states = {
        "assist_satellite.test": "idle",
        "switch.mute": "off",
        "select.pipeline": "Original",
    }
    registry = [
        {"entity_id": entity, "device_id": "physical", "translation_key": key}
        for entity, key in (
            ("assist_satellite.test", None),
            ("switch.mute", "microphone"),
            ("select.pipeline", "pipeline"),
        )
    ]

    async def command(kind, **fields):
        calls.append((kind, fields))
        if kind == "get_states":
            return [
                {"entity_id": entity, "state": value, "attributes": {}}
                for entity, value in states.items()
            ] + [
                {
                    "entity_id": "conversation.assist_live_short",
                    "attributes": {"virtual_device_id": "virtual"},
                }
            ]
        if kind == "config/entity_registry/list":
            return registry
        if kind == "assist_pipeline/device/list":
            return [{"device_id": "physical", "pipeline_entity": "select.pipeline"}]
        if kind == "assist_pipeline/pipeline/get":
            return {"id": "temporary", "name": "Temporary"}
        if kind == "conversation/process":
            return {"response": {"response_type": "action_done"}}
        if kind == "call_service":
            assert fields["domain"] == "select", "MUTE_NEVER_CHANGED"
            states[fields["target"]["entity_id"]] = fields["service_data"]["option"]
            return None
        raise AssertionError(kind)

    return hardware_module().Hardware(arguments(tmp_path)), command, states, calls


@pytest.mark.parametrize("muted", ["on", "unavailable", "unknown"])
async def test_muted_or_unknown_satellite_refused_without_change(
    satellite_bench, muted
):
    hardware, command, states, calls = satellite_bench
    states["switch.mute"] = muted
    with pytest.raises(ValueError, match="microphone"):
        await hardware.preflight(command)
    assert not any(kind == "call_service" for kind, _ in calls), "MUTED_NO_CHANGES"


@pytest.mark.parametrize("outcome", ["success", "error", "cancel", "select-error"])
async def test_satellite_pipeline_restore_on_every_path(satellite_bench, outcome):
    hardware, command, states, calls = satellite_bench
    await hardware.preflight(command)
    result = {}

    async def select_command(kind, **fields):
        value = await command(kind, **fields)
        if (
            outcome == "select-error"
            and kind == "call_service"
            and fields["service_data"]["option"] == "Temporary"
        ):
            raise ValueError("select failed after apply")
        return value

    async def execute():
        async with hardware.selected(select_command, "temporary", result):
            assert states["select.pipeline"] == "Temporary"
            if outcome == "error":
                raise ValueError("synthetic error")
            if outcome == "cancel":
                raise asyncio.CancelledError

    if outcome == "success":
        await execute()
    else:
        with pytest.raises(
            asyncio.CancelledError if outcome == "cancel" else ValueError
        ):
            await execute()
    assert states["select.pipeline"] == "Original", "PIPELINE_RESTORED_ON_ERROR"
    assert result["satellite_pipeline_restored"] is True, "RESTORE_READ_BACK"
    assert calls[-1][0] == "get_states", "RESTORE_NOT_ONLY_REQUESTED"


def hardware_row():
    row = trial()
    row.update(
        scope="hardware",
        hardware_invalid_reason=None,
        correlation={"offset_samples": 23000, "complete": True},
        server_audio_samples=47000,
        server_audio_last_chunk_samples=320,
        final_observed_utc_ns=3_000_000_000,
        fault_requested_utc_ns=4_000_000_000,
        fault_stopped_utc_ns=5_000_000_000,
        satellite_reply_idle_utc_ns=20_000_000_000,
    )
    row["events"].append({"stage": "stt-end", "t_utc_ns": 2_000_000_000})
    row["events"].append({"stage": "run-end", "t_utc_ns": 20_000_000_000})
    return row


def test_playback_failure_cannot_pass_with_healthy_trial_evidence():
    row = hardware_row()
    row["stage"] = "after-final"
    set_reasons(row, "after-final")
    assert fault_runner.trial_status(row) == "passed"
    row["failures"] = ["PLAYBACK_FAILED"]
    assert fault_runner.trial_status(row) == "failed", "HARDWARE_PLAYBACK_FAILURE_VETO"


@pytest.mark.parametrize("stopped_ns", [20_000_000_000, 20_000_000_001])
def test_after_final_stop_must_complete_before_reply_end(stopped_ns):
    row = hardware_row()
    row["stage"] = "after-final"
    set_reasons(row, "after-final")
    row.update(
        final_observed_utc_ns=3_000_000_000,
        fault_requested_utc_ns=4_000_000_000,
        fault_stopped_utc_ns=stopped_ns,
    )
    assert fault_runner.trial_status(row) == "invalid_injection", (
        "STOP_BEFORE_REPLY_END"
    )
    assert row["hardware_invalid_reason"] == "after_final_stop_order"


def test_after_final_ha_timestamp_conversion_keeps_exact_microseconds():
    assert hardware_module().event_ns(
        {"timestamp": "2026-01-01T02:00:00.000001+02:00"}
    ) == (1_767_225_600_000_001_000)


@pytest.mark.parametrize("canceled", [0, 1])
async def test_timer_cleanup_checks_virtual_owner_and_cancellation(
    satellite_bench, canceled
):
    hardware, command, _, _ = satellite_bench
    await hardware.preflight(command)
    hardware.observe_timer(
        {
            "device_id": hardware.device_id,
            "response_type": "action_done",
            "selected_intent": {"name": "HassStartTimer"},
            "operations": [
                {
                    "service": "timer.started",
                    "arguments": {"seconds": 60},
                    "t_monotonic_ns": time.monotonic_ns(),
                }
            ],
        }
    )
    targets = []

    async def cancel(kind, **fields):
        if kind == "get_states":
            return await command(kind, **fields)
        targets.append(fields["device_id"])
        return {
            "response": {
                "response_type": "action_done",
                "speech_slots": {"canceled": canceled},
            }
        }

    if canceled:
        await hardware.cancel_timers(cancel)
    else:
        with pytest.raises(
            hardware_module().TimerCancelError, match="timer_cancel_failed"
        ):
            await hardware.cancel_timers(cancel)
    assert targets == ["virtual"], "CANCEL_ON_VIRTUAL_DEVICE"


@pytest.mark.parametrize(
    "sent,last,expected",
    [(47000, 320, (23680, 24000)), (23000, 0, (0, 0))],
)
def test_fault_interval_subtracts_correlation_offset(sent, last, expected):
    hardware = hardware_module()
    assert hardware.fault_interval(sent, last, 23000) == expected, "OFFSET_REQUIRED"


@pytest.mark.parametrize(
    "sent,last",
    [(True, 0), (-1, 0), (10, 11), (10, -1), (10, None)],
)
def test_unknown_sample_interval_is_unavailable(sent, last):
    assert hardware_module().fault_interval(sent, last, 1) is None


@pytest.mark.parametrize(
    "interval,expected",
    [
        ((16000, 16320), "verified"),
        ((31679, 31999), "verified"),
        ((15999, 16320), "invalid_injection"),
        ((31680, 32000), "invalid_injection"),
    ],
)
def test_hardware_window_checks_both_interval_edges(interval, expected):
    row = hardware_row()
    row.update(
        server_audio_samples=23000 + interval[1],
        server_audio_last_chunk_samples=interval[1] - interval[0],
        fault_stopped_audio_sample=24000,
    )
    assert fault_runner.injection_status(row) == expected, "WHOLE_INTERVAL_IN_WINDOW"


@pytest.mark.parametrize("reason", ["no_wake", "early_end", "fault_outside_window"])
def test_invalid_try_is_replaced_without_reading_outcome(reason):
    for correct in (True, False):
        row = hardware_row()
        row["hardware_invalid_reason"] = reason
        if not correct:
            row["recognized_transcript"] = "wrong command"
        assert fault_runner.injection_status(row) == "invalid_injection", (
            "OUTCOME_BLIND_HARDWARE_REPLACEMENT"
        )


def test_missing_correlation_is_not_a_success_or_replacement():
    row = hardware_row()
    row["correlation"] = None
    assert fault_runner.injection_status(row) == "unavailable", "MISSING_PROOF_FAILS"
    assert not fault_runner.acceptable(row)


@pytest.mark.parametrize("stage", fault_runner.STAGES)
@pytest.mark.parametrize("correct", [True, False])
def test_incomplete_correlation_is_invalid_and_requires_replacement(stage, correct):
    row = hardware_row()
    row["stage"] = stage
    row["correlation"]["complete"] = False
    if not correct:
        row["recognized_transcript"] = "wrong command"
    assert fault_runner.injection_status(row) == "invalid_injection", (
        "CORRELATION_REQUIRES_REPLACEMENT"
    )
    assert row["hardware_invalid_reason"] == "correlation_unavailable"
    assert not fault_runner.acceptable(row)


def test_hardware_acceptance_uses_media_interval_not_host_fault_sample():
    row = hardware_row()
    row["fault_stopped_audio_sample"] = 999999
    assert fault_runner.acceptable(row), "HARDWARE_MEDIA_POSITION_IS_AUTHORITATIVE"


@pytest.mark.parametrize("stage", fault_runner.STAGES)
@pytest.mark.parametrize("correct", [True, False])
def test_complete_correlation_keeps_existing_grading(stage, correct):
    row = hardware_row()
    row["stage"] = stage
    set_reasons(row, stage)
    if stage == "pause":
        row["server_audio_samples"] = 63000
    if not correct:
        row["recognized_transcript"] = "wrong command"
    assert fault_runner.injection_status(row) == "verified", "COMPLETE_NOT_REPLACED"
    assert fault_runner.trial_status(row) == ("passed" if correct else "failed"), (
        "COMPLETE_CORRELATION_KEEPS_GRADING"
    )


@pytest.mark.parametrize("fallback", ["tts", "stt", "error"])
def test_hardware_after_final_uses_own_stt_cause_and_requires_complete_reply(fallback):
    row = hardware_row()
    row.update(
        stage="after-final",
        failure_cause=None,
        fallback_reasons_after={"health_error": 1},
        fallback_reasons_delta={"health_error": 1},
        tts_failure_cause="health_error" if fallback == "tts" else None,
    )
    row["fallback_turns"][0]["destinations"] = (
        [{"part": fallback + "_fallback", "fallback_reason": "health_error"}]
        if fallback in ("tts", "stt")
        else []
    )
    if fallback == "stt":
        row["failure_cause"] = "health_error"
    if fallback == "error":
        row["fallback_reasons_after"] = {}
        row["fallback_reasons_delta"] = {}
        row["events"].insert(1, {"stage": "error", "data": {"code": "tts_failed"}})
    assert fault_runner.acceptable(row) is (fallback == "tts"), {
        "tts": "AFTER_FINAL_TTS_FALLBACK_IS_CORRECT",
        "stt": "AFTER_FINAL_STT_FALLBACK_IS_INCORRECT",
        "error": "REPLY_ERROR_FAILS_HARDWARE_TRIAL",
    }[fallback]


@pytest.mark.parametrize("aggregate", [None, {}, {"unrelated": 17}])
def test_hardware_uses_own_turn_cause_even_if_aggregate_is_unavailable(aggregate):
    row = hardware_row()
    row.update(
        fallback_reasons_before=aggregate,
        fallback_reasons_after=aggregate,
        fallback_reasons_delta=aggregate,
    )
    assert fault_runner.acceptable(row), "HARDWARE_AGGREGATE_IS_NOT_CAUSE_EVIDENCE"


def test_correlation_and_early_turn_detection():
    hardware = hardware_module()
    rng = random.Random(1379)
    source = [rng.randrange(-12000, 12000) for _ in range(12000)]
    reference = struct.pack("<12000h", *source)
    recording = bytes(1379 * 2) + struct.pack("<12000h", *[-n for n in source])
    result = hardware.correlate(recording + bytes(2000), reference)
    assert abs(result["offset_samples"] - 1379) <= 4, "CORRELATION_KNOWN_OFFSET"
    assert result["complete"] is True, "FULL_RECORDING_FOUND"
    early = hardware.correlate(recording[:-6000], reference)
    assert early["complete"] is False, "EARLY_END_IS_INVALID"
    assert (
        hardware.correlate(bytes(len(recording)), reference)["offset_samples"] is None
    )


async def test_per_trial_baseline_uses_archived_turn_not_source(tmp_path, monkeypatch):
    hardware = hardware_module().Hardware(arguments(tmp_path))
    pcm = struct.pack("<100h", *range(100))
    path = wav_file(tmp_path / "turn.wav", pcm)
    row = hardware_row()
    row["turn_audio"] = {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    label = {"id": "test", "audio_sha256": "a" * 64}
    calls = []

    async def baselines(*args, **kwargs):
        calls.append(args)
        assert args[4] == pcm, "BASELINE_ON_TURN_AUDIO_NOT_SOURCE"
        assert args[3]["audio_sha256"] == row["turn_audio"]["sha256"]
        return copy.deepcopy(trial()["baselines"])

    monkeypatch.setattr(fault_runner, "collect_baselines", baselines)
    await hardware.baselines(
        None,
        tmp_path / "auth",
        "pipeline",
        label,
        b"source",
        {},
        None,
        row,
        "sensor.turn",
    )
    assert len(calls) == 1, "BASELINE_EACH_TRIAL"
    assert row["source_audio_sha256"] == label["audio_sha256"]
    assert row["audio_sha256"] == row["turn_audio"]["sha256"]


async def test_archive_copy_is_private_hashed_and_never_deletes(tmp_path):
    hardware = hardware_module().Hardware(arguments(tmp_path))
    source = wav_file(tmp_path / "retained-source.wav", bytes(1000))
    payload = source.read_bytes()
    calls = []

    class Docker:
        async def docker(self, *args):
            calls.append(args)
            if args[0] == "cp":
                __import__("pathlib").Path(args[2]).write_bytes(payload)
                return ""
            assert args[0] == "exec", "ARCHIVE_COPY_NEVER_DELETE"
            return hashlib.sha256(payload).hexdigest()

    record = await hardware.archive(
        Docker(),
        "/config/pipeline_recordings/device/pipeline/1/01_stt-test.wav",
        "turn-id",
        "run-id",
    )
    archived = __import__("pathlib").Path(record["path"])
    assert archived.read_bytes() == payload, "ARCHIVE_COPY_COMPLETE"
    assert archived.stat().st_mode & 0o777 == 0o600, "ARCHIVE_MODE_600"
    assert archived.parent.stat().st_mode & 0o777 == 0o700, "ARCHIVE_PRIVATE"
    assert record["sha256"] == hashlib.sha256(payload).hexdigest()
    assert source.read_bytes() == payload, "SOURCE_AUDIO_RETAINED"
    assert all(args[0] in ("exec", "cp") for args in calls), "ARCHIVE_COPY_NEVER_DELETE"


def test_installed_ha_debug_list_get_and_satellite_contract():
    from homeassistant.components.assist_pipeline import websocket_api
    from homeassistant.components.assist_pipeline.models import (
        PipelineEvent,
        PipelineEventType,
    )
    from homeassistant.components.assist_pipeline.runtime import KEY_ASSIST_PIPELINE

    event = PipelineEvent(
        PipelineEventType.RUN_START, {"satellite_id": "assist_satellite.test"}
    )
    hass = SimpleNamespace(
        data={
            KEY_ASSIST_PIPELINE: SimpleNamespace(
                pipeline_debug={
                    "pipeline": {
                        "run-id": SimpleNamespace(
                            timestamp="2026-01-01T00:00:00+00:00", events=[event]
                        )
                    },
                }
            )
        }
    )
    connection = Mock()
    connection.user.is_admin = True
    websocket_api.websocket_list_runs(
        hass, connection, {"id": 1, "pipeline_id": "pipeline"}
    )
    response = connection.send_result.call_args.args[1]
    assert response["pipeline_runs"][0]["pipeline_run_id"] == "run-id", (
        "DEBUG_RUN_ID_CONTRACT"
    )
    websocket_api.websocket_get_run(
        hass,
        connection,
        {"id": 2, "pipeline_id": "pipeline", "pipeline_run_id": "run-id"},
    )
    assert connection.send_result.call_args.args[1] == {"events": [event]}, (
        "DEBUG_EVENTS_CONTRACT"
    )
    import inspect

    from homeassistant.components.assist_pipeline.run import PipelineRun

    source = inspect.getsource(PipelineRun.start)
    assert 'data["satellite_id"] = satellite_id' in source, (
        "DEBUG_SATELLITE_ID_CONTRACT"
    )


@pytest.mark.parametrize(
    "outcome",
    [
        "valid",
        "low-peak",
        "low-ratio",
        "window-disagreement",
        "no-wake",
        "early",
        "ambiguous-file",
        "ambiguous-run",
        "wrong-satellite",
        "missing-turn",
        "already-ended",
    ],
)
@pytest.mark.parametrize("stage", ["before", "speech", "pause", "after-final"])
async def test_hardware_trial_links_ids_and_keeps_continuous_audio(
    tmp_path, monkeypatch, outcome, stage
):
    module = hardware_module()
    hardware = module.Hardware(arguments(tmp_path))
    hardware.device_id = "physical"
    hardware.pipeline_name = "Temporary"
    hardware.mute_entity = "switch.mute"
    hardware.delay_samples = [0.1]
    state = {"played": False, "ended": False, "gets": 0, "archives": 0}
    late_poll = stage == "after-final" and outcome == "already-ended"
    records = asyncio.Queue()
    original_sleep = asyncio.sleep
    source = struct.pack("<1200h", *[n % 100 for n in range(1200)])
    turn = wav_file(tmp_path / "captured.wav", bytes(400) + source + bytes(400))
    calls = []
    timestamps = {}

    async def pause(_):
        await original_sleep(0)

    async def command(kind, **fields):
        await original_sleep(0)
        if kind == "get_states":
            return [
                {"entity_id": "switch.mute", "state": "off"},
                {"entity_id": "assist_satellite.test", "state": "idle"},
                {
                    "entity_id": "sensor.turn",
                    "attributes": {
                        "turn_type": "voice",
                        "turn_id": "turn-new"
                        if state["ended"] and outcome != "missing-turn"
                        else "previous",
                    },
                },
            ]
        if kind.endswith("/list"):
            ids = ["old"]
            if state["played"] and outcome != "no-wake":
                ids += ["run-new"]
                if outcome == "ambiguous-run":
                    ids += ["other-new"]
            return {"pipeline_runs": [{"pipeline_run_id": value} for value in ids]}
        if kind.endswith("/get"):
            assert fields["pipeline_run_id"] == "run-new", "DEBUG_FETCH_BY_RUN_ID"
            state["gets"] += 1
            events = [
                {
                    "type": "run-start",
                    "data": {
                        "satellite_id": "assist_satellite.other"
                        if outcome == "wrong-satellite"
                        else hardware.satellite
                    },
                },
                {"type": "stt-start"},
                {
                    "type": "stt-end",
                    "data": {"stt_output": {"text": "test transcript"}},
                },
            ]
            if state["gets"] > 1 or late_poll:
                state["ended"] = True
                events += [{"type": "intent-end"}, {"type": "run-end"}]
                await records.put(
                    {
                        "event": {
                            "event_type": "assist_live_test_record",
                            "data": {
                                "turn_id": "turn-new",
                                "device_id": "physical",
                                "recognized_transcript": "test transcript",
                                "completed": True,
                                "selected_intent": {"name": "Test", "slots": {}},
                                "operations": [],
                            },
                        }
                    }
                )
                await original_sleep(0)
            return {
                "events": [
                    {
                        "timestamp": timestamps.setdefault(
                            event["type"], datetime.now(UTC).isoformat()
                        ),
                        **event,
                    }
                    for event in events
                ]
            }
        raise AssertionError(kind)

    @asynccontextmanager
    async def control(*_):
        yield command

    class Socket:
        first = True

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def send_json(self, _):
            pass

        async def receive_json(self):
            if self.first:
                self.first = False
                return {"success": True}
            return await records.get()

    async def connect(*_):
        return Socket()

    class Process:
        returncode = 0

    async def play(*args, **kwargs):
        state["played"] = True
        path = Path(args[-1])
        assert module.read_pcm(path) == hardware.wake + source, "WAKE_AND_CLIP_NO_GAP"
        calls.append("play")
        return Process()

    class Server:
        async def stop(self):
            if stage == "after-final":
                assert state["gets"] >= 1, "AFTER_FINAL_USES_PUBLIC_FINAL"
                asyncio.get_running_loop().call_soon(
                    records.put_nowait,
                    {
                        "event": {
                            "event_type": "state_changed",
                            "time_fired": datetime.fromtimestamp(
                                time.time() + 1, UTC
                            ).isoformat(),
                            "data": {
                                "entity_id": hardware.satellite,
                                "old_state": {"state": "responding"},
                                "new_state": {"state": "idle"},
                            },
                        }
                    },
                )
            calls.append("stop")

        async def restore(self):
            calls.append("restore")

    async def snapshot(*_):
        return {
            "fallback_reasons": {},
            "turns": [{"turn_id": "turn-new", "destinations": []}],
        }

    async def files(*_):
        if not state["ended"]:
            return {"old.wav"}
        return {
            "old.wav",
            "new.wav",
            *(["other.wav"] if outcome == "ambiguous-file" else []),
        }

    async def archive(server, path, turn_id, run_id):
        assert (path, turn_id, run_id) == ("new.wav", "turn-new", "run-new"), (
            "ARCHIVE_LINKED_TO_BOTH_IDS"
        )
        state["archives"] += 1
        return {
            "path": str(turn),
            "sha256": hashlib.sha256(turn.read_bytes()).hexdigest(),
        }

    monkeypatch.setattr(fault_runner, "control_command", control)
    monkeypatch.setattr(fault_runner, "connect", connect)
    monkeypatch.setattr(fault_runner, "fallback_snapshot", snapshot)
    monkeypatch.setattr(module.asyncio, "sleep", pause)
    monkeypatch.setattr(module.asyncio, "create_subprocess_exec", play)
    monkeypatch.setattr(hardware, "files", files)
    monkeypatch.setattr(hardware, "archive", archive)
    monkeypatch.setattr(
        module,
        "correlate",
        lambda *_: {
            "offset_samples": 200,
            "complete": outcome
            not in ("early", "low-peak", "low-ratio", "window-disagreement"),
            "correlation": 0.178 if outcome == "low-peak" else 0.5,
            "second_peak_ratio": 1.1 if outcome == "low-ratio" else 2.0,
            "reference_samples": 1200,
        },
    )
    if outcome == "early":
        turn = wav_file(tmp_path / "early.wav", bytes(500))
    row = await hardware.trial(
        None,
        tmp_path / "auth",
        "pipeline",
        {
            "id": "clip",
            "audio_sha256": "a" * 64,
            "alignment_words": [{"start_sample": 16000, "end_sample": 32000}],
            "pause_start_sample": 32000,
            "pause_end_sample": 48000,
        },
        source,
        stage,
        Server(),
        stop_latency_seconds=0.1,
        stop_margin_seconds=0.02,
        sensor="sensor.turn",
    )
    assert calls[-1] == "restore", "SERVER_RESTORED_EVERY_TRIAL"
    assert list(hardware.directory.glob("*-playback.wav")), "PLAYBACK_AUDIO_RETAINED"
    if outcome in ("low-peak", "low-ratio", "window-disagreement"):
        assert row["hardware_invalid_reason"] == "correlation_unavailable", (
            "DRIVER_PRESERVES_CORRELATION_CAUSE"
        )
        assert fault_runner.injection_status(row) == "invalid_injection"
    elif outcome in ("valid", "early", "already-ended"):
        assert row["turn_id"] == "turn-new", "TURN_FROM_SENSOR_NOT_TIME"
        assert row["pipeline_run_id"] == "run-new"
        assert state["archives"] == 1, "TURN_COPIED_IMMEDIATELY"
        if late_poll:
            assert "stop" in calls, "POLL_CAN_SEE_PIPELINE_END_FIRST"
            assert row["hardware_invalid_reason"] is None
            return
        assert (calls.index("stop") < calls.index("play")) is (stage == "before"), (
            "HARDWARE_STOP_ORDER"
        )
        assert row["action_trace_complete"], "OPERATION_RECORD_LINKED_BY_TURN"
        assert row["hardware_invalid_reason"] == (
            "early_end" if outcome == "early" else None
        )
    elif outcome == "no-wake":
        assert row["hardware_invalid_reason"] == "no_wake", "NO_WAKE_INVALID"
    else:
        assert state["archives"] == 0, "AMBIGUOUS_IDENTITY_REFUSED"
        assert fault_runner.injection_status(row) == "unavailable", (
            "AMBIGUOUS_UNAVAILABLE"
        )


@pytest.mark.parametrize(
    "reason",
    ["no_wake", "early_end", "fault_outside_window", "correlation_unavailable", None],
)
@pytest.mark.parametrize("correct", [True, False])
@pytest.mark.parametrize("recover", [True, False])
async def test_hardware_invalid_replacement_uses_shared_three_attempt_loop(
    tmp_path, monkeypatch, reason, correct, recover
):
    module = hardware_module()
    label = {"id": "test", "split": "held_out", "audio_sha256": "a" * 64}
    calls = []

    class Hardware:
        device_id = "physical"
        delay_samples = []

        def __init__(self, _):
            self.timer_cancel_calls = []

        async def preflight(self, _):
            pass

        async def cancel_timers(self, _):
            pass

        @asynccontextmanager
        async def selected(self, *_):
            yield

        async def trial(self, *args, **kwargs):
            qualification = args[5] == "qualification"
            if not qualification:
                calls.append(args[3]["id"])
            row = hardware_row()
            row.update(
                stage="qualification" if qualification else "before",
                label=trial()["label"],
                hardware_invalid_reason=(
                    None
                    if qualification
                    or (recover and len(calls) > 1)
                    or reason == "correlation_unavailable"
                    else reason
                ),
                failure_messages=[],
            )
            if (
                not qualification
                and reason == "correlation_unavailable"
                and not (recover and len(calls) > 1)
            ):
                row["correlation"]["complete"] = False
            if not correct:
                row["recognized_transcript"] = "wrong command"
            row["failures"] = []
            return row

        async def baselines(self, *args):
            for baseline in args[7]["baselines"].values():
                baseline["evidence"] = trial()

    @asynccontextmanager
    async def control(*_):
        yield None

    @asynccontextmanager
    async def temporary(*_, **__):
        yield "temporary", "virtual", "sensor.turn"

    async def restore(*_):
        pass

    async def latency(*_):
        return 0.1

    async def engines(*_):
        return trial()["stt_engines"]

    token = tmp_path / "auth.json"
    token.write_text('{"token":"synthetic"}')
    monkeypatch.setattr(module, "Hardware", Hardware)
    monkeypatch.setattr(fault_runner, "load_corpus", lambda _: [label])
    monkeypatch.setattr(fault_runner, "audio_input", lambda *_: b"source")
    monkeypatch.setattr(fault_runner, "control_command", control)
    monkeypatch.setattr(fault_runner, "temporary_pipeline", temporary)
    monkeypatch.setattr(fault_runner, "baseline_engines", engines)
    monkeypatch.setattr(fault_runner.TestServer, "restore", restore)
    monkeypatch.setattr(fault_runner.TestServer, "measure_stop_latency", latency)
    result = await fault_runner.run(
        Namespace(
            hardware=True,
            output=tmp_path / "result.json",
            simulate=False,
            check=True,
            labels=tmp_path / "labels.jsonl",
            native_matrix=None,
            stages="before",
            each=1,
            audio_root=tmp_path,
            token_file=token,
            temporary_agent_pipeline=True,
            pipeline="source",
        )
    )
    count = (2 if recover else 3) if reason else 1
    assert calls == ["test"] * count, "HARDWARE_ATTEMPT_CAP_THREE"
    assert len(result["attempts"]) == count, "HARDWARE_INVALID_ATTEMPTS_RETAINED"
    assert len(result["trials"]) == 1, "HARDWARE_ONE_SLOT"
    assert result["trials"][0]["status"] == (
        "unavailable" if reason and not recover else "failed"
    ), "HARDWARE_EXHAUSTION_UNAVAILABLE_OR_VALID_FAILURE_NOT_REPLACED"
    if reason == "correlation_unavailable":
        assert result["attempts"][0]["status"] == "invalid_injection", (
            "CORRELATION_INVALID_ATTEMPT"
        )
        assert result["attempts"][0]["hardware_invalid_reason"] == reason
        if not recover:
            assert result["trials"][0]["hardware_invalid_reason"] == reason, (
                "CORRELATION_EXHAUSTION_CAUSE"
            )
    assert not result["faults"]["passed"], "HARDWARE_UNAVAILABLE_FAILS_GATE"
    assert result["trials"][0].get("failure_messages"), "UNSUCCESSFUL_ROW_HAS_CAUSE"


def test_calibration_accumulates_media_counts_and_does_not_use_before_stop(tmp_path):
    hardware = hardware_module().Hardware(arguments(tmp_path))
    row = hardware_row()
    row.update(
        stage="speech",
        audio_started_monotonic=10,
        fault_stopped_monotonic=12.6,
        playback_launch_utc_ns=10_000_000_000,
        events=[{"stage": "stt-start", "t_utc_ns": 10_200_000_000}],
    )
    hardware.calibrate(row)
    expected = 2.6 - len(hardware.wake) / 32000 - (23680 + 24000) / 32000
    assert hardware.delay_samples == pytest.approx([expected]), (
        "CALIBRATION_FROM_MEDIA_POSITION"
    )
    row.update(
        stage="before",
        fault_stopped_monotonic=3,
        server_audio_samples=0,
        server_audio_last_chunk_samples=0,
    )
    hardware.calibrate(row)
    bootstrap = 0.2 + 23000 / 16000 - len(hardware.wake) / 32000
    assert hardware.delay_samples == pytest.approx([expected, bootstrap]), (
        "BEFORE_STOP_NOT_MEDIA_CLOCK"
    )
    assert statistics.median(hardware.delay_samples) == pytest.approx(
        (expected + bootstrap) / 2
    ), "ALL_DELAY_SAMPLES_ACCUMULATE"


def cancel_fakes(tmp_path, monkeypatch):
    """Install the fakes for one hardware fault run and return their state."""
    module = hardware_module()
    from tools.probe_pipelines import pipeline_fields

    original_sleep = asyncio.sleep
    pcm = struct.pack("<1200h", *[n % 100 for n in range(1200)])
    clip = wav_file(tmp_path / "clip.wav", pcm)
    label = {
        "id": "test",
        "split": "held_out",
        "audio_path": "clip.wav",
        "audio_sha256": hashlib.sha256(clip.read_bytes()).hexdigest(),
        "alignment_words": [{"start_sample": 16000, "end_sample": 17600}],
        "pause_start_sample": 32000,
        "pause_end_sample": 33600,
    }
    state = {
        "pipelines": [{"id": "source", **pipeline_fields("stt.test", "tts.test")}],
        "selects": {"select.pipeline": "Original"},
        "commands": [],
        "server_running": True,
        "events": [],
        "server_stops": 0,
        "server_restores": 0,
        "playback": None,
        "playback_started": asyncio.Event(),
        "server_stopped": asyncio.Event(),
        "baseline_started": asyncio.Event(),
        "trial_finished": False,
        "delay_samples": [0.0],
        "gets": 0,
        "row": None,
        "stop_with": None,
        "satellite_state": lambda: "idle",
        "mute_state": lambda: "off",
        "pipeline_event_time": lambda _: "2026-01-01T00:00:00+00:00",
        "latency_unique_id": "satellite-a_last_turn_latency",
        "latency_device_id": "virtual-device",
        "latency_state": lambda: {
            "state": "unknown",
            "attributes": {
                "turn_type": "voice",
                "turn_id": "turn-new" if state["gets"] else "previous",
            },
        },
    }

    async def command(kind, **fields):
        state["commands"].append((kind, fields))
        if kind == "assist_pipeline/pipeline/list":
            return {
                "pipelines": copy.deepcopy(state["pipelines"]),
                "preferred_pipeline": "source",
            }
        if kind == "get_states":
            return [
                {
                    "entity_id": "conversation.assist_live_short",
                    "attributes": {"virtual_device_id": "virtual"},
                },
                {
                    "entity_id": "select.pipeline",
                    "state": state["selects"]["select.pipeline"],
                    "attributes": {},
                },
                {
                    "entity_id": "switch.mute",
                    "state": state["mute_state"](),
                    "attributes": {},
                },
                {
                    "entity_id": "assist_satellite.test",
                    "state": state["satellite_state"](),
                    "attributes": {},
                },
                {
                    "entity_id": "sensor.turn",
                    **state["latency_state"](),
                },
            ]
        if kind == "config/entity_registry/get" and fields == {
            "entity_id": "sensor.turn"
        }:
            return {
                "unique_id": state["latency_unique_id"],
                "device_id": state["latency_device_id"],
                "platform": "assist_live",
            }
        if kind == "config/entity_registry/list":
            return [
                {"entity_id": "stt.test", "device_id": "virtual-device"},
                {
                    "entity_id": "sensor.turn",
                    "device_id": "virtual-device",
                    "platform": "assist_live",
                },
                {"entity_id": "assist_satellite.test", "device_id": "physical"},
                {
                    "entity_id": "switch.mute",
                    "device_id": "physical",
                    "translation_key": "microphone",
                },
            ]
        if kind == "assist_pipeline/device/list":
            return [{"device_id": "physical", "pipeline_entity": "select.pipeline"}]
        if kind == "assist_pipeline/pipeline/create":
            created = {"id": "temporary", **fields}
            state["pipelines"].append(created)
            state["events"].append("create")
            return created
        if kind == "assist_pipeline/pipeline/delete":
            state["pipelines"] = [
                row for row in state["pipelines"] if row["id"] != fields["pipeline_id"]
            ]
            state["events"].append("delete")
            return None
        if kind == "assist_pipeline/pipeline/get":
            return {"id": fields["pipeline_id"], "name": "Temporary"}
        if kind == "conversation/process":
            return {"response": {"response_type": "action_done"}}
        if kind == "call_service":
            state["selects"][fields["target"]["entity_id"]] = fields["service_data"][
                "option"
            ]
            state["events"].append("select:" + fields["service_data"]["option"])
            return None
        if kind == "assist_pipeline/pipeline_debug/list":
            runs = [{"pipeline_run_id": "old"}]
            if state["trial_finished"] and state["playback"] is not None:
                runs.append({"pipeline_run_id": "run-new"})
            return {"pipeline_runs": runs}
        if kind == "assist_pipeline/pipeline_debug/get":
            events = [
                {
                    "type": "run-start",
                    "data": {"satellite_id": "assist_satellite.test"},
                },
                {"type": "stt-start"},
                {
                    "type": "stt-end",
                    "data": {"stt_output": {"text": "test transcript"}},
                },
            ]
            if state["gets"]:
                events += [{"type": "intent-end"}, {"type": "run-end"}]
            state["gets"] += 1
            return {
                "events": [
                    {
                        "timestamp": state["pipeline_event_time"](event["type"]),
                        **event,
                    }
                    for event in events
                ]
            }
        raise AssertionError(kind)

    class Socket:
        def __init__(self):
            self.mode = None
            self.first_event = True
            self.requests = asyncio.Queue()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def send_json(self, message):
            if message.get("type") == "subscribe_events":
                self.mode = "events"
                return
            await self.requests.put(message)

        async def receive_json(self):
            if self.mode == "events":
                if self.first_event:
                    self.first_event = False
                    return {"success": True}
                await asyncio.Event().wait()
            message = await self.requests.get()
            fields = {
                key: value
                for key, value in message.items()
                if key not in ("id", "type")
            }
            return {
                "id": message["id"],
                "success": True,
                "result": await command(message["type"], **fields),
            }

    class Playback:
        def __init__(self):
            self.returncode = None
            self.terminated = False
            self.waited = False

        def terminate(self):
            self.terminated = True

        async def wait(self):
            self.waited = True
            self.returncode = -15
            return self.returncode

    class Server:
        async def stop(self):
            state["events"].append("stop")
            state["server_stops"] += 1
            state["server_running"] = False
            state["server_stopped"].set()

        async def restore(self):
            state["events"].append("restore")
            state["server_restores"] += 1
            state["server_running"] = True

        async def measure_stop_latency(self):
            started = time.monotonic()
            try:
                await self.stop()
                return time.monotonic() - started
            finally:
                await self.restore()

        async def docker(self, *args):
            return "[]"

    async def connect(*args):
        return Socket()

    async def snapshot(*args):
        return {"fallback_reasons": {}, "turns": []}

    async def collect_baselines(*args, **kwargs):
        state["baseline_started"].set()
        await asyncio.Event().wait()

    async def create_subprocess_exec(*args, **kwargs):
        playback = Playback()
        state["playback"] = playback
        state["playback_started"].set()
        return playback

    async def fake_sleep(delay):
        # The pre-playback settle wait is skipped. Every other wait is real,
        # so the scheduled fault stop is still waiting when the run is stopped.
        if delay == 6.2:
            await original_sleep(0)
            return
        await original_sleep(delay)

    async def files(self, server):
        return {"old.wav", "new.wav"} if state["gets"] else {"old.wav"}

    async def archive(self, server, source, turn, run):
        path = wav_file(tmp_path / "archived.wav", bytes(1200) + pcm)
        return {
            "path": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "source": source,
            "turn_id": turn,
            "pipeline_run_id": run,
        }

    def correlate(*args):
        if state["stop_with"] is not None:
            raise state["stop_with"]
        return {
            "offset_samples": 200,
            "complete": True,
            "reference_samples": 1200,
        }

    monkeypatch.setattr(
        module.asyncio, "create_subprocess_exec", create_subprocess_exec
    )
    monkeypatch.setattr(module.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(module, "correlate", correlate)

    async def engines(*args, **kwargs):
        return {"server": "stt.test", "fallback": "stt.fallback"}

    monkeypatch.setattr(module.Hardware, "files", files)
    monkeypatch.setattr(module.Hardware, "archive", archive)
    monkeypatch.setattr(fault_runner, "connect", connect)
    monkeypatch.setattr(fault_runner, "fallback_snapshot", snapshot)
    monkeypatch.setattr(fault_runner, "collect_baselines", collect_baselines)
    monkeypatch.setattr(fault_runner, "baseline_engines", engines)
    monkeypatch.setattr(fault_runner, "TestServer", Server)

    token = tmp_path / "auth.json"
    token.write_text('{"token":"synthetic"}')
    state["token"] = token
    state["label"] = label
    state["pcm"] = pcm
    state["command"] = command
    state["server"] = Server
    return state


@pytest.fixture
def cancel_bench(tmp_path, monkeypatch):
    """Fakes for one hardware fault run that can be stopped at a named point."""
    module = hardware_module()
    state = cancel_fakes(tmp_path, monkeypatch)
    label = state["label"]
    pcm = state["pcm"]
    token = state["token"]
    command = state["command"]
    Server = state["server"]
    result = {}

    async def run(stage):
        hardware = module.Hardware(arguments(tmp_path))
        hardware.device_id = "physical"
        hardware.select_entity = "select.pipeline"
        hardware.mute_entity = "switch.mute"
        hardware.delay_samples = list(state["delay_samples"])
        async with fault_runner.temporary_pipeline(
            command, result, "source", cleanup_command=command
        ) as (pipeline, device_id, sensor):
            async with hardware.selected(command, pipeline, result):
                row = await hardware.trial(
                    None,
                    token,
                    pipeline,
                    label,
                    pcm,
                    stage,
                    Server(),
                    stop_latency_seconds=0.1,
                    stop_margin_seconds=0.02,
                    sensor=sensor,
                )
                state["row"] = row
                await hardware.baselines(
                    None,
                    token,
                    pipeline,
                    label,
                    pcm,
                    {"server": "stt.test", "fallback": "stt.fallback"},
                    Server(),
                    row,
                    sensor,
                )

    state["run"] = run
    return state


@pytest.fixture
def run_bench(tmp_path, monkeypatch):
    """The same fakes, with the full fault runner call as the run under test."""
    state = cancel_fakes(tmp_path, monkeypatch)
    labels = tmp_path / "labels.jsonl"
    labels.write_text(json.dumps(state["label"]) + "\n")

    async def run(stage, each=1):
        options = Namespace(
            hardware=True,
            satellite="assist_satellite.test",
            playback_sink="test-sink",
            wake_audio=wav_file(tmp_path / "wake.wav", bytes(3200)),
            ha_container="test-ha",
            turn_audio_archive=tmp_path / "archive",
            output=tmp_path / "result.json",
            simulate=False,
            check=True,
            labels=labels,
            native_matrix=None,
            stages=stage,
            each=each,
            audio_root=tmp_path,
            token_file=state["token"],
            temporary_agent_pipeline=True,
            pipeline="source",
        )
        return await fault_runner.run(options)

    state["run"] = run
    state["output"] = tmp_path / "result.json"
    return state


@pytest.fixture
def qualified_run_bench(run_bench, monkeypatch):
    module = hardware_module()
    original_trial = module.Hardware.trial

    async def qualified_trial(self, *args, **kwargs):
        if args[5] != "qualification":
            return await original_trial(self, *args, **kwargs)
        row = hardware_row()
        row.update(label=trial()["label"], failures=[], failure_messages=[])
        for engine, baseline in row["baselines"].items():
            baseline["evidence"] = trial()
            baseline["engine_id"] = "stt.test" if engine == "server" else "stt.fallback"
        return row

    monkeypatch.setattr(module.Hardware, "trial", qualified_trial)
    return run_bench


@pytest.mark.parametrize(
    "cause,status,attempts",
    [
        ("INCORRECT_TRANSCRIPT_OR_OPERATIONS", "failed", 1),
        ("BASELINE_UNAVAILABLE", "unavailable", 1),
        ("no_wake", "invalid_injection", 3),
        ("early_end", "invalid_injection", 3),
        ("correlation_unavailable", "invalid_injection", 3),
        ("fault_outside_window", "invalid_injection", 3),
        ("satellite_not_idle", "unavailable", 1),
        ("PLAYBACK_FAILED", "failed", 1),
        ("PLAYBACK_FAILED", "unavailable", 1),
    ],
)
async def test_hardware_run_names_failure_without_changing_existing_causes(
    run_bench, monkeypatch, capsys, cause, status, attempts
):
    module = hardware_module()
    reason_field = (
        "hardware_invalid_reason"
        if status == "invalid_injection"
        else "unavailable_reason"
        if cause == "satellite_not_idle"
        else None
    )
    expected_failures = [] if reason_field else [cause]

    async def hardware_trial(self, *args, **kwargs):
        row = hardware_row()
        row.update(stage=args[5], failures=[], failure_messages=[])
        if args[5] == "qualification":
            for baseline in row["baselines"].values():
                baseline["evidence"] = hardware_row()
            return row
        from tests.test_fault_runner import set_reasons

        set_reasons(row, "after-final")
        row["recognized_transcript"] = "1 hour 3 minutes"
        row["baselines"]["server"]["transcript"] = "1 hour 30 minutes"
        if status == "unavailable":
            row["baselines"]["server"]["status"] = "unavailable"
        if cause == "correlation_unavailable":
            row["correlation"]["complete"] = False
        elif reason_field:
            row[reason_field] = cause
        elif cause == "PLAYBACK_FAILED":
            row["failures"] = [cause]
        return row

    async def baselines(self, *args):
        pass

    async def engines(*args):
        return trial()["stt_engines"]

    monkeypatch.setattr(module.Hardware, "trial", hardware_trial)
    monkeypatch.setattr(module.Hardware, "baselines", baselines)
    monkeypatch.setattr(fault_runner, "baseline_engines", engines)
    result = await run_bench["run"]("after-final")
    assert len(result["attempts"]) == attempts
    for row in result["attempts"]:
        assert row["status"] == status
        assert row["acceptable"] is False
        assert row["failures"] == expected_failures, (
            "HARDWARE_FAILURE_NAMES_EXACT_CAUSE"
        )
        if reason_field:
            assert row[reason_field] == cause, "HARDWARE_REASON_FIELD_RETAINED"
        expected_message = (
            "ValueError: [token]"
            if cause in ("correlation_unavailable", "fault_outside_window")
            else f"ValueError: {cause}"
        )
        assert row["failure_messages"] == [expected_message]
        assert "trial evidence or acceptance unavailable" not in str(
            row["failure_messages"]
        )
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        f"{status.upper()} hardware after-final 1 attempt {attempt}: "
        + ",".join(expected_failures)
        for attempt in range(1, attempts + 1)
    ], "HARDWARE_CONSOLE_CAUSES_UNCHANGED"
    if status == "invalid_injection":
        replacement = result["trials"][0]
        assert replacement["status"] == "unavailable"
        assert replacement["attempt"] == fault_runner.MAX_SLOT_ATTEMPTS
        assert replacement[reason_field] == cause
        assert replacement["failures"] == ["FAULT_ATTEMPTS_EXHAUSTED"], (
            "HARDWARE_EXHAUSTION_HAS_NO_TRANSCRIPT_CAUSE"
        )
        assert (
            replacement["failure_messages"]
            == result["attempts"][-1]["failure_messages"]
        )
    assert result["faults"]["stages"]["after-final"] == {
        "counted_trials": int(status == "failed"),
        "passed": 0,
        "failed": int(status == "failed"),
        "unavailable": int(status != "failed"),
        "invalid_attempts": attempts if status == "invalid_injection" else 0,
    }


async def stop_run(state, stage, wait_for, timeout=15):
    """Run one hardware fault run and cancel it when the named point is reached."""
    before = asyncio.all_tasks()
    task = asyncio.create_task(state["run"](stage))
    try:
        await asyncio.wait_for(wait_for.wait(), timeout)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0.05)
    return before


def assert_nothing_left_running(state, before):
    playback = state["playback"]
    assert playback is not None, "PLAYBACK_STARTED"
    assert playback.terminated, "PLAYBACK_TERMINATED_ON_CANCEL"
    assert playback.waited, "PLAYBACK_WAITED_ON_CANCEL"
    assert state["server_running"] is True, "SERVER_RUNNING_AFTER_CANCEL"
    assert [row["id"] for row in state["pipelines"]] == ["source"], (
        "TEMPORARY_PIPELINE_DELETED_ON_CANCEL"
    )
    assert state["selects"]["select.pipeline"] == "Original", (
        "SATELLITE_PIPELINE_RESTORED_ON_CANCEL"
    )
    assert not asyncio.all_tasks() - before, "NO_RUNNER_TASK_LEFT_PENDING"


async def test_cancel_during_playback_leaves_no_service_running(cancel_bench):
    state = cancel_bench
    before = await stop_run(state, "before", state["playback_started"])
    assert state["server_stops"] == 1, "SERVER_STOPPED_BEFORE_PLAYBACK"
    assert_nothing_left_running(state, before)


async def test_cancel_during_fault_injection_wait_leaves_no_service_running(
    cancel_bench,
):
    state = cancel_bench
    state["delay_samples"] = [30.0]
    before = await stop_run(state, "speech", state["playback_started"])
    await asyncio.sleep(0.05)
    assert state["server_stops"] == 0, "STOP_NOT_YET_INJECTED"
    assert_nothing_left_running(state, before)


async def test_cancel_after_server_stop_restores_the_server(cancel_bench):
    state = cancel_bench
    state["delay_samples"] = [0.0]
    before = await stop_run(state, "speech", state["server_stopped"])
    assert state["server_stops"] == 1, "SERVER_STOPPED_BEFORE_CANCEL"
    assert_nothing_left_running(state, before)


async def test_cancel_during_baseline_run_leaves_no_service_running(cancel_bench):
    state = cancel_bench
    state["trial_finished"] = True
    before = await stop_run(state, "before", state["baseline_started"])
    assert state["row"] is not None, "TRIAL_FINISHED_BEFORE_BASELINE"
    assert state["row"].get("turn_audio"), "TURN_AUDIO_ARCHIVED_BEFORE_BASELINE"
    assert_nothing_left_running(state, before)


class StopRun(BaseException):
    """A BaseException outside Exception, like a keyboard interrupt."""


async def test_base_exception_during_playback_leaves_no_service_running(cancel_bench):
    state = cancel_bench
    state["trial_finished"] = True
    state["stop_with"] = StopRun("synthetic stop")
    before = asyncio.all_tasks()
    task = asyncio.create_task(state["run"]("before"))
    try:
        with pytest.raises(StopRun):
            await task
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0.05)
    assert state["server_stops"] == 1, "SERVER_STOPPED_BEFORE_PLAYBACK"
    assert_nothing_left_running(state, before)


async def test_cancel_of_a_full_hardware_run_leaves_no_service_running(
    qualified_run_bench,
):
    state = qualified_run_bench
    before = asyncio.all_tasks()
    task = asyncio.create_task(state["run"]("before"))
    try:
        await asyncio.wait_for(state["playback_started"].wait(), 15)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0.05)
    assert task.cancelled(), "RUN_ENDS_WITH_CANCELLATION"
    # The last three actions of a cancelled hardware run are the select
    # restore, the temporary pipeline delete, and the restore of the outer
    # finally. The restore of the case cleanup comes before them.
    assert state["events"][-3:] == ["select:Original", "delete", "restore"], (
        "OUTER_SERVER_RESTORE_AFTER_RUN_CLEANUP"
    )
    assert state["server_restores"] == 4, "SERVER_RESTORE_COUNT"
    assert_nothing_left_running(state, before)
    written = json.loads(state["output"].read_text())
    assert written.get("restored_healthy") is True, "RESTORED_HEALTHY_AFTER_CANCEL"
    assert written.get("temporary_pipeline"), "TEMPORARY_PIPELINE_WAS_CREATED"


@pytest.fixture
def readiness_clock(tmp_path, monkeypatch):
    module = hardware_module()
    original_sleep = asyncio.sleep
    clock = SimpleNamespace(now=0.0, sleeps=[], polls=[])

    async def sleep(delay):
        clock.sleeps.append((clock.now, delay))
        clock.now += delay
        await original_sleep(0)

    monkeypatch.setattr(
        module,
        "time",
        SimpleNamespace(
            monotonic=lambda: clock.now,
            time_ns=lambda: 1_000_000_000_000 + int(clock.now * 1e9),
        ),
    )
    monkeypatch.setattr(module.asyncio, "sleep", sleep)
    return clock


@pytest.mark.parametrize(
    "busy_at", ["entry", "before-playback", "during-cooldown", "muted-cooldown"]
)
@pytest.mark.parametrize("stage", ["qualification", "baseline", "before"])
async def test_responding_satellite_waits_then_gets_full_cooldown(
    tmp_path, monkeypatch, readiness_clock, busy_at, stage
):
    state = cancel_fakes(tmp_path, monkeypatch)
    clock = readiness_clock
    original_sleep = asyncio.sleep

    async def sleep(delay):
        clock.sleeps.append((clock.now, delay))
        clock.now += delay
        await original_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    polls = 0

    def satellite_state():
        nonlocal polls
        polls += 1
        if busy_at == "muted-cooldown":
            return "idle"
        if busy_at == "during-cooldown":
            return "responding" if 6.2 <= clock.now < 8.2 else "idle"
        if busy_at == "before-playback" and polls == 1:
            return "idle"
        return "responding" if clock.now < 2 else "idle"

    state["satellite_state"] = satellite_state
    if busy_at == "muted-cooldown":
        state["mute_state"] = lambda: "on" if clock.now >= 6.2 else "off"
    state["trial_finished"] = True
    hardware = hardware_module().Hardware(arguments(tmp_path))
    hardware.device_id = "physical"
    hardware.mute_entity = "switch.mute"
    row = await hardware.trial(
        None,
        state["token"],
        "source",
        state["label"],
        state["pcm"],
        stage,
        state["server"](),
        sensor="sensor.turn",
        stop_latency_seconds=0.1,
        stop_margin_seconds=0.02,
    )
    if busy_at == "muted-cooldown":
        assert state["playback"] is None, "MUTE_CHECKED_AFTER_COOLDOWN"
        assert row["failure_messages"] == [
            "ValueError: satellite microphone muted or unknown"
        ], "COOLDOWN_MUTE_REASON_RETAINED"
        return
    expected_idle = 8.2 if busy_at == "during-cooldown" else 2.0
    assert state["playback"] is not None, "RESPONDING_WAIT_REACHES_PLAYBACK"
    assert row["audio_started_monotonic"] == pytest.approx(expected_idle + 6.2), (
        "FULL_COOLDOWN_AFTER_IDLE"
    )
    assert (expected_idle, 6.2) in clock.sleeps, "COOLDOWN_STARTS_AT_IDLE"
    assert row.get("idle_wait_seconds") == pytest.approx(2.0), "IDLE_WAIT_MEASURED"
    assert row.get("cooldown_started_utc_ns") == 1_000_000_000_000 + int(
        expected_idle * 1e9
    ), "COOLDOWN_START_MEASURED"
    assert row["pipeline_run_id"] == "run-new", "WAITED_ATTEMPT_RUNS"
    if stage == "qualification":
        assert hardware.delay_samples == [], "QUALIFICATION_NOT_CALIBRATION"


async def test_satellite_idle_timeout_names_reason_and_next_slot_runs(
    qualified_run_bench, monkeypatch, readiness_clock
):
    state, clock = qualified_run_bench, readiness_clock
    polls = 0
    timed_out = False

    def satellite_state():
        nonlocal polls, timed_out
        if state["selects"]["select.pipeline"] != "Temporary":
            return "idle"
        polls += 1
        if polls <= 1 or timed_out:
            return "idle"
        clock.polls.append(clock.now)
        if clock.now >= 30:
            timed_out = True
        return "responding"

    async def baselines(*_):
        pass

    state["satellite_state"] = satellite_state
    state["trial_finished"] = True
    monkeypatch.setattr(hardware_module().Hardware, "baselines", baselines)
    result = await state["run"]("before", each=2)
    first, second = result["trials"]
    assert first.get("unavailable_reason") == "satellite_not_idle", (
        "IDLE_TIMEOUT_NAMED_IN_ROW"
    )
    assert first["status"] == "unavailable", "IDLE_TIMEOUT_UNAVAILABLE"
    assert first["idle_wait_seconds"] == 30.0, "TIMED_OUT_IDLE_WAIT_MEASURED"
    assert first["cooldown_started_utc_ns"] is None, "NO_COOLDOWN_BEFORE_IDLE"
    assert clock.polls[-1] == 30, "IDLE_WAIT_BOUNDED_AT_THIRTY_SECONDS"
    assert len(clock.polls) == 121, "READINESS_POLLS_EVERY_QUARTER_SECOND"
    assert len(result["attempts"]) == 2, "IDLE_TIMEOUT_NOT_RETRIED_AS_INVALID"
    assert second.get("pipeline_run_id") == "run-new", "NEXT_SLOT_RUNS_AFTER_TIMEOUT"
    assert state["playback"] is not None, "NEXT_SLOT_PLAYS_AFTER_TIMEOUT"


async def test_mute_turns_on_during_idle_wait_raises_immediately(
    satellite_bench, monkeypatch, readiness_clock
):
    hardware, command, states, _ = satellite_bench
    await hardware.preflight(command)
    states["assist_satellite.test"] = "responding"
    clock = readiness_clock

    async def changing_command(kind, **fields):
        if clock.now >= 0.5:
            states["switch.mute"] = "on"
        return await command(kind, **fields)

    with pytest.raises(ValueError, match="microphone"):
        await hardware.ready(changing_command)
    assert clock.now == 0.5, "MUTE_CHECKED_AT_EVERY_POLL"


@pytest.mark.parametrize("message", ["x", "x " * 350])
@pytest.mark.parametrize("scope", ["hardware", "simulated"])
async def test_trial_keeps_bounded_exception_message(
    tmp_path, monkeypatch, message, scope
):
    state = cancel_fakes(tmp_path, monkeypatch)
    module = hardware_module()

    @asynccontextmanager
    async def refused(*_):
        raise ValueError(message)
        yield

    monkeypatch.setattr(fault_runner, "control_command", refused)
    hardware = module.Hardware(arguments(tmp_path))

    async def connect(*_):
        raise ValueError(message)

    monkeypatch.setattr(fault_runner, "connect", connect)
    trial_function = (
        hardware.trial if scope == "hardware" else fault_runner.pipeline_trial
    )
    row = await trial_function(
        None,
        state["token"],
        "source",
        state["label"],
        state["pcm"],
        "before",
        state["server"](),
        **({"sensor": "sensor.turn"} if scope == "hardware" else {}),
        stop_latency_seconds=0.1,
        stop_margin_seconds=0.02,
    )
    expected = (
        "ValueError: x"
        if message == "x"
        else (("ValueError: " + message)[:488] + " [truncated]")
    )
    assert row.get("failure_messages") == [expected], "TRIAL_EXCEPTION_MESSAGE_RETAINED"
    assert row["failures"] == (
        ["ValueError"]
        if scope == "hardware"
        else [
            "ValueError",
            "MISSING_OR_UNEXPECTED_FALLBACK_REASON",
            "BASELINE_UNAVAILABLE",
        ]
    ), "FAILURE_CLASSES_UNCHANGED"


async def test_cancel_during_idle_wait_leaves_nothing_running(
    qualified_run_bench, monkeypatch
):
    state = qualified_run_bench
    waiting = asyncio.Event()
    polls = 0
    original_sleep = asyncio.sleep

    def satellite_state():
        nonlocal polls
        if state["selects"]["select.pipeline"] != "Temporary":
            return "idle"
        polls += 1
        return "idle" if polls <= 1 else "responding"

    async def sleep(delay):
        if delay == 0.25:
            waiting.set()
            await asyncio.Event().wait()
        await original_sleep(delay)

    state["satellite_state"] = satellite_state
    monkeypatch.setattr(asyncio, "sleep", sleep)
    before = await stop_run(state, "before", waiting, timeout=2)
    assert state["playback"] is None, "CANCEL_DURING_IDLE_WAIT_NEVER_PLAYS"
    assert state["server_stops"] == 1, "IDLE_WAIT_DOES_NOT_INJECT_FAULT"
    assert state["server_running"] is True, "IDLE_WAIT_SERVER_RESTORED"
    assert [row["id"] for row in state["pipelines"]] == ["source"], (
        "IDLE_WAIT_TEMPORARY_PIPELINE_REMOVED"
    )
    assert state["selects"]["select.pipeline"] == "Original", (
        "IDLE_WAIT_SELECT_RESTORED"
    )
    assert not asyncio.all_tasks() - before, "IDLE_WAIT_NO_PENDING_TASKS"


@pytest.mark.parametrize("prefix", ["", "word " * 90])
def test_failure_message_redacts_token_and_credential_url_before_cap(prefix):
    token = "synthetic-credential-0123456789"
    url = "https://synthetic:synthetic@example.invalid/private"
    message = fault_runner.failure_message(ValueError(prefix + token + " " + url))
    assert message == "ValueError: " + prefix + "[token] [url]", (
        "FAILURE_MESSAGE_REDACTED_BEFORE_CAP"
    )
    assert token not in message and "synthetic:synthetic" not in message, (
        "PRIVATE_MESSAGE_HAS_NO_CREDENTIAL"
    )
    assert len(message) <= 500, "REDACTED_MESSAGE_STAYS_BOUNDED"


async def test_satellite_busy_after_each_cooldown_exhausts_three_restarts(
    qualified_run_bench, monkeypatch, readiness_clock
):
    state, clock = qualified_run_bench, readiness_clock
    polls = 0
    cooldown_polls = 0

    def satellite_state():
        nonlocal polls, cooldown_polls
        if state["selects"]["select.pipeline"] != "Temporary":
            return "idle"
        polls += 1
        if polls <= 2 or polls % 2:
            return "idle"
        cooldown_polls += 1
        assert cooldown_polls <= 4, "COOLDOWN_RESTARTS_BOUNDED_AT_THREE"
        return "responding"

    async def baselines(*_):
        pass

    state["satellite_state"] = satellite_state
    monkeypatch.setattr(hardware_module().Hardware, "baselines", baselines)
    result = await state["run"]("before")
    row = result["trials"][0]
    assert cooldown_polls == 4, "THREE_RESTARTS_AFTER_INITIAL_COOLDOWN"
    assert clock.now == pytest.approx(24.8), "RESTART_LIMIT_HAS_FOUR_COOLDOWNS"
    assert row.get("unavailable_reason") == "satellite_not_idle", (
        "COOLDOWN_RESTART_EXHAUSTION_NAMED"
    )
    assert row["status"] == "unavailable", "COOLDOWN_RESTART_EXHAUSTION_UNAVAILABLE"
    assert len(result["attempts"]) == 1, "EXHAUSTED_RESTARTS_DO_NOT_REPLACE_ATTEMPT"
    assert state["playback"] is None, "RESTART_EXHAUSTION_NEVER_PLAYS"
    assert state["server_running"], "RESTART_EXHAUSTION_RESTORES_SERVER"
    assert [row["id"] for row in state["pipelines"]] == ["source"], (
        "RESTART_EXHAUSTION_REMOVES_TEMPORARY_PIPELINE"
    )


@pytest.fixture
def qualification_bench(tmp_path, monkeypatch):
    module = hardware_module()
    state = {"plays": [], "stops": [], "causes": {}}
    labels = [
        {
            **copy.deepcopy(trial()["label"]),
            "id": str(index),
            "audio_sha256": "a" * 64,
            "split": "held_out",
            "set": "pause" if index % 2 else "commands",
        }
        for index in range(6)
    ]

    class Hardware:
        device_id = "physical"
        delay_samples = [0.1]

        def __init__(self, _):
            self.timer_cancel_calls = []

        async def preflight(self, _):
            pass

        async def cancel_timers(self, _):
            pass

        @asynccontextmanager
        async def selected(self, *args):
            yield

        async def trial(self, *args, **kwargs):
            label, stage = args[3], args[5]
            state["plays"].append((stage, label["id"]))
            row = hardware_row()
            row.update(
                label=label,
                clip_id=label["id"],
                stage=stage,
                failures=[],
                failure_messages=[],
                idle_wait_seconds=0.5,
                cooldown_started_utc_ns=100,
            )
            cause = state["causes"].get(label["id"])
            if stage == state.get("link_missing_stage"):
                row["agent_records"] = [
                    {
                        "turn_id": None,
                        "device_id": "physical",
                        "completed": True,
                        "recognized_transcript": row["recognized_transcript"],
                    }
                ]
            if stage == "qualification":
                row["fault_injected"] = False
                if cause in ("no_wake", "early_end"):
                    row["hardware_invalid_reason"] = cause
                elif cause == "unavailable":
                    row["failures"] = ["ValueError"]
                    row["failure_messages"] = ["ValueError: synthetic unavailable"]
                elif cause == "agent_turn_link_missing":
                    row["agent_records"] = [
                        {
                            "turn_id": None,
                            "device_id": "physical",
                            "completed": True,
                            "recognized_transcript": row["recognized_transcript"],
                        }
                    ]
            else:
                state["stops"].append(stage)
            return row

        async def baselines(self, *args):
            label, row = args[3], args[7]
            row["baselines"] = copy.deepcopy(trial()["baselines"])
            for engine, baseline in row["baselines"].items():
                baseline["clip_id"] = label["id"]
                baseline["evidence"] = copy.deepcopy(trial())
                cause = state["causes"].get(label["id"])
                if cause == engine + "_baseline_intent":
                    baseline["evidence"]["evaluated_intent"] = {
                        "name": "Wrong",
                        "slots": {},
                    }
                if cause == "operations":
                    baseline["evidence"]["action_trace"] = []
                if cause == "fallback_operations" and engine == "fallback":
                    baseline["evidence"]["action_trace"] = []
                if cause == "baseline_unavailable":
                    baseline.update(
                        status="unavailable",
                        error="ValueError",
                        message="ValueError: engine unavailable",
                    )

    @asynccontextmanager
    async def control(*args):
        yield None

    @asynccontextmanager
    async def temporary(*args, **kwargs):
        yield "temporary", "virtual", "sensor.turn"

    async def restore(*args):
        pass

    async def latency(*args):
        state["stops"].append("calibration")
        assert state["plays"] and all(
            stage == "qualification" for stage, _ in state["plays"]
        ), "QUALIFY_BEFORE_FIRST_STOP"
        return 0.1

    async def engines(*args):
        return trial()["stt_engines"]

    token = tmp_path / "auth.json"
    token.write_text('{"token":"synthetic"}')
    monkeypatch.setattr(module, "Hardware", Hardware)
    monkeypatch.setattr(fault_runner, "load_corpus", lambda _: labels)
    monkeypatch.setattr(fault_runner, "audio_input", lambda *_: b"source")
    monkeypatch.setattr(fault_runner, "control_command", control)
    monkeypatch.setattr(fault_runner, "temporary_pipeline", temporary)
    monkeypatch.setattr(fault_runner, "baseline_engines", engines)
    monkeypatch.setattr(fault_runner.TestServer, "restore", restore)
    monkeypatch.setattr(fault_runner.TestServer, "measure_stop_latency", latency)

    async def run(**options):
        defaults = dict(
            hardware=True,
            output=tmp_path / "result.json",
            simulate=False,
            check=True,
            labels=tmp_path / "labels.jsonl",
            native_matrix=None,
            stages="before,after-final",
            each=2,
            audio_root=tmp_path,
            token_file=token,
            temporary_agent_pipeline=True,
            pipeline="source",
            qualification_limit=None,
            qualify_only=False,
        )
        return await fault_runner.run(Namespace(**(defaults | options)))

    state["run"] = run
    state["labels"] = labels
    return state


@pytest.mark.parametrize(
    "stage", ["qualification", "baseline", "before", "after-final"]
)
async def test_woken_complete_agent_without_turn_link_stops_next_play(
    qualification_bench,
    stage,
):
    state = qualification_bench
    state["link_missing_stage"] = stage
    result = await state["run"](stages="before,speech,after-final")
    assert (
        state["plays"][-1][0] == stage
        and sum(play_stage == stage for play_stage, _ in state["plays"]) == 1
    ), "MISSING_AGENT_LINK_STOPS_NEXT_PLAY"
    assert result.get("agent_turn_link_missing") is True, "MISSING_AGENT_LINK_NAMED"
    assert result["faults"]["reason"] == "agent_turn_link_missing"
    assert result["agent_turn_link_failure"]["agent_records"][0]["turn_id"] is None


@pytest.mark.parametrize("engine", ["server", "fallback"])
@pytest.mark.parametrize("failure", ["MISSING_SELECTED_INTENT", "intent-error"])
def test_completed_baseline_without_intent_has_named_cause(engine, failure):
    row = hardware_row()
    row.update(failures=[], failure_messages=[])
    for baseline in row["baselines"].values():
        baseline["evidence"] = trial()
    baseline = row["baselines"][engine]
    baseline["status"] = "unavailable"
    baseline["evidence"].update(evaluated_intent=None, failures=[failure])
    baseline["evidence"]["events"].append({"stage": "run-end"})
    assert (
        hardware_module().qualification_failure(row) == engine + "_baseline_intent"
    ), "COMPLETED_BASELINE_INTENT_CAUSE"


@pytest.mark.parametrize("engine", ["server", "fallback"])
def test_engine_failure_without_transcript_stays_unavailable(engine):
    row = hardware_row()
    row.update(failures=[], failure_messages=[])
    for baseline in row["baselines"].values():
        baseline["evidence"] = trial()
    baseline = row["baselines"][engine]
    baseline["status"] = "unavailable"
    baseline["evidence"].update(
        evaluated_intent=None,
        recognized_transcript=None,
        action_trace_complete=False,
        failures=["stt-stream-failed", "MISSING_SELECTED_INTENT"],
    )
    baseline["evidence"]["events"].append({"stage": "run-end"})
    assert hardware_module().qualification_failure(row) == "unavailable", (
        "ENGINE_FAILURE_WITHOUT_RESULT_NOT_INTENT_REJECTION"
    )


@pytest.mark.parametrize(
    "correlation",
    [
        {"complete": False, "correlation": 0.17, "second_peak_ratio": 2},
        {"complete": False, "correlation": 0.8, "second_peak_ratio": 1.14},
        {
            "complete": False,
            "correlation": 0.8,
            "second_peak_ratio": 2,
            "windows": [{"clip_offset_samples": 641}],
        },
    ],
)
def test_correlation_rejection_has_named_public_cause(correlation):
    row = hardware_row()
    row.update(failures=[], failure_messages=[], correlation=correlation)
    cause = hardware_module().qualification_failure(row)
    assert cause == "correlation_unavailable", "CORRELATION_REJECTION_NAMED"
    assert row["correlation"] == correlation, "PRIVATE_CORRELATION_VALUES_RETAINED"
    gate = fault_runner.fault_gate(
        {"qualification": {"recordings": [{"cause": cause}]}}
    )
    assert gate["qualification"]["causes"] == {"correlation_unavailable": 1}, (
        "PUBLIC_CAUSE_COUNT_NAMED"
    )


def test_qualification_rejects_clipped_correlation_window():
    hardware = hardware_module()
    rng = random.Random(128)
    width = 1920
    samples = [rng.randrange(-8000, 8000) for _ in range(6 * width)]
    samples[-2 * width : -width] = [
        value // 8 for value in samples[-2 * width : -width]
    ]
    samples[-width:] = [value // 2 for value in samples[-width:]]
    reference = struct.pack(f"<{len(samples)}h", *samples)
    shift_bytes = 80
    last_third = len(reference) - 4 * width
    recording = (
        reference[:last_third] + bytes(shift_bytes) + reference[last_third:-shift_bytes]
    )
    fit = hardware.correlate(recording, reference)
    assert fit["offset_samples"] == 0
    assert fit["windows"][-1]["offset_samples"] + width == (
        len(samples) + shift_bytes // 2
    )

    row = hardware_row()
    row.update(failures=[], failure_messages=[], correlation=fit)
    assert hardware.qualification_failure(row) == "correlation_unavailable"


async def test_qualification_uses_same_three_cooldown_restart_limit(
    run_bench, monkeypatch, readiness_clock
):
    state, clock = run_bench, readiness_clock
    polls = 0
    cooldown_polls = 0

    def satellite_state():
        nonlocal polls, cooldown_polls
        if state["selects"]["select.pipeline"] != "Temporary":
            return "idle"
        polls += 1
        if polls <= 2 or polls % 2:
            return "idle"
        cooldown_polls += 1
        assert cooldown_polls <= 4, "QUALIFICATION_RESTARTS_BOUNDED_AT_THREE"
        return "responding"

    state["satellite_state"] = satellite_state
    result = await state["run"]("before")
    row = result["qualification"]["recordings"][0]
    assert cooldown_polls == 4, "QUALIFICATION_HAS_FOUR_COOLDOWN_CYCLES"
    assert clock.now == pytest.approx(24.8), "QUALIFICATION_COOLDOWN_LIMIT_TIME"
    assert row["idle_wait_seconds"] == 0.0, "QUALIFICATION_RESTART_WAIT_MEASURED"
    assert row["cooldown_started_utc_ns"] == 1_018_600_000_000, (
        "QUALIFICATION_LAST_COOLDOWN_START_MEASURED"
    )
    assert row.get("unavailable_reason") == "satellite_not_idle"
    assert row["cause"] == "unavailable", "QUALIFICATION_RESTART_EXHAUSTION_CAUSE"
    assert not result["qualification"]["sufficient"]
    assert not result["trials"] and not result["attempts"]
    assert state["server_stops"] == 0, "QUALIFICATION_CAP_EXHAUSTION_STARTS_NO_FAULT"
    assert state["playback"] is None, "QUALIFICATION_CAP_EXHAUSTION_NEVER_PLAYS"
    assert state["server_running"], "QUALIFICATION_CAP_EXHAUSTION_SERVER_HEALTHY"
    assert state["selects"]["select.pipeline"] == "Original"
    assert [row["id"] for row in state["pipelines"]] == ["source"]


async def test_qualification_both_engines_and_trial_order(qualification_bench):
    state = qualification_bench
    state["causes"] = {"0": "fallback_baseline_intent"}
    result = await state["run"]()
    qualification = result.get("qualification", {})
    assert qualification.get("candidates") == 3, "QUALIFICATION_EXTENDS_IN_ORDER"
    assert qualification["eligible"] == 2, "BOTH_ENGINES_REQUIRED_FOR_ELIGIBILITY"
    assert qualification["limit"] == 4, "DEFAULT_LIMIT_TWICE_DISTINCT_TARGET"
    assert state["plays"] == [
        ("qualification", "0"),
        ("qualification", "1"),
        ("qualification", "2"),
        ("before", "1"),
        ("before", "2"),
        ("after-final", "1"),
        ("after-final", "2"),
    ], "ONLY_ELIGIBLE_RECORDINGS_IN_CORPUS_ORDER"
    assert len(result["trials"]) == len(result["attempts"]) == 4, (
        "QUALIFICATION_NOT_TRIALS"
    )
    assert result["faults"]["denominator"] == 4, (
        "QUALIFICATION_EXCLUDED_FROM_DENOMINATOR"
    )
    assert all(
        row["baselines"][engine]["transcript"]
        for row in qualification["recordings"]
        for engine in ("server", "fallback")
    ), "PRIVATE_BASELINE_TRANSCRIPTS"


@pytest.mark.parametrize(
    "cause",
    [
        "no_wake",
        "early_end",
        "server_baseline_intent",
        "fallback_baseline_intent",
        "operations",
        "fallback_operations",
        "unavailable",
        "baseline_unavailable",
    ],
)
async def test_qualification_rejection_cause_prevents_faults(
    qualification_bench, cause
):
    state = qualification_bench
    state["causes"] = {str(index): cause for index in range(6)}
    result = await state["run"]()
    qualification = result.get("qualification", {})
    assert qualification.get("eligible") == 0, "BOTH_ENGINES_REQUIRED_FOR_ELIGIBILITY"
    assert qualification["candidates"] == 4, "QUALIFICATION_LIMIT_RESPECTED"
    expected = {
        "baseline_unavailable": "unavailable",
        "fallback_operations": "operations",
    }.get(cause, cause)
    assert {row["cause"] for row in qualification["recordings"]} == {expected}, (
        "REJECTION_CAUSE_RECORDED"
    )
    if expected == "unavailable":
        assert all(row["failure_messages"] for row in qualification["recordings"]), (
            "UNAVAILABLE_MESSAGE_RECORDED"
        )
    assert not state["stops"], "NO_FAULT_WITH_INSUFFICIENT_ELIGIBLE_RECORDINGS"
    assert not result["trials"] and not result["attempts"], "QUALIFICATION_NOT_TRIALS"
    assert result["faults"]["passed"] is False, "INSUFFICIENT_ELIGIBILITY_FAILS_GATE"
    assert result["faults"]["reason"] == "insufficient_eligible_recordings", (
        "INSUFFICIENT_REASON_NAMED"
    )


async def test_qualify_only_stops_before_calibration_and_faults(qualification_bench):
    state = qualification_bench
    result = await state["run"](qualify_only=True)
    assert result.get("qualification", {}).get("eligible") == 2, (
        "QUALIFY_ONLY_RUNS_QUALIFICATION"
    )
    assert not state["stops"], "QUALIFY_ONLY_NO_CALIBRATION_OR_FAULT"
    assert not result["trials"] and not result["attempts"], "QUALIFY_ONLY_NO_TRIALS"
    assert result["faults"]["denominator"] == 0, (
        "QUALIFICATION_EXCLUDED_FROM_DENOMINATOR"
    )


async def test_explicit_qualification_limit(qualification_bench):
    state = qualification_bench
    state["causes"] = {"0": "no_wake"}
    result = await state["run"](qualification_limit=2)
    assert state["plays"] == [("qualification", "0"), ("qualification", "1")], (
        "EXPLICIT_CANDIDATE_LIMIT"
    )
    assert result["qualification"]["eligible"] == 1
    assert not state["stops"], "NO_FAULT_WITH_INSUFFICIENT_ELIGIBLE_RECORDINGS"


async def test_cancel_during_qualification_leaves_nothing_running(run_bench):
    state = run_bench
    before = await stop_run(state, "speech", state["playback_started"])
    assert state["server_stops"] == 0, "QUALIFICATION_CANCEL_BEFORE_ANY_STOP"
    assert state["server_restores"] == 3, "QUALIFICATION_CANCEL_RESTORE_COUNT"
    assert_nothing_left_running(state, before)
    written = json.loads(state["output"].read_text())
    assert written.get("qualification") is not None, (
        "QUALIFICATION_PARTIAL_REPORT_ON_CANCEL"
    )


async def test_qualification_preserves_pause_pool_and_distinct_target(
    qualification_bench,
):
    state = qualification_bench
    state["causes"] = {"1": "fallback_baseline_intent"}
    result = await state["run"](stages="before,pause")
    qualification = result["qualification"]
    assert qualification["target"] == 3, "TARGET_COUNTS_DISTINCT_INITIAL_RECORDINGS"
    assert qualification["limit"] == 6, "LIMIT_USES_DISTINCT_TARGET"
    assert [clip for stage, clip in state["plays"] if stage == "qualification"] == [
        "0",
        "1",
        "3",
        "5",
    ], "FIRST_USE_THEN_UNMET_STAGE_EXTENSION_ORDER"
    assert [(row["stage"], row["clip_id"]) for row in result["trials"]] == [
        ("before", "0"),
        ("before", "3"),
        ("pause", "3"),
        ("pause", "5"),
    ], "PAUSE_TRIALS_USE_ELIGIBLE_PAUSE_RECORDINGS"


async def test_qualification_extension_prioritizes_unmet_pause_stage(
    qualification_bench,
):
    state = qualification_bench
    for index, label in enumerate(state["labels"]):
        label["set"] = "commands" if index < 4 else "pause"
    state["causes"] = {"4": "fallback_baseline_intent"}
    result = await state["run"](stages="before,speech,pause,after-final", each=1)
    qualification = result["qualification"]
    assert qualification["sufficient"] is True, "UNMET_PAUSE_STAGE_NOT_STARVED"
    assert qualification["limit"] == 4, "UNMET_STAGE_KEEPS_DEFAULT_LIMIT"
    assert [clip for stage, clip in state["plays"] if stage == "qualification"] == [
        "0",
        "4",
        "5",
    ], "SATISFIED_STAGE_EXTENSIONS_SKIPPED"
    assert [(row["stage"], row["clip_id"]) for row in result["trials"]] == [
        ("before", "0"),
        ("speech", "0"),
        ("pause", "5"),
        ("after-final", "0"),
    ], "UNMET_STAGE_REPAIR_PRESERVES_TRIAL_ORDER"


@pytest.mark.parametrize("commands_eligible", [False, True])
async def test_qualification_insufficient_prints_each_stage_count(
    qualification_bench,
    capsys,
    commands_eligible,
):
    state = qualification_bench
    state["causes"] = {str(index): "no_wake" for index in range(6)}
    if commands_eligible:
        state["causes"].pop("0")
    result = await state["run"](
        stages="before,speech,pause,after-final",
        each=1,
        qualification_limit=2,
    )
    assert not result["qualification"]["sufficient"]
    count = 1 if commands_eligible else 0
    assert capsys.readouterr().out.splitlines() == [
        f"NOT RUN before: insufficient eligible recordings ({count}/1)",
        f"NOT RUN speech: insufficient eligible recordings ({count}/1)",
        "NOT RUN pause: insufficient eligible recordings (0/1)",
        f"NOT RUN after-final: insufficient eligible recordings ({count}/1)",
    ], "INSUFFICIENT_ELIGIBILITY_PRINTS_STAGE_COUNTS"
    assert not state["stops"], "NOT_RUN_MESSAGE_STARTS_NO_FAULT"


async def test_qualification_extension_keeps_total_distinct_target(
    qualification_bench,
):
    state = qualification_bench
    state["causes"] = {"0": "no_wake"}
    result = await state["run"](stages="before,pause", qualify_only=True)
    qualification = result["qualification"]
    assert qualification["sufficient"] is True
    assert qualification["eligible"] == qualification["target"] == 3, (
        "DISTINCT_TARGET_STILL_REQUIRED_AFTER_STAGE_NEEDS_MET"
    )
    assert [clip for stage, clip in state["plays"] if stage == "qualification"] == [
        "0",
        "1",
        "3",
        "2",
    ], "DISTINCT_TARGET_USES_CORPUS_ORDER"
    assert not state["stops"], "DISTINCT_TARGET_QUALIFY_ONLY_NO_STOP"


async def test_qualification_plays_reused_recordings_only_once(qualification_bench):
    state = qualification_bench
    result = await state["run"](each=8)
    assert result["qualification"]["target"] == 6, (
        "REUSED_SLOTS_NEED_NO_EXTRA_RECORDINGS"
    )
    assert result["qualification"]["candidates"] == 6, "NO_REPEAT_QUALIFICATION_PLAY"
    assert [row["clip_id"] for row in result["trials"][:8]] == [
        "0",
        "1",
        "2",
        "3",
        "4",
        "5",
        "0",
        "1",
    ], "SIMULATED_MODULO_ORDER_PRESERVED"


async def test_qualification_corpus_exhaustion_prevents_faults(qualification_bench):
    state = qualification_bench
    state["causes"] = {str(index): "no_wake" for index in range(6)}
    result = await state["run"](qualification_limit=20)
    assert result["qualification"]["candidates"] == 6, (
        "CORPUS_EXHAUSTION_WITHOUT_REPEAT"
    )
    assert not state["stops"], "NO_FAULT_WITH_INSUFFICIENT_ELIGIBLE_RECORDINGS"


async def test_cancel_during_qualification_baselines_leaves_nothing_running(run_bench):
    state = run_bench
    state["trial_finished"] = True
    before = await stop_run(state, "before", state["baseline_started"])
    assert state["server_stops"] == 0, "QUALIFICATION_BASELINES_WITHOUT_FAULT"
    assert_nothing_left_running(state, before)


async def test_cancel_during_qualification_idle_wait_leaves_nothing_running(
    run_bench, monkeypatch
):
    state = run_bench
    module = hardware_module()
    original_ready = module.Hardware.ready
    waiting = asyncio.Event()

    async def ready(self, command):
        if state["selects"]["select.pipeline"] == "Temporary":
            waiting.set()
            await asyncio.Event().wait()
        return await original_ready(self, command)

    monkeypatch.setattr(module.Hardware, "ready", ready)
    before = await stop_run(state, "before", waiting, timeout=2)
    assert state["playback"] is None, "QUALIFICATION_IDLE_CANCEL_NEVER_PLAYS"
    assert state["server_stops"] == 0, "QUALIFICATION_IDLE_CANCEL_NO_STOP"
    assert state["server_running"] is True, "QUALIFICATION_IDLE_CANCEL_SERVER_HEALTHY"
    assert [row["id"] for row in state["pipelines"]] == ["source"], (
        "QUALIFICATION_IDLE_CANCEL_PIPELINE_REMOVED"
    )
    assert state["selects"]["select.pipeline"] == "Original", (
        "QUALIFICATION_IDLE_CANCEL_SELECT_RESTORED"
    )
    assert not asyncio.all_tasks() - before, (
        "QUALIFICATION_IDLE_CANCEL_NO_PENDING_TASKS"
    )


@pytest.mark.parametrize("engine", ["server", "fallback"])
@pytest.mark.parametrize(
    "field,value",
    [
        ("engine_id", "wrong"),
        ("clip_id", "wrong"),
        ("audio_sha256", "wrong"),
        ("transcript", ""),
        ("evidence", None),
    ],
)
def test_qualification_requires_linked_baselines(engine, field, value):
    row = hardware_row()
    row.update(failures=[], failure_messages=[])
    for baseline in row["baselines"].values():
        baseline["evidence"] = trial()
    row["baselines"][engine][field] = value
    assert hardware_module().qualification_failure(row) == "unavailable", (
        "QUALIFICATION_REQUIRES_BASELINE_IDENTITY"
    )
    assert row["failure_messages"], "MISSING_BASELINE_HAS_MESSAGE"


@pytest.mark.parametrize(
    "options,error",
    [
        (["--qualify-only"], "require --hardware"),
        (["--qualification-limit", "1"], "require --hardware"),
        (["--hardware", "--qualification-limit", "0"], "must be positive"),
        (["--hardware", "--qualification-limit", "-1"], "must be positive"),
    ],
)
def test_qualification_cli_rejects_invalid_options(tmp_path, capsys, options, error):
    with pytest.raises(SystemExit) as result:
        fault_runner.main(["--output", str(tmp_path / "result.json"), *options])
    assert result.value.code == 2, "INVALID_QUALIFICATION_OPTIONS_REFUSED"
    assert error in capsys.readouterr().err, "QUALIFICATION_OPTION_ERROR_NAMED"


def test_qualify_only_cli_checks_qualification_not_fault_gate(
    tmp_path, monkeypatch, capsys
):
    async def run(args):
        assert args.qualify_only is True, "CLI_PASSES_QUALIFY_ONLY"
        assert args.qualification_limit == 3, "CLI_PASSES_QUALIFICATION_LIMIT"
        return {
            "qualification": {"eligible": 2, "candidates": 3, "sufficient": True},
            "trials": [],
        }

    monkeypatch.setattr(fault_runner, "run", run)
    result = fault_runner.main(
        [
            "--hardware",
            "--qualify-only",
            "--qualification-limit",
            "3",
            "--check",
            "--satellite",
            "assist_satellite.test",
            "--playback-sink",
            "sink",
            "--wake-audio",
            str(tmp_path / "wake.wav"),
            "--ha-container",
            "test-ha",
            "--turn-audio-archive",
            str(tmp_path / "archive"),
            "--token-file",
            str(tmp_path / "auth"),
            "--pipeline",
            "test",
            "--audio-root",
            str(tmp_path),
            "--temporary-agent-pipeline",
            "--output",
            str(tmp_path / "result.json"),
        ]
    )
    assert result == 0, "QUALIFY_ONLY_CHECKS_SUFFICIENCY"
    assert "qualification 2/3" in capsys.readouterr().out, (
        "QUALIFY_ONLY_REPORTS_ELIGIBLE_RATE"
    )
