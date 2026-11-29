# TTS fallback

The integration is experimental and has no release.

## Text and voice

The entity reads each HA text part one time and sends it to the server without a full-reply wait.
It keeps a copy for fallback. The copy has a 16,384-character limit, not a byte limit.
Empty parts do not increase the copy.
Above this limit, the entity marks `tts_failed` and gives `HomeAssistantError`.
It does not cut the reply or retry it.

The client owns the protocol message size checks.
A part that cannot fit a protocol message starts fallback before server audio.

The pipeline selects the voice through the `voice` option.
The entity sends that value unchanged.
The voice selections and default option come from server health, not the fallback engine.
A missing voice option sends no voice. The server uses its default voice.
An older server without a voice list gives no voice selections or default option.

The integration option `fallback_tts_voice` selects a voice from the fallback engine.
An empty selection uses that engine's default voice, also for entries without this option.
The integration does not send a server voice to the fallback or a fallback voice to the server.

If the server refuses a voice with `unknown_tts_voice`, the request uses fallback.
A repair issue gives the refused voice ID and TTS entity, without reply text.
Select a voice from the current server list in the pipeline or request.
The issue clears after a satisfactory request with that voice or when a subsequent server list includes it.

## Server and fallback

The health check has a 200 ms limit, different from turn setup.
The server path uses the two flags `healthy=true` and `capabilities.tts=true`.
An older health response without `capabilities` selects fallback.
STT uses the same rule with `capabilities.stt`.

The fallback is not necessary at integration setup.
Each fallback request finds the current engine by entity ID, not the object from setup.
During an engine outage or reload, HA storage keeps its last known languages, default language, and string-valued default options.
This metadata belongs to that entity ID. An engine with a different ID does not use it.

Without stored or known metadata, the fallback language list is empty.
Server voices stay server-owned. Each new fallback response has its own audio format check.

The repair issue `fallback_tts_unavailable` names a missing engine.
It clears on the next engine lookup or due maintenance health read after recovery, also during a server outage.
If the turn must use that engine, TTS gives `HomeAssistantError: fallback TTS unavailable`.
The ledger records `fallback_unavailable` and `tts_failed`, and the usual failure event applies.
A missing engine does not stop a satisfactory server turn.

Property reads do not make a missing-engine repair issue.
Maintenance makes it only with HA state `CoreState.running`, not during startup.
A turn that must use the missing fallback makes it, also during startup.

Before server audio, a failure starts fallback with a new text generator.
The generator supplies the kept parts and then the new parts, each one time.
A server format without audio also starts fallback.
An engine with streaming input can supply audio before HA finishes the text.
For other engines, the public HA adapter waits for the full text and makes the full audio file.

After server audio, continuation is possible only with a server that advertises `capabilities.text_positions=true` in its health response.
The entity requests positions only when that flag is `true`.
Each `sentence_end` can give `text_end`, a Unicode code-point count from the start of the request text.
The position gives the end of a sentence in the text. It does not give a position in the audio.

