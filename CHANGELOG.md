# Changelog

## 0.1.0-alpha.1 (2026-12-06)


### Features

* add a boundary annotation tool and a volunteer recording kit ([65f1653](https://github.com/legion-works/assist-live/commit/65f16533656dfcaa546e50f594c23cc9c816fb73))
* add bounded STT failover in Home Assistant ([e430a82](https://github.com/legion-works/assist-live/commit/e430a8217b0f21f7d0fa2825d091370af288b6f7))
* add device replay and playback calibration tools ([d7f1a7c](https://github.com/legion-works/assist-live/commit/d7f1a7c5bb1c9786d929e90759f56c33e47a87fd))
* add pause and prefix interval labels to the corpus ([cf57860](https://github.com/legion-works/assist-live/commit/cf5786067f6032c519b4768d15e5bd0ebb773c76))
* add per-satellite STT and TTS forwarding entities and the turn ledger ([2dee29a](https://github.com/legion-works/assist-live/commit/2dee29a398a44db1ee73ff68f42ad890dab2a9ff))
* add the frozen test corpus contract and checks ([0cdd1c1](https://github.com/legion-works/assist-live/commit/0cdd1c11dfdac00222c02b4e353a9244d5d14d85))
* add the P0 and P1 report, the native-function matrix, and turn-linked operation records ([4b20f13](https://github.com/legion-works/assist-live/commit/4b20f13156e0efbae308a5368af0915caea2f0a2))
* add the reconfigure flow and close the Gold code rules of the quality scale ([1d03bac](https://github.com/legion-works/assist-live/commit/1d03bac81bf4f2dd5c6b1f7c3145e166b76190e5))
* add the virtual intent and operation test records harness ([468a605](https://github.com/legion-works/assist-live/commit/468a6059983d9b7fc7c3e207a22f8bc108b23ad2))
* **config:** let the options flow change the fallback engines ([fcc3030](https://github.com/legion-works/assist-live/commit/fcc3030581cec12fdc18479b3d98bf816f80017d))
* continue TTS fallback from the server sentence position ([7a3a574](https://github.com/legion-works/assist-live/commit/7a3a574c50f760bb9fdda4d9619100c3277437fe))
* decide P1 pause cuts from the stored end-decision audio position ([2c3e7ac](https://github.com/legion-works/assist-live/commit/2c3e7ac9e1f8f25d9ac3ea55ed48bebdb6341869))
* **diagnostics:** give the counter start time and pin the client with the safe turn open ([f78411e](https://github.com/legion-works/assist-live/commit/f78411e2c096ba7686abf317afb18e8938188130))
* follow the quality-scale Bronze rules that apply to a custom integration ([26d465a](https://github.com/legion-works/assist-live/commit/26d465addf37fd00115e99944d49e3c3aa4c7f20))
* import the replay corpus from Timers and Such v1.0 ([ce6210d](https://github.com/legion-works/assist-live/commit/ce6210d6954ce68276567648f9da20646c78b60b))
* **ledger:** record HA receipts apart from server stages and keep refused late opens from blocking events ([f2a8360](https://github.com/legion-works/assist-live/commit/f2a83602e354943620e77b69fb5ad355752c1680))
* **llm:** tell agents that satellite replies are spoken ([b6475af](https://github.com/legion-works/assist-live/commit/b6475afa6ff7039ab7204c8a532b4763ed21d843))
* log the timing of each TTS start step ([ee3b927](https://github.com/legion-works/assist-live/commit/ee3b92734c26454fb4f5457c28628c1d8ea37507))
* meet the Silver quality-scale rules except reauthentication ([ca63321](https://github.com/legion-works/assist-live/commit/ca63321319e0fea994ff8a42755cfb7317217b2e))
* play local TTS audio in its declared format ([caf6ad2](https://github.com/legion-works/assist-live/commit/caf6ad26d350c63e53b5ea609dc58accfeddae06))
* record the audio samples handed to the server before an STT fallback ([d7d21df](https://github.com/legion-works/assist-live/commit/d7d21dfa297e818ccb141a9c1602e9224853ba13))
* record the Marketplace status as pending release ([33b8626](https://github.com/legion-works/assist-live/commit/33b86262795f5002a183d3381c5076bf6603ad4c))
* record the per-satellite pipeline contract ([0d1e297](https://github.com/legion-works/assist-live/commit/0d1e2976606baaa480f96fd12f6c6a8ed783e406))
* ship the integration icon for the Home Assistant frontend ([4649f7f](https://github.com/legion-works/assist-live/commit/4649f7f5c792d620bfb9953382fc3917f9c72403))
* show assist-live modes, destinations and turn latency in Home Assistant ([f97ea5d](https://github.com/legion-works/assist-live/commit/f97ea5dfce7b0f15896fc0def4abfd6f37c1062a))
* start reauthentication on a refused token and check the token before setup ([9850ec0](https://github.com/legion-works/assist-live/commit/9850ec0414422e7a1b666d0a9088cd5d6361a481))
* stream TTS text and continue on the fallback engine ([de41a38](https://github.com/legion-works/assist-live/commit/de41a3829bf6264bb91d6746715d6df2b0f3f443))
* **stt:** send the names that Assist can use to the server as STT hints ([eaa6e59](https://github.com/legion-works/assist-live/commit/eaa6e59db8edc23e1feca423ad1a851ee43270ac))
* **tools:** add a hardware mode to the fault runner ([3271071](https://github.com/legion-works/assist-live/commit/32710717a1b1276bb5dfcc10c1eb7c8f278ee0af))
* **tools:** add listened transcripts, the unintelligible status, and one held-out replacement ([09a1202](https://github.com/legion-works/assist-live/commit/09a1202904d1b0ad6d545f618b1293115f30ebec))
* **tools:** add pick buttons, kept text, and an empty-export check to the listening page ([ab011ab](https://github.com/legion-works/assist-live/commit/ab011ab2b98e02d973cfcfd48eca061f9981d9c6))
* **tools:** judge fault trials against the same engine without a fault ([d295adf](https://github.com/legion-works/assist-live/commit/d295adf70fcca04b01c073bc0163b95525a034eb))
* **tools:** measure accuracy against correct transcripts, not prompts ([59dfc0b](https://github.com/legion-works/assist-live/commit/59dfc0ba3f2098ee5c519e7259ac1c44ce09ec01))
* **tools:** qualify recordings before hardware fault trials ([b00be87](https://github.com/legion-works/assist-live/commit/b00be877fdd84ed06b2460d3af2ba8bebfe54c4e))
* **tools:** replace fault trials whose stop missed the stage window ([041ebeb](https://github.com/legion-works/assist-live/commit/041ebeb38b470ca10bac3b3c0e6445c02f62f479))
* **tts:** start the reply stream before slow server audio ([cb16447](https://github.com/legion-works/assist-live/commit/cb1644739da9ce5443f93c1a6ad16664cd3e1ca9))
* use the server under local only only when it reports local destinations ([ecdf066](https://github.com/legion-works/assist-live/commit/ecdf06656de30f49cff973efa1156c866083270c))
* verify the P1 turn profile and require TTS first-byte evidence ([dbb9cd6](https://github.com/legion-works/assist-live/commit/dbb9cd612cdfe845801001b99c223481b91a87e8))


### Bug Fixes

* bind saved turn state to its server endpoint, keep it on aborted reconfigure, and stay readable by the previous version ([e730c40](https://github.com/legion-works/assist-live/commit/e730c40981c553c797c2884335fb5ef4111539f4))
* bound and recover the forwarding runtime ([44f9225](https://github.com/legion-works/assist-live/commit/44f92257f90c10ad75d2f260a72e1da3cc7dabf5))
* clean up every speaker read exit and keep unnamed cloud results ([8212ac2](https://github.com/legion-works/assist-live/commit/8212ac27803754ab23360f92c1d332c623dc50b2))
* close a voice turn only on playback that follows its reply ([5b5dba8](https://github.com/legion-works/assist-live/commit/5b5dba80a57f04d4552b585fd2f9ef8ab74b75af))
* close gaps in the package and test-record gates ([1322441](https://github.com/legion-works/assist-live/commit/13224417c6b747b58b2233a0a7b320cb6e9a7019))
* close STT and TTS lifecycle gaps on recovery, supersession and fallback ([b583df8](https://github.com/legion-works/assist-live/commit/b583df8b55ba9082207f3f4f7f4935b508e9ecf1))
* compare only accepted server URLs and state the reply-start limits ([bf9882b](https://github.com/legion-works/assist-live/commit/bf9882bd5f1ea9419c89c6969887e3f050c41a44))
* count a server failure after the last sentence ([9c4fef0](https://github.com/legion-works/assist-live/commit/9c4fef0c063dada4835515e69ea37795cb5d19c6))
* **diagnostics:** read name hint status from the runtime without a guard ([495d938](https://github.com/legion-works/assist-live/commit/495d938aaebea36c4582507439660fc02f0e51b8))
* find the fallback engines at each use and recover from a failed setup ([3c1b71a](https://github.com/legion-works/assist-live/commit/3c1b71ad892d29f37968fe15fa2f5be988ccc518))
* gate release publication, keep release proposals green, and refuse stale corpus writes ([82ab94f](https://github.com/legion-works/assist-live/commit/82ab94f3fe281b083be1881fc875c30068491892))
* harden the STT and TTS entities ([0952c0f](https://github.com/legion-works/assist-live/commit/0952c0fbc83a6be576afd065f69380f22e518bf6))
* ignore satellite states outside the protocol in the state listener ([f63cfd6](https://github.com/legion-works/assist-live/commit/f63cfd625929b95e64e993a106bdbff82ef2395d))
* keep measurement and fault evidence honest under failures ([c8eab3b](https://github.com/legion-works/assist-live/commit/c8eab3b9057be87ed9c04e332a58a11377e051df))
* keep satellite keys out of diagnostics and logs, and keep event state safe across an endpoint change ([c47a441](https://github.com/legion-works/assist-live/commit/c47a441d51375ccff6ff457e0f04be536990c134))
* keep spaced ordinals whole and report an unavailable announcement as unavailable ([85881e6](https://github.com/legion-works/assist-live/commit/85881e6d8dce4ac0094c9d4fd1ddb8d758a903ed))
* keep the fallback transcript when allowed, refuse a null workflow env, and archive uv.lock ([78b100c](https://github.com/legion-works/assist-live/commit/78b100cb71c2d791f2b89977cd2803dcd49594a4))
* keep the integration loadable after a failed save and attach entities to the satellite ([93a7954](https://github.com/legion-works/assist-live/commit/93a79542b0908496ca47d6e60a8fd4b72ba94e4e))
* keep the validated server URL and compare entries by the client request ([32413ec](https://github.com/legion-works/assist-live/commit/32413ec4b3dff1259415acb0b3b3fa9312fcbbed))
* keep valid stored fallback metadata and clear fallback issues on unload ([2c207c0](https://github.com/legion-works/assist-live/commit/2c207c0d0b31658d5300d014e450e4d5631b38f4))
* key the duplicate check on the encoded host ([c4ca2b1](https://github.com/legion-works/assist-live/commit/c4ca2b1372473f721c270982a2748cf0858e5be4))
* **ledger:** link only server-opened completed turns and record fallback causes ([0cb075d](https://github.com/legion-works/assist-live/commit/0cb075def47dc0c1acf08da11f534e0d63fbd5cd))
* **ledger:** send failure events only after an accepted fallback of the same part ([61b1431](https://github.com/legion-works/assist-live/commit/61b1431369dea5569a48af4132334c2e42f0048d))
* **ledger:** send timing events in the background so no turn waits for them ([4bf63de](https://github.com/legion-works/assist-live/commit/4bf63de89c9d461e45ae6b00d914e43796590047))
* make corpus, probe and gate tools safe against interruption and incomplete evidence ([533167c](https://github.com/legion-works/assist-live/commit/533167cd442fd7219e2daf48f6ed612f1654aaea))
* make measurement and fault acceptance refuse incomplete evidence ([7dcb013](https://github.com/legion-works/assist-live/commit/7dcb0136f5dbf99adde42afb6f5a6da5a465c695))
* make P1 device replay produce pause evidence ([7b2593c](https://github.com/legion-works/assist-live/commit/7b2593cb531a08e7eb2f3486aace1b1e1711d7bf))
* measure acoustic boundaries and the capture origin with honest uncertainty ([304feae](https://github.com/legion-works/assist-live/commit/304feae906d6e69677e394138b4ff46ef64d0077))
* offer the server TTS voices and use the server default voice ([9cc5abd](https://github.com/legion-works/assist-live/commit/9cc5abd3c09f6010985032dd8df12b0b3961fe78))
* refuse clipped P1 fit windows, run the HACS brand check, and correct the docs ([82b48bf](https://github.com/legion-works/assist-live/commit/82b48bfadac8bc5aeaeec3b2ebff52789b6ef1ef))
* refuse equivalent server URLs and answer diagnostics for an unloaded entry ([8193193](https://github.com/legion-works/assist-live/commit/8193193a190265ea44b940ac5483b3ebbefd25f1))
* refuse TTS formats that a WAV header cannot hold ([4851d0f](https://github.com/legion-works/assist-live/commit/4851d0feaf6109c98f9c7e4ff99f0dc82a1515d1))
* reset event cursors on a server change, keep reports on early start, and link fault turns during outages ([8fac664](https://github.com/legion-works/assist-live/commit/8fac664f272db2af428dd1782434988353bb7636))
* route HA pipelines, diagnostics and satellite limits correctly, and cover the config flow ([fadbac4](https://github.com/legion-works/assist-live/commit/fadbac46afb0d50259ec9d3772adbaba1b5b4bc2))
* show current server health in diagnostics apart from last known values ([f5afa59](https://github.com/legion-works/assist-live/commit/f5afa59bf588bc570dafb847d602822ea2380897))
* show only known server destination parts in diagnostics ([c1f9c0b](https://github.com/legion-works/assist-live/commit/c1f9c0b7c1d659c7d3c4935926adfaf7020a7400))
* start the measured turn audio at the pre-roll history ([b016c9a](https://github.com/legion-works/assist-live/commit/b016c9ae61dabad962e5294a20ea9ce5696f58ae))
* **stt_hints:** also send the name hints when a device becomes a child device ([a7cc42c](https://github.com/legion-works/assist-live/commit/a7cc42c67ce1ba8bb4723951f68c2381991ec1d2))
* **stt_hints:** send the name hints again when a device name or area changes ([e485412](https://github.com/legion-works/assist-live/commit/e485412e49768d2334ba255a1807b03082004d63))
* sweep refused-voice repairs only when the server voice list changes ([094e0e7](https://github.com/legion-works/assist-live/commit/094e0e798af542c3f65a0eda38e326889a3c7d36))
* **tools:** accept HA pipeline events without data in the fault runner ([9cf62b9](https://github.com/legion-works/assist-live/commit/9cf62b93e4e42e284997c0ea6f02ddaa0bb9e9ff))
* **tools:** cancel satellite timers around hardware fault runs ([03d4191](https://github.com/legion-works/assist-live/commit/03d41913887b1244df05547fde0ab7760b016015))
* **tools:** cap the idle restarts, test the last mute check, and redact error messages ([6963299](https://github.com/legion-works/assist-live/commit/69632998c620601aae5b9c48909293a2099a80fc))
* **tools:** link test-agent turns through the integration entry and name qualification causes ([f43b479](https://github.com/legion-works/assist-live/commit/f43b479123d85206519253813c7a690fe9c3a111))
* **tools:** name the failure cause of a hardware fault trial ([504b9a2](https://github.com/legion-works/assist-live/commit/504b9a2ec82014092e6df03f987ed0407f6d8034))
* **tools:** refuse redirects in every Home Assistant session of the test tools ([cdf34e5](https://github.com/legion-works/assist-live/commit/cdf34e5fdc30857d6fe31be770eb3f0cf0300e5c))
* **tools:** refuse WebSocket redirects in the pipeline probe ([b94b9b3](https://github.com/legion-works/assist-live/commit/b94b9b3192c1db869bc3cb49f2f52b760dd04c73))
* **tools:** replace hardware trials without correlation and use an interquartile stop margin ([3a1ad53](https://github.com/legion-works/assist-live/commit/3a1ad53c1cf80ff101e301242e5c16f91256020d))
* **tools:** show qualification counts in the fault gate and keep hardware results out of the repository ([ea9333a](https://github.com/legion-works/assist-live/commit/ea9333a001c9a3053354ce2276d1cb87f1618b0a))
* **tools:** spend qualification plays only on stages that still need recordings ([c45a22f](https://github.com/legion-works/assist-live/commit/c45a22f64f397af16ccd6f70d24e662cfa558dfe))
* **tools:** state the unintelligible rule in the measurement rules and name the refused state ([44df2e3](https://github.com/legion-works/assist-live/commit/44df2e3495558cf5238ff4a80fa032acd34251e0))
* **tools:** take the fallback baseline on the trial audio path and calibrate speech stops ([d8895e6](https://github.com/legion-works/assist-live/commit/d8895e6ea6c3266c1d2775745afa9d62e39711c3))
* **tools:** wait for an idle satellite and keep error messages in hardware runs ([04dddb4](https://github.com/legion-works/assist-live/commit/04dddb4021c4144ce9d2a6e98a84dda58a8eb34d))
* wait for the server speaker check and never show no identification as local ([9c99fb0](https://github.com/legion-works/assist-live/commit/9c99fb01d0d08a3a0dbbbed6b1362faceffdaf7f))

## Changelog

## Unreleased

- Add the experimental HA package boundary.
- Add public-tree checks with tests.
- Record the design and upstream contracts.

### Added

- Add STT and TTS forwarding entities and a pipeline for each satellite.
- Add bounded STT fallback with buffered audio replay and local voice detection.
- Stream reply text and audio, with TTS fallback from a recorded sentence position when audio formats agree.
- Show server voices in HA and select fallback engines and their TTS voice through the integration options.
- Send Assist entity names, aliases, and area names to servers that report local STT name hints.
- Give spoken-reply rules to conversation agents that use the HA Assist API.
- Add local-only destination checks, repair issues, privacy-safe diagnostics, and a latency sensor for each satellite.
- Add turn records with parent turns, fallback causes, server-audio sample counts, and HA receipt times.
- Add corpus import, voice-boundary marks, correct-transcript review, device replay, playback calibration, and native-function reports.
- Add simulated and hardware fault runners with recording qualification, same-engine baselines, bounded replacements, and cleanup checks.
- Add the HA quality scale file, field descriptions in the config and options steps, and installation and removal steps.
- Replace rejected access tokens through Home Assistant. The fallback engines stay available while the entry waits for a new token. `assist-live-client==0.1.0a3` is necessary.

### Changes

- The config flow stops a second entry with the same server URL and token. The check ignores the case of the scheme and host, a trailing slash, and a default port. It also stops a second flow that started before the first flow made its entry. Different tokens on one server stay different entries.
- Diagnostics of an entry that is not loaded give the entry state with redacted data, not an error.
- The STT, TTS, and latency sensor entities attach to the device of their satellite. The entity IDs in the registry do not change. The displayed names change:
  - STT: `assist-live <key>` becomes `<satellite device name> STT`.
  - TTS: `assist-live <key>` becomes `<satellite device name> TTS`.
  - Latency sensor: `assist-live <key> last turn latency` becomes `<satellite device name> Last turn latency`.
- Setup removes an assist-live device that has no entities and no satellite connection. The satellite's own device does not change.

### Corrections

- Start slow 22050 Hz replies with 250 ms of silent audio. From HA 2026.11, the converter can give FLAC to the satellite before the server audio. The HA 2026.10 converter buffers the silent audio.
- Find fallback engines again after reload and keep their last known metadata through outages and HA restarts.
- Send timing events in the background so an unavailable record server does not make a voice result wait.
- Show current server health apart from last known values, and bound speaker-result reads. Transcripts do not wait for these reads.
- Refresh STT name hints after changes to device names, areas, or parent devices, and after server restarts.
- Refuse WebSocket redirects in the pipeline probe and send credentials only to the checked address.
- Refuse redirects in the test tools that send credentials to the isolated HA instance.
- Keep the entry loadable when the integration cannot write the turn store as HA stops the entry. The turn state stays in memory until the next good write. An HA restart clears it.
- Do not open an older pending turn again after a newer turn of the same satellite opened.
