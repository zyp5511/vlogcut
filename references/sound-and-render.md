# Sound, Captions, and Rendering

## Find music and narration

Follow [music direction, scoring, and mixing](music-and-sound.md) to align on delivery destination, sonic direction, and vocal policy before choosing tracks.

- Prefer the user's own local music, a licensed catalog such as the [Epidemic Sound MCP](https://developers.epidemicsound.com/docs/mcp/), or the built-in zero-key finder `python3 scripts/find_music.py search --vibe <airy|editorial|film|kinetic|ambience>` (Openverse: Jamendo music & Freesound ambient beds, saving `.license.json` attribution automatically on `download`). Avoid dated generic stock loops chosen only by filename, and never lay prominent singing over active dialogue. Verify the terms for each track, and record title, creator, source, license, and excerpt in the cut plan.
- For Douyin, Xiaohongshu, or Reels vlogs, audition the [Qishui travel playlist](https://m.douyin.com/qishui/playlist/7484819658869295145) or [Douyin music charts](https://music.douyin.com/qishui/share/playlist?playlist_id=7458480994644787235) by scene, or look up `douyin.trends.list` (`board=music`) if [DataXAPI MCP](https://dataxapi.com/zh/docs/mcp/) is available. When the user plans to add a trending song inside the platform, render a clean location-sound master with `python3 scripts/render.py cut.json platform-master.mp4 --no-music` (strips only `role: "music"` cues while keeping dialogue/narration/SFX) together with the song, artist, version, source in-point, and timeline cue sheet. For a local export, source an audio file with synchronization rights. Record discovery links and license evidence separately.
- For narration, audition one line of useful, verified context. For Mandarin, you can use a preset voice from local [Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) or an available [ElevenLabs TTS skill](https://github.com/elevenlabs/skills/tree/main/text-to-speech). Mark narration cues with `"role": "narration"` so they automatically trigger music ducking, and leave space for the companions' own voices.

## Reproduce picture and sound from the cut plan

Media paths are relative to `cut.json`. Times are in seconds. In this example, the first shot uses source time 1.2 through 4.7. The picture cuts to a reaction still from the same moment while the original line continues for 0.7 seconds. Use that reaction when the scene supports the connection.

```json
{
  "width": 1280, "height": 720, "fps": 30,
  "style": "editorial",
  "audio": {
    "location_highpass_hz": 85,
    "music_target_lufs": -23,
    "voice_carve_db": -3.0,
    "auto_duck": {"enabled": true, "depth_db": -8, "release_ms": 600},
    "master_lufs": -15,
    "master_limiter": true
  },
  "music": {"cues": [
    {"source": "music/piano.wav", "role": "music", "at": 0.6, "start": 4.0, "duration": 4.8,
     "target_lufs": -23, "fade_in": 0.6, "fade_out": 0.8, "fade_curve": "qsin"},
    {"source": "music/piano.wav", "role": "music", "at": 4.6, "start": 58.2, "duration": 1.7,
     "target_lufs": -23, "fade_in": 0.8, "fade_out": 0.4, "fade_curve": "qsin",
     "note": "Tail-splice the track's natural final chord onto the closing beat"},
    {"source": "source/scene.mov", "role": "dialogue", "at": 3.5, "start": 4.7, "duration": 0.7,
     "gain_db": 0, "note": "Carry original sound over the reaction still"}
  ]},
  "shots": [
    {"source": "source/scene.mov", "start": 1.2, "duration": 3.5, "audio": "keep",
     "caption": {"text": "Monument Valley", "subtext": "FRIDAY · DUSK", "role": "location", "at": 0.3, "duration": 2.4},
     "note": "Establish the speaker and the location verified in the original"},
    {"source": "source/reaction.jpg", "duration": 2.8, "audio": "mute",
     "note": "A companion turns in response at this moment"}
  ]
}
```

**Carry sound across a cut.** For clean J-cuts and L-cuts without hand-calculating timeline offsets, set `"audio_in": -0.6` (sound arrives `0.6s` early) or `"audio_out": 0.8` (sound carries `0.8s` over the next shot) directly on any audible shot; `render.py` synthesizes seam-matched dialogue extensions automatically (and preserves them in `--no-music` and FCPXML exports). For manual multi-track layering, `music.cues` mixes local audio sources across three buses via `"role"`: `"music"` (background score, ducked by speech), `"dialogue"` / `"narration"` (joins location sound and triggers ducking), and `"sfx"` (un-ducked sound effects). If `role` is omitted, video files default to `"dialogue"` and audio files default to `"music"`. Optional `"location_denoise": "light"` (or `"medium"`) in `audio` applies pure-FFmpeg `afftdn` noise reduction (override per shot with `"denoise": false`), and `"room_tone_tail": 0.8` fades trailing ambience gently into following silent stills or cards.

**Analyze and score a run of shots.** Before placing music, run `python3 scripts/analyze_music.py speech /path/to/trip/rough.cut.json` to balance shot-to-shot volume swings and `python3 scripts/analyze_music.py track music/song.mp3 --target-duration <seconds>` to inspect LUFS, BPM, downbeats, energy sections, mid-band vocal density, and natural endings. Prefer `"target_lufs"` (for example `-23` to `-18`) over blind `"gain_db"` guesses so differently mastered tracks sit consistently in the mix. Use `"fade_curve": "qsin"` (default) for smooth equal-power fades and crossfades, `"loop": true` (with optional `"loop_crossfade"`) when a short bed needs seamless looping, and a two-cue `tail_splice` so a longer song lands on its real ending rather than fading mid-bar. See [music direction, scoring, and mixing](music-and-sound.md).

**Duck music for dialogue and master cleanly.** When a `style` preset is active—or when top-level `"audio"` is set—`render.py` automatically filters low-end phone rumble (`location_highpass_hz`), carves a subtle vocal-presence pocket in music (`voice_carve_db`), runs vocal-band sidechain ducking (`auto_duck`) whenever speech/location audio is present, protects peaks with a true-peak lookahead limiter (`master_limiter`, `true_peak_db: -1.0`), and optionally trims final loudness (`master_lufs`). You can also layer manual `"levels"` dips on any cue (timed from that cue's start; or from timeline `0` with legacy `music.source`) for extra control around quiet whispers or deliberate pauses. Run `python3 scripts/analyze_music.py speech /path/to/trip/rough.mp4` to extract suggested `levels` windows automatically.

**Style, captions, and typography.** Set a top-level `"style"` (`"editorial"`, `"airy"`, `"film"`, or `"kinetic"`)—or customize `matte`, `grade`, `caption_style`, `audio_edge_fade`, and optional `"aesthetic"` notes directly (see [style presets and taste discovery](style-presets.md)). A shot's `caption` supports `text`, optional `subtext`, `role` (`location`, `dialogue`, `date`, `title`), `style` (`minimal`, `subtitle`, `pill`, `stamp`, `box`), `position`, `font_role` (`sans`, `serif`, `mono`), `color`, `accent`, `tracking`, `size`, `opacity`, and smooth `fade` seconds. Its `at` is relative to the shot, and its `duration` should give viewers time to read the full line. The renderer uses Pillow and installed fonts; set `font` at the top level or on a caption to override with a specific font file. Check the rendered glyphs and face placement. If the title is already in the source image, keep it legible there.

**Record music attribution in the cut plan for local delivery.** The local MP4 can end on the story, with the track details kept in the plan. Add a separate credit or put attribution on screen only if the user requests it or the applicable publication terms require it. Use the destination's description field or another permitted location when the license calls for attribution and allows that placement.

**Transitions, grading, and inputs.** Use a straight cut for ordinary changes. For an eased dissolve, put `"transition_in": {"type": "dissolve", "duration": 0.5}` on the incoming shot. See [polish tools](hyperframes.md) for `dip_black`, `dip_warm`, or short `flash` transitions. Transition overlaps shorten the edit; recompute later cue points from the actual overlaps. When a `style` is active (or `audio_edge_fade` is set), non-overlapping cut edges receive a subtle 10–15ms audio micro-fade to prevent room-tone clicks. Media fits proportionally within the configured `matte` by default; use `framing` to crop or push into footage, and `grade` (top-level or per shot) to unify color and exposure. Convert HEIC to SDR JPEG, and tone-map HDR video to an SDR copy. If the level jumps between recordings, use the shot's `gain_db`, listen, and leave headroom.

Run `python3 scripts/render.py /path/to/trip/cut.json /path/to/trip/preview.mp4`. The render and review scripts look for FFmpeg and FFprobe on PATH or in `~/.cache/personal-vlog/bin/`. You can also set `FFMPEG` and `FFPROBE`. Keep all selected footage, processed audio, and music used by the plan in the trip directory so it can render again.