After an audio failure, each new text part starts a new 2 s wait.
If the text input ends with no error, the entity gives the fallback `full_text[text_end:].lstrip()` from the last marker.
If there is a text input error, the entity stops the audio and reports a failure.
The same rule applies if the entity gets no new text or end of input in 2 s.
If the server stops during the next sentence, fallback starts that sentence again and speaks the remaining text.
If the provider sends a marker late, fallback can speak more than one sentence again.
The entity sends server audio without a wait for the next marker.
The entity does not find sentence boundaries itself.
See the [server protocol](https://github.com/legion-works/assist-live-server/blob/477a59417ca83934c5f0b2581f7d2c056967f9b2/docs/protocol.md) at client release revision `477a594` for position rules.

An older server without `text_positions` uses the failure path with the full text, not continuation.
The same rule applies when no marker comes or the last marker has no `text_end`.
The client refuses a position greater than the sent text length with a protocol error.
If no previous position is available, this error uses the failure path with the full text.

Continuation is possible only with the same codec, sample rate, sample width, and `channel` count.
The entity reads the fallback response extension and WAV header to check these values.
Only PCM WAV with the same format can continue.
The entity removes the fallback WAV header before it appends the PCM.
Other formats, invalid headers, and format differences stop the audio.

The WAV parser skips other RIFF chunks before `data`.
It uses only `fmt` and `data` to check the format and supply PCM.

If no sentence position is available, the entity stops the audio.
Without a marker, the entity cannot know which sentences the server sent.
This condition uses the same failure event and optional notification as a format difference.
The integration does not run the conversation or the device operation again.

## Failure events and notifications

If there is a fallback error or fallback cannot continue the audio, the entity records `tts_failed` and fires `assist_live_tts_failed`.
The event data contains `satellite` and the reply in `text`.
After a text input error or timeout, the event contains only the text that the entity received.
Diagnostics and timing records do not contain this text.

If the server stops after all sentences are complete, the listener heard the full reply.
The integration counts this condition in the diagnostics counter `late_server_failures`.
It keeps the type-only error log, but it does not mark `tts_failed`, fire the failure event, or send a notification.

The config flow has a `notify_tts_failure` setting, with a default of `false`.
When this setting is on, the entity calls the public `persistent_notification.create` service after a TTS failure.
The call uses `message` for the event text and `title` for `assist-live TTS failed`.
It supplies no target and no `notification_id`. HA makes a different notification for each failure.

The notification stays in the HA frontend until an operator dismisses it.
This option does not add a dependency or send the text to an external notification provider.

The public interface is `hass.services.async_call(domain, service, service_data, blocking=True)`.
The domain is `persistent_notification`. The service is `create`.
See the [HA service documentation](https://www.home-assistant.io/actions/persistent_notification.create/).

## Diagnostics and logs

The integration records `tts_first_text` for the first HA text and `tts_audio_received` for the first server audio byte.
The server owns `tts_first_byte`, `tts_sentence`, and `tts_last_byte` on the server path.
On fallback, the integration records `tts_first_byte` for the fallback engine, also for a mid-turn continuation.
Server-path failures stay in local diagnostics. Only fallback failures give integration-owned `tts_failed` timing events.

The server must first accept `fallback_used` with `part: tts` for the same turn.
Without that accepted marker, the failure stays in local diagnostics, also before the integration adds a destination row.

Look for `TTS start slow` in the HA log when a reply starts late.
The integration gives a warning if HA gets the stream more than 2 s after the request starts.
The same limit applies to the first text from HA.
The limit also applies if the stream cannot start, for example when a new turn replaces the current turn.
Only one warning occurs for each turn.
The warning measures the start of the stream, not the time when the reply is heard.
With an early start, HA gets the stream with silence before synthesis ends, so slow first server audio alone gives no warning.
For that delay, use the `first_server_audio` debug line.
The warning gives the turn ID, the satellite position, and the time from the start of the request in `elapsed_ms`.

Compare `store_save_ms`, `health_ms`, and `connect_ms` to see how long each step took.
The save time includes `turn_store_lock_wait_ms`.
The connect time includes `connect_save_ms`.
If the turn is not open, the connect time also includes `open_post_ms` or `concurrent_open_wait_ms`.
The connect save time includes `connect_turn_store_lock_wait_ms`.
The integration logs each lock wait after the save releases the lock.

The text, format, audio, silent audio, fallback, and stream times are from the start of the request.
A `-` means the step did not occur before the warning.

Set `custom_components.assist_live.tts_timing` to `debug` to see `TTS start timing` lines for each step, also after the warning.
The health line gives the selection result.
The `early_silence` line shows that the integration selected a start with silent audio. It does not show that HA read it.
The `first_server_audio` line shows when the integration got the audio from the server, not when HA read it.
These lines do not contain reply text, voice names, satellite keys, tokens, or URLs.

Diagnostics give the protocol version, failure counts, and the number of TTS entities in each fallback mode.
The modes are `streaming` and `full_file`.
The counts start at integration setup and include `fallback_used`, `stt_failed`, and `tts_failed`.
The `late_server_failures` counter also starts at integration setup.

If the server gives a 22050 Hz format but no audio in 1 s from the TTS request, the integration can start the stream.
The stream gives 250 ms of silent audio before the server audio.
From HA 2026.11, the converter can give FLAC before it gets the server audio.
The HA 2026.10 converter buffers the silent audio, so it does not give FLAC before it gets server audio.

The `early_reply_starts` counter starts at integration setup.
For each turn, `reply_start` is `early` if the integration selects the start with silent audio, and `null` if it does not. It stays `early` when a fallback follows.
The `audio_format` field gives the format that the server declares, also if it sends no audio.

The `reply_start`, `early_reply_starts`, and `tts_audio_output` fields give the output that the integration selects. They do not show that HA read the silent audio or that the satellite played it.
The `tts_audio_output` field gives the output type:

- `streamed`: The server sends audio before the integration starts the output.
- `early_start`: The integration selects a start with silent audio. If a fallback follows in the same stream, this value changes to `in_stream_fallback`.
- `in_stream_fallback`: The fallback adds compatible PCM to the same stream.
- `fallback`: The integration uses the complete response from the fallback engine.
- `unknown`: The integration did not select an output.

The field `server_healthy` shows the result of the last health check, not the cached server response.
It is `false` before a satisfactory check and during a server outage.
The field `server_last_healthy` gives the UTC ISO time of the last satisfactory check, or `null` before one succeeds.

The group `server_last_known` contains the last known `local_only`, `destinations`, `tts_voice_count`, and `tts_default_voice` values.
It is `null` before a satisfactory check. An unsuccessful check does not change these values or the time.
Recovery changes `server_healthy` to `true` and updates the time and last known values.

Diagnostics do not include the top-level fields `server_local_only`, `server_destinations`, `server_tts_voice_count`, and `server_tts_default_voice`.
Diagnostics contain no text, transcript, token, URL, or audio.
Failure logs contain the error type only, not its message or traceback.
