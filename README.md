# assist-live

Realtime voice work on the native Home Assistant Assist pipeline.

**Experimental. No release is available.** The integration supplies STT, TTS, and latency sensor entities for each satellite.
It forwards voice through the server and uses standard HA engines for fallback.
It sends Assist names as STT hints and gives spoken-reply rules to agents that use the Assist API.
The manifest pins the published PyPI pre-release `assist-live-client==0.1.0a3`. See [setup](docs/setup.md).

## Purpose

The design adds turn detection, streamed voice, and timing records to HA Assist.
The native satellite keeps timers, announcements, mute, and the selected conversation agent.
These are design goals, not compatibility or performance claims.

## User documentation

- [Setup and devices](docs/setup.md)
- [Manual install from a versioned archive (for the first release)](docs/setup.md#first-release-manual-install)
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
The test matrix uses HA `2026.10.1` (minimum), `2026.10.4`, and `2026.11.3`.
The locked development environment uses HA `2026.10.4`.
Run these commands from the repository root:

```sh
uv sync --locked
task check
task package-check
```

Use an isolated HA test instance, not a live household instance.
HACS metadata gives the intended package layout, not an available release.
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
