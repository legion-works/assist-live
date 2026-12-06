# Contribute voice recordings

Recordings from different speakers help the project test where Assist ends a turn and which words it recognizes.
A pause can sound like the end of a command. The words after the pause can change what the command does.

## Before you record

Contribute only if you are 18 or older and agree to the [CC0-1.0 terms](https://creativecommons.org/publicdomain/zero/1.0/legalcode.en).
The GitHub issue shows your recordings, phrase list, and account to the public. Your voice can identify you.

Record only your voice, in a quiet room. Do not include names, addresses, or other personal data.
Do not send recordings of household conversations. Use only the test commands below.

## What to record

Read each command one time at your usual speaking speed. Use one file for each command.
Some commands are less than one second long. Use your usual speaking speed for these commands too.
At `[pause]`, make one natural pause of about half a second. Do not say the word "pause" or change the pause with an editor.

| File | Command |
| --- | --- |
| `01.wav` | `Lights on` |
| `02.wav` | `Lights off` |
| `03.wav` | `Stop` |
| `04.wav` | `Fan on` |
| `05.wav` | `Fan off` |
| `06.wav` | `Cancel the timer` |
| `07.wav` | `Pause the timer` |
| `08.wav` | `Resume the timer` |
| `09.wav` | `Set a timer for one minute` |
| `10.wav` | `What is the temperature?` |
| `11.wav` | `Open the blinds` |
| `12.wav` | `Close the blinds` |
| `13.wav` | `Dim the kitchen lights` |
| `14.wav` | `Set the volume to twenty percent` |
| `15.wav` | `Set the thermostat to twenty degrees` |
| `16.wav` | `Turn on the [pause] kitchen lights` |
| `17.wav` | `Turn off the [pause] hallway lights` |
| `18.wav` | `Turn on [pause] the fan` |
| `19.wav` | `Turn off [pause] the test switch` |
| `20.wav` | `Set a timer for [pause] five minutes` |
| `21.wav` | `Set a timer for [pause] thirty seconds` |
| `22.wav` | `Add [pause] one minute to the timer` |
| `23.wav` | `Set the lights to [pause] fifty percent` |
| `24.wav` | `Set the volume to [pause] thirty percent` |
| `25.wav` | `Set the thermostat to [pause] nineteen degrees` |
| `26.wav` | `Open [pause] the blinds` |
| `27.wav` | `Close [pause] the blinds` |
| `28.wav` | `Turn off the test light [pause] in five minutes` |
| `29.wav` | `Turn on the test fan [pause] in two minutes` |
| `30.wav` | `Turn off the test switch [pause] in ten minutes` |

## How to record

Use the free audio recorder on a phone or computer. Start the recorder before you speak and stop it after the last word.
Do not say a wake word.

You can also use [Assist pipeline debug recordings](https://www.home-assistant.io/integrations/assist_pipeline/#debug-recordings) on an isolated Home Assistant test instance.
Use only the command audio (`01_stt-*.wav`), not the wake audio or the debug folder.
If the pipeline stops recording at a pause, use a different recorder for that command.
Disable debug recording after the test.

Use 16 kHz mono 16-bit PCM WAV files. If the recorder uses a different format, change each file with [FFmpeg](https://ffmpeg.org/):

```sh
ffmpeg -i input.m4a -map_metadata -1 -ac 1 -ar 16000 -c:a pcm_s16le 01.wav
```

Use the file names in the command list. Listen to each WAV file before you send it.
Do not send a file with other voices or words that the recorder did not record in full.
Do not send a file with personal data in the audio or file metadata.

## Make the phrase list and send the files

Make a CSV table with one row for each file. Write the words you said. They can be different from the prompt.
Put `[pause]` where you paused in the `words` column. Set `pause` to `yes` or `no` for each file.
If the words contain a comma, put the words in double quotation marks.

```csv
file,words,pause
01.wav,lights on,no
16.wav,turn on the [pause] kitchen lights,yes
```

1. Put only the WAV files in one ZIP, with no subfolders. Keep the ZIP at or below 25 MB.
2. Open a [public recording issue](https://github.com/legion-works/assist-live/issues/new?template=recordings.yml).
3. Give the device and microphone types and the room type. You can also give a general language or accent description.
4. Paste the CSV table into **Phrase list** without the code fences.
5. Attach the ZIP. Read and select each consent checkbox before you send the issue.

## Review and removal

Maintainers listen to the files and check the phrase list against the audio. They can reject a file or request a correction.
Maintainers can publish accepted files as CC0-1.0 test data. Anyone can copy and share them.

To request removal, comment on your issue. Do not include personal data.
Before publication, maintainers will remove your files from the proposed test set on request.
If maintainers froze the set but did not publish it, they will replace it before publication.

After publication, maintainers will not use the files in future sets. They cannot recall public copies or cancel CC0.
If you edit or close the issue, others can keep their copies.

## Maintainer import

The corpus tools do not import a GitHub ZIP. Use the consent bundle procedure after review.
Get approval for the source before import. Check the issue consent. Keep the issue record and the ZIP SHA-256 external to Git.

Use anonymous speaker and consent IDs. Do not put the account name or issue URL in the corpus records.

Check the ZIP listing for duplicate names, paths, or files not in the phrase list. Reject the ZIP if it contains these items.
Use a new audio directory external to Git for each contribution. Save only the listed WAV files. For example:

```sh
unzip -l "$ISSUE_ZIP"
sha256sum "$ISSUE_ZIP"
unzip -p "$ISSUE_ZIP" 01.wav > "$CORPUS_AUDIO/01.wav"
sha256sum "$CORPUS_AUDIO/01.wav"
```

Read the table as CSV. Check the words and what the command does. Do not copy the `[pause]` mark into the transcript.
Use the [corpus contract](testing/corpus.md) to make the JSONL records.
Use `CC0-1.0`, `source_uri=consent:CONSENT_ID`, and the ZIP SHA-256 as `source_revision`.

Add the [redacted consent record](testing/recording-consent.md#public-index). Keep all audio external to Git.

Keep one speaker in one partition. [Mark the boundaries](testing/corpus.md#manual-boundary-procedure) on the page that `build` makes.
Use `CORPUS_LABELS` for the JSONL draft, `CORPUS_SPLIT` for its partition, and `ANNOTATION_JSON` for the page export.

```sh
uv run --locked python tools/annotate_corpus.py build --labels "$CORPUS_LABELS" --audio-root "$CORPUS_AUDIO" --split "$CORPUS_SPLIT" --output "$ANNOTATION_DIR"
uv run --locked python tools/annotate_corpus.py import --labels "$CORPUS_LABELS" --audio-root "$CORPUS_AUDIO" --split "$CORPUS_SPLIT" --input "$ANNOTATION_JSON"
```

The import command reads the page export, not the issue phrase list. Run the [corpus check](testing/corpus.md#fetch-and-check) before a freeze.
