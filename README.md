# assist-live

Realtime voice work on the native Home Assistant Assist pipeline.

**First public alpha: `0.1.0-alpha.1`.**

The integration supplies STT, TTS, and latency sensor entities for each satellite.
It forwards voice through the server and uses standard HA engines for fallback.
It sends Assist names as STT hints and gives spoken-reply rules to agents that use the Assist API.
The manifest pins the published PyPI pre-release `assist-live-client==0.1.0a3`. See [setup](docs/setup.md).

## Before installation

- Add one or more Assist satellites to Home Assistant (HA), for example a Voice PE. Make sure that each device has an `assist_satellite` entity and a [pipeline selector](docs/setup.md#devices). Without a compatible device, setup stops at the satellite step. This also applies if you only want STT or TTS.
- Add a fallback STT engine and a fallback TTS engine to HA. A new HA installation has no STT engine. For local fallbacks, use [Wyoming Whisper with `faster-whisper`](https://github.com/home-assistant/addons/blob/master/whisper/DOCS.md#option-stt_library) for STT and [Wyoming Piper](https://github.com/home-assistant/addons/blob/master/piper/DOCS.md#installation) for TTS. Follow the [HA installation steps](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/#installing-a-local-assist-pipeline).
- Follow [Install with Docker Compose](https://github.com/legion-works/assist-live-server#install-with-docker-compose) to get an integration token and start the server. Wait for the server to report `healthy` before you add the integration in HA.

Install from the [release ZIP](docs/setup.md#first-release-manual-install) or add the integration as a [HACS custom repository](docs/setup.md#install-with-hacs).
On the first setup screen, supply the server URL, the integration token, and the two fallback engines.

## Purpose

The design adds turn detection, streamed voice, and timing records to HA Assist.
The native satellite keeps timers, announcements, mute, and the selected conversation agent.
These are design goals, not compatibility or performance claims.

## Alpha limits

- The wake sound tests use recordings from one Voice PE in one room. These results do not apply to other devices or rooms.
- The local Parakeet model transcribes English only. The end-of-turn word rules use English only. See [Known limits](docs/usage.md#known-limits).
- Keep the Voice PE wake sound off. See the [wake sound trade-off](https://github.com/legion-works/assist-live-esphome/blob/main/docs/pre-roll.md#wake-sound-trade-off).

The project makes no measured claims about latency, pause safety, or accuracy.

## User documentation

- [Setup and devices](docs/setup.md)
- [Manual install from the release ZIP](docs/setup.md#first-release-manual-install)
- [Use cases, entities, and automation examples](docs/usage.md)
- [Configuration](docs/configuration.md)
- [Problem checks](docs/usage.md#problem-checks)
- [Privacy](docs/privacy.md)

## Help with recordings

Record short commands in your own voice to help test when Assist ends a turn and which words it recognizes.
Read the [recording instructions](docs/contributing-recordings.md). Then open a [public recording issue](https://github.com/legion-works/assist-live/issues/new?template=recordings.yml).

## Development

Use Python `3.14.2` or a subsequent version and `uv`.
Install FFmpeg and make sure that `ffmpeg` is on `PATH` for the local tests.
The test matrix uses HA `2026.10.1` (minimum), `2026.10.4`, `2026.11.3`, and `2026.12.0`.
The locked development environment uses HA `2026.10.4`.
Run these commands from the repository root:

```sh
uv sync --locked
task check
task package-check
```

Use an isolated HA test instance, not a live household instance.
The server and the HA app belong in the different `assist-live-server` repository.

## Documentation

- [Architecture](ARCHITECTURE.md)
- [Repository structure](STRUCTURE.md)
- [Design and phase gates](docs/design.md)
- [Upstream contracts](docs/research/contracts.md)
- [Verification record](docs/verification.md)
- [Contribution instructions](CONTRIBUTING.md)
- [Vulnerability reports](SECURITY.md)

## License

Apache-2.0. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).

A Legion Works project.
