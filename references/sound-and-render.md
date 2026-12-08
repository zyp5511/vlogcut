# Sound, Captions, and Rendering

## Find music and narration

- If the [Epidemic Sound MCP](https://developers.epidemicsound.com/docs/mcp/) is available, search for music by mood, genre, or BPM. You can also choose from the user's music library or a licensed catalog such as [Incompetech](https://incompetech.com/music/royalty-free/). Verify the terms for each track, and record title, creator, source, license, and excerpt in the cut plan. Use preview-only audio for selection.
- For the sound of Douyin vlogs, audition the [Qishui travel playlist](https://m.douyin.com/qishui/playlist/7484819658869295145) or [Douyin music charts](https://music.douyin.com/qishui/share/playlist?playlist_id=7458480994644787235) by scene. If [DataXAPI MCP](https://dataxapi.com/zh/docs/mcp/) is available, look up `douyin.trends.list` with `board=music`. Record the artist and exact version of candidates. When the user wants to add the song in Douyin, deliver a base edit with dialogue and location sound and record the song, artist, version, source in-point, and intended timeline placement. Add platform music within the platform's available uses. For a local export, source an audio file with rights for synchronization. Record discovery links and license evidence separately.
- For narration, audition one line of useful, verified context. For Mandarin, you can use a preset voice from local [Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) or an available [ElevenLabs TTS skill](https://github.com/elevenlabs/skills/tree/main/text-to-speech). Check place names and pauses, and leave space for the companions' own voices.

## Reproduce picture and sound from the cut plan

Media paths are relative to `cut.json`. Times are in seconds. In this example, the first shot uses source time 1.2 through 4.7. The picture cuts to a reaction still from the same moment while the original line continues for 0.7 seconds. Use that reaction when the scene supports the connection.

```json
{
  "width": 1280, "height": 720, "fps": 30,
  "music": {"cues": [
    {"source": "music/piano.wav", "at": 0.6, "start": 4, "duration": 4.5,
     "gain_db": -13, "fade_in": 0.3, "fade_out": 0.5,
     "levels": [{"start": 0.8, "end": 3.8, "gain_db": -12}]},
    {"source": "source/scene.mov", "at": 3.5, "start": 4.7, "duration": 0.7,
     "gain_db": 0, "note": "Carry original sound over the reaction still"}
  ]},
  "shots": [
    {"source": "source/scene.mov", "start": 1.2, "duration": 3.5, "audio": "keep",
     "caption": {"text": "Monument Valley", "at": 0.3, "duration": 2.4},
     "note": "Establish the speaker and the location verified in the original"},
    {"source": "source/reaction.jpg", "duration": 2.8, "audio": "mute",
     "note": "A companion turns in response at this moment"}
  ]
}
```

**Carry sound across a cut.** `music.cues` can mix any local source with audio, including original video, synchronized WAV, music, and narration. `at` is the timeline in-point and `start` is the source-audio in-point. `gain_db` sets the added gain. For dialogue, match the original shot's level. In an L-cut, continue sound from the outgoing shot's out-point, as above. In a J-cut, start the incoming sound under the previous picture, then hand it off to the new shot's audio. Add only the portion spanning the cut so it plays once. If phone audio starts after the picture, check the offset by listening and create an aligned WAV if needed. Listen to the full exchange around the cut.

**Score a run of shots.** After the story works in the rough cut, choose where one cue should carry a group of actions. Use a continuous entry in `music.cues` across the sequence. Time its ends from musical phrases and beats. Use `fade_in` and `fade_out` to shape how it enters and leaves. Use a continuous excerpt when it covers the scene. When a splice is needed, find compatible beats and phrase boundaries and listen through the join and final note. Location sound can carry a scene on its own. A melody can return at the end if it serves the ending.

**Duck music for dialogue.** Mark actual speech, laughter, and responses using rough-cut transcripts or original audio checked against the timeline. Combine closely spaced lines into one dip and recover smoothly in longer gaps. Listen through changes in the room tone and picture cuts. Each `gain_db` in `levels` adds to the base gain. For `music.cues`, time each window from the start of that cue. In the example, music ducks by an extra 12 dB from edit time 1.4 through 4.4. With legacy `music.source`, `music.levels` uses the full timeline starting at 0. In the MP4, check the lead-in, dialogue, recovery, and phrasing through the next scene.

**Place location labels.** A shot can have a `caption`. Its `at` is relative to the shot, and its `duration` should give viewers time to read the full line. The renderer uses Pillow and installed fonts. To choose a font, set `font` at the top level of the cut plan to a readable font file that supports the language. Check the rendered glyphs and face placement. If the title is already in the source image, keep it legible there.

**Record music attribution in the cut plan for local delivery.** The local MP4 can end on the story, with the track details kept in the plan. Add a separate credit or put attribution on screen only if the user requests it or the applicable publication terms require it. Use the destination's description field or another permitted location when the license calls for attribution and allows that placement.

**Transitions and inputs.** Use a straight cut for ordinary changes. For a dissolve, put `"transition_in": {"type": "dissolve", "duration": 0.5}` on the incoming shot. See [polish tools](hyperframes.md) for short flashes or dips to black. Transition overlaps shorten the edit. Recompute later cue points from the actual overlaps. Media fits proportionally by default. Use `framing` to crop portrait footage. Convert HEIC to SDR JPEG, and tone-map HDR video to an SDR copy. If the level jumps between recordings, use the shot's `gain_db`, listen, and leave headroom.

Run `python3 scripts/render.py /path/to/trip/cut.json /path/to/trip/preview.mp4`. The render and review scripts look for FFmpeg and FFprobe on PATH or in `~/.cache/personal-vlog/bin/`. You can also set `FFMPEG` and `FFPROBE`. Keep all selected footage, processed audio, and music used by the plan in the trip directory so it can render again.
