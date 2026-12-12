# Reviewing sound with different agent capabilities

Use this route wherever the editing instructions ask to listen, compare music, or approve a mix. Check the current agent's inputs before claiming a listening pass. A shell that plays computer audio, a waveform, an ASR response or a successful FFmpeg run gives no proof that audio reached the model.

## Choose the available route

- **Audio input.** Pass the actual short WAV or a video with sound through an audio-capable input. Verify it arrived as audio. If audio was omitted or truncated, split it smaller and retry. Listen to the original exchange, then to the exported mix at normal speed with time-aligned frames. Check words, interference, musical character, the entry and return of the beat, and the last decay. Record which file and intervals you heard.
- **Images and text.** Read the aligned sheets, text timeline and diagnostics below. Check the movement in frames around each intended accent. A still every two seconds is an overview. Use the actual frames on either side of a cut for timing. Use transcripts to find words and possible interruptions, and the music track to find candidate accents, gaps and changes in strength.
- **Text only.** Read the JSON and TSV, use source notes with times and verify stream lengths, speech ranges, clipping warnings, cue placement and measured levels. If possible, hand visual and listening checks to a capable reviewer. Do not infer a visual action, exact lyric, emotion, distortion, musical taste or intelligibility from numbers alone.

Capabilities apply separately to each agent. In an authorized team, let the editor or another audio-capable reviewer hear the relevant excerpts once and return observations with their timestamps. Other agents can use those notes with attribution. If nobody can hear the mix, finish the supported checks, keep uncertain speech intact, supply the playable excerpt at the existing checkpoint and say what remains unverified. Keep private footage local unless the user authorized transfer. Avoid new uploads or account connections for review.

## Deliver a listening excerpt to an audio-capable model

Use the runtime's documented media input. For example, in a code-mode session that actually provides `tools.exec_command` and the `audio` output helper, send one generated WAV at a time. Run from the trip directory and substitute the actual relative path. Never print the payload.

```javascript
const wav = await tools.exec_command({
  cmd: "python3 -c \"import base64,pathlib; print(base64.b64encode(pathlib.Path('review/sound/listen-01.wav').read_bytes()).decode())\"",
  max_output_tokens: 600000
})
const data = wav.output.trim()
if (wav.exit_code === 0 && /^UklG[A-Za-z0-9+/]*={0,2}$/.test(data)) {
  audio({type: "audio", mimeType: "audio/wav", data})
} else {
  text("WAV unavailable or incomplete")
}
```

Confirm the next result contains the audio itself before relying on it. When only text or images arrive, use the evidence route. Do not ask another agent to listen without checking that it has audio input.

## Produce portable local evidence

Run from the skill directory with FFmpeg and FFprobe on PATH. Use a new review directory each time. The core report uses the Python standard library. Pillow adds picture sheets.

```bash
python3 scripts/render.py trip/cut.json trip/final.mp4 --music-stem trip/score.wav
python3 scripts/review_sound.py trip/final.mp4 --out trip/review/sound \\
  --music-stem trip/score.wav --anchor 12.67 --anchor 41.90 --clips --sheets
```

The stem is optional. Both `render.py` and `audition_music.py` accept `--music-stem NEW.wav` for scored renders. It contains the timeline's music after ducking and EQ, before final mix limiting and mastering. Match the exact export and local time zero, including initial silence. A raw song or a separately mastered dialogue export cannot substitute. The duration check cannot detect a shifted track of the same length. For an existing MP4 without a stem, omit that flag and attribute measurements to the whole mix.

- `report.json` records the audio stream, loudness, clipping and silence diagnostics, transcript source, file times, measurements and limitations. `timeline.tsv` aligns one-second RMS levels (dBFS) with overlapping text. Blank levels mean unavailable. The -120 dBFS floor is digital silence for this analysis. Never subtract dB columns to estimate speech or assume a gap without music is silent.
- Mark picture events in **seconds relative to this export**. For a preview, subtract the window start first. Each `--anchor` checks for a prominent low-frequency peak within 200 ms. Positive offset means the candidate is late. A missing peak is normal for many musical phrases. A kick, wind, impact and voice can all cause a peak. Check against the isolated music and actual picture before moving a cut.
- `--sheets` creates 20-second filmstrips with mix, music, bass, anchor and transcript lanes. `--clips` creates short mono listening copies around anchors. Without anchors it covers the whole file with overlapping excerpts. Follow the report's clip times. These copies help with content and timing. Use the stereo master for tonal balance and phase.
- Import existing timed text with `--transcript dialogue.srt` or UTF-8 TSV with start seconds, end seconds and text separated by tabs. With Swift, macOS 26+ and a locally installed speech language, try `--mac-locale zh-CN` or the recorded language. Otherwise `--asr-audio` extracts a 16 kHz mono WAV for an available local recognizer. Rerun with the aligned transcript in a fresh directory. Without ASR, mark speech unknown. ASR may join unrelated lines, mishear names or drop laughter. Do not publish it as verified captions.

## Pass the evidence to the next editor

Give the export name, time origin, interval, evidence type (heard, observed, transcribed, measured or reported by another reviewer), decision and any unresolved issue. A technical pass can establish that music lasts through a sequence and that a low-frequency peak aligns with a cut. Only a listening pass can establish whether the groove carries the sequence or a vocal competes with the family.
