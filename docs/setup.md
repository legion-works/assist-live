# Voice forwarding setup

The integration is an alpha.
Do not use it for safety-critical controls.

## Installation

Before you install the integration, make sure that you have these items:

- HA 2026.10.1 or a subsequent version.
- An assist-live server, its URL, and an integration token. See [Install with Docker Compose](https://github.com/legion-works/assist-live-server#install-with-docker-compose).
- A fallback STT engine and a fallback TTS engine in HA. A new HA installation has no STT engine. For local fallbacks, use [Wyoming Whisper with `faster-whisper`](https://github.com/home-assistant/addons/blob/master/whisper/DOCS.md#option-stt_library) for STT and [Wyoming Piper](https://github.com/home-assistant/addons/blob/master/piper/DOCS.md#installation) for TTS. Follow the [HA installation steps](https://www.home-assistant.io/voice_control/voice_remote_local_assistant/#installing-a-local-assist-pipeline).
- One or more Assist satellites, for example a Voice PE. Make sure that the same HA device has an `assist_satellite` entity and a compatible [pipeline selector](#devices). Without a compatible device, setup stops at `Satellite binding`. This also applies if you only want STT or TTS.

The automated tests use HA `2026.10.1`, `2026.10.4`, `2026.11.3`, and `2026.12.2`.

Select the [release ZIP](#first-release-manual-install) or [HACS](#install-with-hacs). For development, you can also install from a source checkout:

1. Copy `custom_components/assist_live/` to the `custom_components/` folder of the HA configuration folder.
2. Restart HA.
3. Do the steps in [Server and standard engines](#server-and-standard-engines).

### First release: manual install

1. On [GitHub Releases](https://github.com/legion-works/assist-live/releases), select the release tag for the version you want to install. Download `assist-live.zip` and `assist-live.zip.sha256` to the same folder. Do not use the automatic source ZIP.
2. In the download folder, run `sha256sum -c assist-live.zip.sha256`. If the command does not report `assist-live.zip: OK`, do not unzip the file.
3. Unzip `assist-live.zip` into a temporary folder. Make sure that the `version` in `custom_components/assist_live/manifest.json` is the release version.
4. In your HA configuration folder, make a `custom_components/` folder if necessary. Copy the `assist_live/` folder from the ZIP into it.
5. Restart HA. Do the steps in [Server and standard engines](#server-and-standard-engines).

### Install with HACS

1. In HACS, open the menu and select **Custom repositories**. Add `https://github.com/legion-works/assist-live` with type **Integration**.
2. Open **assist-live**. In the download dialog, select `v0.1.0-alpha.1` in **Need a different version?**. Show pre-releases if your version of HACS has this option. If HACS does not show this tag, use the release ZIP. Do not select the default branch.
3. Restart HA. Do the steps in [Server and standard engines](#server-and-standard-engines).

### First release: upgrade and rollback

1. Before an upgrade, make a HA backup. Keep the ZIP for the installed version.
2. Use steps 1 to 3 of the [manual install](#first-release-manual-install) for the new release tag.
3. Stop HA. Remove the complete `custom_components/assist_live/` folder. Copy the `assist_live/` folder from the new ZIP into `custom_components/`.
4. Start HA. In **Settings > Devices & services**, make sure that your **assist-live** entry loads.
5. To roll back, stop HA and replace the complete integration folder with the folder from the previous ZIP. If the upgrade changed the HA configuration, use the backup from before the upgrade. Start HA and check the entry again.

## Devices

The [satellite reply test](verification.md#reply-start-before-slow-server-audio-on-a-satellite-2026-11-25-utc) used one Home Assistant Voice Preview Edition with stock firmware. It did not test question replies.

The integration can use Assist satellites that have an `assist_satellite` entity and a compatible pipeline control on the same HA device. The pipeline control is a `select` entity with registry translation key `pipeline` or `pipeline_n`. ESPHome, Wyoming, and VoIP satellites can have these entities. These are setup requirements, not test results for other models.

Use the standard firmware of the satellite. The project archived its optional [ESPHome firmware](https://github.com/legion-works/assist-live-esphome) on 2026-12-30.

The integration cannot use a device without the two entities. A speaker that only has a `media_player` entity is not an Assist satellite.

### Voice PE wake sound

Keep **Wake sound** off as in the recommended setup. Use the LED ring as the listening signal.
If you use the chime, wait for it to end before you speak. More commands can give incorrect transcripts.

See the [wake sound trade-off](https://github.com/legion-works/assist-live-esphome/blob/main/docs/pre-roll.md#wake-sound-trade-off) for the device setup and test limits.

## Server and standard engines

1. Follow [Install with Docker Compose](https://github.com/legion-works/assist-live-server#install-with-docker-compose) to provision a satellite key and get its integration token. The provision command gives the token access to that key.
2. Wait for `docker compose ps` to show the server as `healthy`. See the [server health step](https://github.com/legion-works/assist-live-server#install-with-docker-compose).
3. Open **Settings > Devices & services > Add integration** and select **assist-live**. On the first screen, supply the server URL and integration token. Select the two fallback engines. An assist-live engine cannot be a fallback.
4. At `Satellite binding`, select the **Satellite device** and its **Satellite pipeline selector**. In **Provisioned satellite key**, select the same key as `SATELLITE_KEY` in the server provision command (for example, `kitchen`). Setup refuses other controls, such as VAD sensitivity and wake word.

The server Compose example publishes port `8099` on loopback only by default.
If HA runs on a different host, use an HTTPS URL through a TLS proxy or use HTTP on an isolated network.
If the HA and server containers share a private Docker network, do not publish the server port. Use `http://server:8099` if `server` is the Compose service name. In the HA container, `localhost` is the HA container, not the server container.

After the first screen, HA shows an HTTP warning if the URL uses HTTP. HTTP sends the access token without encryption.
An invalid URL has a different error from a connection failure.

Use each device ID and each satellite key only one time across all assist-live entries in one HA instance.
If setup shows `This device or key is already in use`, select a device and a provisioned key that no entry uses.
Use no more than five satellites with one token.
Setup ends when you add the fifth satellite.
The server has 16 audio and event connection slots for each token.
Each satellite can use one event connection and two audio connections.

### Setup fields

| Field | Purpose | Default |
|---|---|---|
| `Server URL` | Set the HTTP or HTTPS address of the assist-live server. | None. Necessary. |
| `Access token` | Supply the integration token from the server. Use the token for the selected satellite keys. | None. Necessary. |
| `Fallback STT entity` | Select the standard STT entity to use when the server cannot supply STT. | None. Necessary. |
| `Fallback TTS entity` | Select the standard TTS entity to use when the server cannot supply TTS. | None. Necessary. |
| `Show full reply in a persistent notification if TTS fails` | Show the full reply text in an HA notification after a TTS failure. | Off. |
| `Use local destinations only` | Apply the local destination checks for server and fallback engines. See [HA options](configuration.md#ha-options). | Off. |
| `Permit transcript storage on the server` | Let the server store the last transcript of the turn if its policy also lets it do this. | Off. |
| `Record an unknown fallback STT destination as local` | Identify the selected STT entity as local if HA cannot find its destination. Check the entity before you select this field. | Off. |
| `Record an unknown fallback TTS destination as local` | Identify the selected TTS entity as local if HA cannot find its destination. Check the entity before you select this field. | Off. |
| `Satellite device` | Select the HA device of the voice satellite. | None. Necessary. |
| `Provisioned satellite key` | Select the anonymous key from the server for this device. | None. Necessary. |
| `Satellite pipeline selector` | Select the HA Assist pipeline control of this device. | None. Necessary. |
| `Add another satellite` | Add one more satellite before you complete setup. | Off. |

The HTTP warning has no fields. Select **Submit** only on an isolated network.

Use **Reconfigure** to change the server URL.
The server at the new URL must accept the current token for all configured satellite keys.
HA cannot tell apart two servers that have the same token and keys.

The manifest pins the published pre-release `assist-live-client==0.1.0a3` from PyPI.
HA, local tests, and CI install that same client version.
Do not replace the manifest requirement with a local path or Git URL.

The client does not follow redirects for HTTP requests or WebSocket handshakes.
The client also refuses a WebSocket redirect when the scheme, host, and port do not change.
Use the server URL that does not give a redirect.

## Reauthentication

If the server rejects the saved access token, HA shows a reauthentication issue in **Settings > System > Repairs**.
The entry stays loaded. The configured fallback engines answer turns until you replace the token.

1. Make a replacement integration token on the same server.
2. Give the token access to all satellite keys in this entry.
3. Open the reauthentication issue. Record the replacement token and select **Submit**.

Do not use a token from a different entry on the same server.
After the check, HA saves the token and reloads the entry. The server URL and satellite keys do not change.
If the check is unsatisfactory, see [Invalid access token](troubleshooting/invalid-token.md).

## Pipelines and voices

The integration adds an STT entity and a TTS entity for each satellite.
It uses the public pipeline setup functions after those entities are available.
Each new pipeline uses the built-in HA conversation agent.
The integration saves the pipeline ID in its config entry.
It does not change an unrelated pipeline or the preferred pipeline.

1. Open the voice assistant settings in HA.
2. Find the pipeline with the anonymous satellite key in its name.
3. Select the conversation agent, language, and TTS voice for that pipeline.
4. Select that pipeline in the pipeline selector of the same satellite.
5. Do these steps again with a different pipeline for each satellite.

The TTS entity supplies server voices as HA `Voice` objects.
The selected pipeline voice goes unchanged to the server.
The default local server voice is `Lessac (medium)` (`en_US-lessac-medium`).

Piper on the assist-live server does not add a fallback TTS entity to HA.
Select `fallback_tts_voice` independently in the integration options, or use the fallback engine's default voice.
Do not select one assist-live pipeline on two satellites.
A repair issue shows when two configured selectors use the same assist-live pipeline, also across entries.
This check includes the **Preferred** option.

If automatic setup gives no pipeline, make one in the HA voice assistant settings.
Select the STT and TTS entities of the same satellite.
Use the full procedure in [Pipelines for each satellite](research/q2-pipelines.md).

If a saved pipeline ID is missing, repair that pipeline or remove the entry after operator approval.
The integration does not make a replacement for a missing saved ID.
After a creation stops, check the pipeline list before you try setup again.
Keep the saved ID when the pipeline is in the list.

## Fallback behavior

With local only on, HA uses server STT or TTS only when health reports `local_only=true` and `local` for that part.
If a check is unsatisfactory, HA uses the fallback. With local only on, HA does not use an older server without these health fields.
These configured-destination checks are not a firewall. These checks do not include the conversation agent.

STT always reports `requires_external_vad=False` through its `audio_processing` property.
It checks server health with a 200 ms limit.
When the server is unavailable, `pymicro-vad` ends the local stream after 0.7 s without voice.
This interval starts after voice detection.

All STT input stops at 15 s or 480,000 bytes of mono 16-bit PCM at 16 kHz.
The fallback has 20 s from the start of the request.
Before audio input, the integration checks language, format, codec, sample rate, bit depth, and `channel` compatibility.
It gives an error result if the fallback is not compatible or has a failure.
It does not retry that fallback.

A different input task keeps the audio when the server sender stops.
The fallback reads the kept audio first, then the remaining live audio.
The integration does not save audio to disk.

TTS keeps each text part and supplies a new generator to the fallback engine.
This also works when a sender stops after it reads part of the text.
Standard engines without streaming input receive the full text through the HA adapter.
Server PCM has a streaming WAV header for mono, 16-bit samples at the declared sample rate (16000 Hz or 22050 Hz).
The sample rate stays the same in one stream.
If the server supplies no audio, the integration uses the fallback engine.

The text buffer has a 16,384-character limit. Empty parts do not increase the buffer.
If the text is more than that limit, the request stops with `tts_failed` and an HA error.
The integration does not silently cut the text or retry it.

Continuation is possible only with a server that advertises `capabilities.text_positions=true` in its health response.
The entity requests positions only when that flag is `true`.
If server audio stops, the fallback can continue from the last `sentence_end.text_end` when the audio formats agree.
The position counts Unicode code points. The entity removes whitespace at the start of the remaining text.
See the [TTS fallback rules](troubleshooting/tts.md) for format checks.

An older server without `text_positions` uses the failure path with the full text, not continuation.
No marker or a last marker without `text_end` also selects that failure path.
The integration stops the audio and fires `assist_live_tts_failed` with `satellite` and the full reply `text`.
An HA automation can send that event text to a selected notification service.
The integration does not run the conversation again.

## Turn records and repairs

Each STT request opens a UUIDv7 voice turn for its bound key.
TTS uses a finalized voice turn or opens a `tts_only` turn.
A new STT request or announcement supersedes an unfinished turn of the same satellite only.

A follow-up uses the previous turn as its parent only if the server opened that turn and it closed with `playback_end`.
The new turn must open less than 10 s after HA receives the last marker necessary to close the previous turn.
At 10 s, it has no parent. A superseded turn cannot become a parent.
The 120 s limit and HA restart also prevent a turn from becoming a parent.
Unavailable conversation IDs stay null.

The integration starts one event subscription for each key before the forwarding entities become available.
After a connection failure, the subscription starts again with its last event cursor for the same endpoint.

The HA store keeps a cursor for each satellite key and the open turn IDs.
The integration reads these values only for the same server endpoint.
An equivalent URL or token-only reauthentication keeps this state.
If HA rejects a URL change, the saved state does not change.

The store also keeps a generation number for earlier versions of the integration that check this number.
When the endpoint changes, the new generation is higher than the numbers in the configuration and the turn store.
The saved state for the previous endpoint keeps its generation. Versions that check the generation do not use that state for the new endpoint.
Do not change the server URL while an earlier integration version is installed after a rollback.
If HA stopped during a URL change, that version can use the saved state of a different endpoint. Upgrade first, then change the URL.

Cursor-only writes occur at most one time in 5 s. Turn changes save immediately before audio forwarding.
When HA removes the entry from service, it saves pending cursor changes.
A sudden process failure can replay the pending cursor batch.
The next 1 s maintenance tick writes the batch after the 5 s interval.

The protocol has no subscription-ready acknowledgement.
Stored event replay supplies events during connection setup.

To close on playback, a `voice` turn must have a reply boundary and a `playback_start` and `playback_end` for that turn.
The reply boundary is the earliest timestamp of `stt_final`, `stt_final_received`, or a `tts_` marker other than `tts_failed`.
The start timestamp must be after the reply boundary. The end timestamp must be at or after the start timestamp.
The order of receipt does not change these timestamp checks.

A `tts_only` turn, such as an announcement, can close on `playback_end` alone.
The device reports one playback state for media and announcements. An announcement during music sends no playback events, so its turn ends at the 120 s limit.
A new turn can supersede an open turn for the same satellite. An open turn also has a 120 s limit.

The public HA `idle` state does not close it.
HA state observations use proxy quality. Integration timestamps use measured quality.
The server checks record completeness from the necessary `stage` values.

The integration saves the open turn IDs before audio forwarding.
After an HA restart on the same endpoint, those IDs receive `turn_superseded` with `reason=restart`.
They do not resume or get a complete status.
A server outage can prevent these markers.
The server deadline then gives the previous turn an `incomplete` status.

An unavailable server shows a repair issue. A rejected token starts reauthentication.
Check its URL, token, provisioned keys, and process status.
STT endpoint settings do not change with server health.
Offline fallback observations stay local when the record server is unavailable.

The ledger deadline tick runs at 1 s intervals, but unchanged state does not cause a store write.
Server health checks run at 30 s intervals when healthy and 5 s intervals after an unsatisfactory health result.
If the server rejects the token, new server requests stop until HA reloads the entry.
Each request has its 200 ms health check.

After three event or store failures with no good event between them, a repair issue identifies the satellite key.
Each retry has a debug log without tokens, reply text, or the error message.
Retry intervals are 1, 2, 4, 8, 16, then 30 s. A good event clears the failure count and repair.
A refused event does not increase the cursor. Repair the stream or storage to remove the cause.

Closed local records stay for at most 10 s, with a maximum of 128 closed records for each entry.
The 10 s interval includes the parent-turn window and the server's 5 s reorder window.
The integration also removes the connected IDs and pending markers of those records.
The server, not the local cache, keeps the historical records.

No P0 or P1 acceptance result is available in this repository. These procedures are not device-trial results.

## Removal

To delete one entry:

1. Open **Settings > Devices & services > assist-live**.
2. Open the menu of the entry and select **Delete**.

HA removes the STT, TTS, and latency sensor entities of that entry.
The integration stops the event subscriptions and closes the server connections of that entry.
The other entries continue to operate.

When HA stops or reloads an entry, the integration writes its turn store.
If that write is not satisfactory, the integration keeps the turn state in memory for the next setup of the entry. An HA restart clears this state from memory.

To remove the integration files, first delete each assist-live entry.
Then remove the `custom_components/assist_live/` folder and restart HA.

These items stay after you delete an entry:

- The pipelines that the integration made. They keep the IDs of the removed engines. Delete them in the voice assistant settings, or select different engines. Select a different pipeline on each satellite that uses one of them.
- The turn store file `.storage/assist_live.<entry ID>.turns` in the HA configuration folder. It contains open turn IDs and event cursors. You can delete it after you delete the entry.
- The server records and the integration token. If no other HA entry uses the token, remove it from the server configuration.
