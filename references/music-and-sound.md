# Music Direction, Scoring, and Mixing

Music is half of a vlog's emotional weight—and the fastest way to make a good cut feel generic if chosen or mixed carelessly. Treat music with the same craft as picture: align on taste and destination first, inspect the track's real structure before placing it, shape entries and endings around the story, and verify loudness and dialogue clarity in the export.

## 1. Align on music direction before picking a track

Before downloading or placing music, clarify three things (or recommend a clear option based on the footage):

1. **Where will the vlog live?**
   - **Local share / WeChat / YouTube / personal archive:** Source a licensed or openly licensed local audio file (via `scripts/find_music.py` or the user's own music) and mix it directly into the MP4.
   - **Douyin / Xiaohongshu / Instagram Reels (dual-master workflow):** **Always render and deliver a scored `final.mp4`** (with real music + live sound/narration) so the user can actually watch and judge the vlog's rhythm and emotion; then **additionally** export `platform-master.mp4 --no-music` (strips only `role: "music"` cues while preserving L/J-cut dialogue, narration, SFX, rumble filtering, and `-15 LUFS` mastering) alongside the exact song title, artist/version, and in-point so the user adds the official trending song in-app with zero copyright mute. **Never ship a 100%-silent `--no-music` file as the sole `final.mp4`**, especially on stills-only or silent footage.
2. **Does the user already have a track, playlist, or mood in mind?** Ask if they have a local song, artist reference, or vibe they love before searching stock catalogs.
3. **How much real speech and live sound does the cut have?** Dialogue-heavy friend trips need sparse instrumental textures that step aside; scenic photo stories or travel montages can carry richer arrangements or melodic hooks.

## 2. Match music taste to visual style

Each built-in visual style in [style presets](style-presets.md) ships with matched `audio` mixing defaults (`location_highpass_hz`, `music_target_lufs`, `voice_carve_db`, `auto_duck`, `master_lufs`, `master_limiter`). Choose instrumentation that belongs to the same world—or design a custom sonic palette alongside a custom visual aesthetic:

| Style | Sonic texture & instrumentation | Typical BPM | Vocal policy | Entry & exit feel | Default bed / master |
| --- | --- | --- | --- | --- | --- |
| `editorial` | Warm indie acoustic guitar, understated piano, muted cello, light brushed percussion | 75–108 | Instrumental or wordless hums during dialogue | Let 1.5–3s of location sound open; ease in on the first turn; resolve cleanly or fade under closing ambience | `-23 LUFS` bed, `-8 dB` gentle duck, `-15 LUFS` master |
| `airy` | Felt piano, fingerpicked acoustic, sunlit Rhodes, soft ambient pads, light coastal breeze | 68–98 | Instrumental; sparse vocal textures only in silent scenic holds | Slow `1.2–2.0s` `qsin` fade-in; generous silence pockets for wind, water, footsteps | `-22 LUFS` bed, `-7 dB` soft duck, `-16 LUFS` master |
| `film` | Warm lo-fi tape keys, mellow jazz guitar, nostalgic folk, upright bass, soft vinyl warmth | 72–105 | Instrumental under speech; short nostalgic vocal line only in silent montage | Enter after a candid laugh or ambient breath; favor natural chord tail-splice endings | `-22 LUFS` bed, `-8 dB` natural duck, `-15 LUFS` master |
| `kinetic` | Crisp indie-electronic, clean funk/groove drums, tight synth bass, snappy rhythmic percussion | 105–132 | Chopped hooks or upbeat vocals strictly between speech bursts | Enter sharply on a motion cut or riser/hit; align montage cuts to downbeats; land ending on a beat button | `-18.5 LUFS` bed, `-9.5 dB` fast duck, `-14 LUFS` master |

## 3. Music sourcing hierarchy and taste guardrails

Choose sources in order of musical quality and clear rights:

1. **User's local library or licensed catalog:** Local audio files provided by the user, or licensed tools like [Epidemic Sound MCP](https://developers.epidemicsound.com/docs/mcp/), Artlist, or Musicbed.
2. **Built-in zero-key openly licensed finder (`scripts/find_music.py`):** Works out of the box on any machine with no API key required via Openverse (Jamendo music + Freesound ambient beds), using Douyin/Xiaohongshu-style vibe presets (`airy`, `editorial`, `film`, `kinetic`, `roadtrip`, `ambience`, or Chinese moods like `治愈`/`旅行`/`胶片`/`卡点`/`热歌`/`环境音`), filtering out holiday/stock-ad clichés, and saving a `.license.json` attribution sidecar automatically. **For photo vlogs or low-dialogue travel montages**, prefer `--vibe roadtrip` (or `--vocals`) so real-band vocal indie-pop/folk-rock songs with memorable hooks outrank bland stock instrumentals; keep instrumental mode for dialogue-heavy vlogs:
   ```bash
   python3 scripts/find_music.py search --vibe roadtrip --limit 6       # real-band vocal indie/folk-rock hooks (low-dialogue/photo vlogs)
   python3 scripts/find_music.py search --vibe editorial --vocals --limit 6
   python3 scripts/find_music.py search --vibe airy --limit 6
   python3 scripts/find_music.py search --vibe film --commercial --limit 6
   python3 scripts/find_music.py search --vibe ambience --query "ocean waves" --limit 5
   python3 scripts/find_music.py download <openverse_id> --out /path/to/trip/music --analyze --target-duration 42.5
   ```
3. **Platform-native trending tracks (Douyin / Xiaohongshu / Reels):** Audition via [Qishui travel playlist](https://m.douyin.com/qishui/playlist/7484819658869295145), [Douyin music charts](https://music.douyin.com/qishui/share/playlist?playlist_id=7458480994644787235), or `douyin.trends.list` (`board=music`) via [DataXAPI MCP](https://dataxapi.com/zh/docs/mcp/) when available, and export a clean platform master with `render.py cut.json platform-master.mp4 --no-music` plus cue notes.

**Avoid these instant taste killers:**
- **No dated "corporate ukulele + handclap" or cheesy 2014 tutorial synth tracks** (including generic default royalty-free loops chosen only by filename).
- **No synthesized Python/MIDI beeps** for real vlogs.
- **No prominent singing over active dialogue.** Lyrics competing with human voices immediately ruin clarity and feel amateur. Use instrumentals, instrumental intros/bridges/outros, or mute/fade vocals while people speak.
- **Never judge a track by title alone.** Always run `analyze_music.py track` to check its real energy arc, mid-band density, BPM, and ending.

## 4. Analyze before placing (never score blind)

Always inspect both the rough cut's location sound and the candidate music track with `scripts/analyze_music.py` before writing `music.cues`:

```bash
# 1. Check per-shot location audio loudness swings in the rough cut
python3 scripts/analyze_music.py speech /path/to/trip/rough.cut.json

# 2. Detect foreground speech windows and quiet breathing gaps in the rough MP4
python3 scripts/analyze_music.py speech /path/to/trip/rough.mp4

# 3. Inspect candidate track structure, LUFS, BPM, downbeats, highlight hook, vocal density, and ending plan
python3 scripts/analyze_music.py track /path/to/trip/music/song.mp3 --target-duration 42.5 --hook-at 14.0 --target-lufs -22
```

Use what the analysis tells you:
- **Balance phone clips first:** If `loudness_spread_lu > 6`, apply the reported `suggested_gain_db` to individual shots in `cut.json` before adding music so quiet speech isn't buried and loud laughs don't clip.
- **Pick the right section of the song:** Read `sections` (`intro`, `groove`, `chorus_or_drive`, `peak`, `valley`, `outro`), `highlight` (Jianying/Douyin-style chorus hook), and `vocal_or_lead_density`. Use `target_plan.hook_opening` for an instant 3-second social hook, or pass `--hook-at <reveal_seconds>` (`target_plan.hook_aligned`) to back-time the song so the chorus lands right on your hero reveal shot. Prefer `"low"` or `"medium"` mid-band density under dialogue.
- **Use `target_plan.tail_splice` for natural endings:** When the track is longer than the vlog and has a real outro (`ending.has_natural_decay`), `analyze_music.py` generates a two-cue `tail_splice` that crossfades the main body into the track's actual final phrase on a downbeat so the song resolves on the closing frame instead of fading out mid-bar.

## 5. Five craft rules for musical vlog editing

1. **Let real sound open the door.** Avoid starting wall-to-wall music at `0.0s` by default. Give the first 1–3 seconds to a real ambient hook—waves, rain, train doors, coffee pouring, a friend's opening line—then bring the music in cleanly on the first cut or emotional turn (or let a sparse solo intro enter softly underneath).
2. **Score in chapters and let the timeline breathe.** One flat track at constant volume feels like wallpaper. Drop the music out completely for an intimate exchange, a funny punchline, or vivid live sound (street music, sizzling food, group singing), then bring it back—or enter a second cue—when the next chapter opens. Silence makes the music's return feel earned.
3. **Align musical energy with the story arc.** Map the track's `intro` to establishing shots, `groove` to travel/everyday movement, `peak` to the visual or emotional highlight, and `valley`/`outro` to the quiet wind-down.
4. **Cut with the beat in montages, cut with emotion in dialogue.** In scenic or photo-story runs, align major cuts to `is_downbeat: true` timestamps from `analyze_music.py`. In dialogue scenes, never chop a sentence or laugh just to hit a drumbeat—let the human exchange lead and let `auto_duck` + `voice_carve_db` keep the music supportive.
5. **Earn the ending—never chop off mid-phrase with a lazy 0.5s fade.** Choose one of three real endings:
   - **Tail-splice ending (best default):** Splice the track's genuine `outro` onto the final downbeat using two overlapping `qsin` cues (`target_plan.tail_splice`) so the last chord resolves with the final image.
   - **Button ending:** Land the closing still or cut to black right on a clean downbeat or resonant final note.
   - **Early fade under ambience:** Fade the music out gently (`fade_out: 2.0–3.5`, `fade_curve: "qsin"`) 2–4 seconds *before* the end so the vlog closes on real laughter, footsteps, or wind.

## 6. Mixing targets and `cut.json` audio controls

When a `style` preset is set, `render.py` automatically runs pure-CPU bus-separated mixing, gentle phone-rumble high-pass filtering, **Linkwitz-Riley 4th-order multiband vocal-pocket ducking** (keeps music 100% full-spectrum in quiet gaps, and during speech ducks the `300–3400 Hz` vocal clash zone deeper while keeping bass warmth and high air alive), equal-power `qsin` fades, and true-peak limiting. You can also configure `"audio"` directly at the top level of `cut.json`:

- **Speech / dialogue target:** `-18` to `-16 LUFS` (balance wild per-shot phone recordings with per-shot `gain_db`).
- **Music bed (full / montage):** `-22` to `-18 LUFS` via `"target_lufs"` on the cue (never guess `-16 dB` blindly across tracks mastered at different volumes).
- **Music under speech:** `-28` to `-32 LUFS` effective (achieved naturally via `auto_duck` `-7` to `-10 dB` + `voice_carve_db: -2.5` to `-3.5`, optionally supplemented with manual `levels` dips for specific quiet whispers).
- **Final master:** `-16` to `-14 LUFS`, True Peak `<= -1.0 dBTP` (`master_lufs` + `master_limiter: true`).
- **Cue roles:** Mark each entry in `music.cues` with `"role": "music" | "dialogue" | "narration" | "sfx"` so carried L/J-cut dialogue and voiceover join the speech bus and trigger ducking, while SFX stay crisp and un-ducked.
- **Declarative J-cut & L-cut:** Put `"audio_in": -0.6` (sound enters `0.6s` early) or `"audio_out": 0.8` (sound carries `0.8s` past the picture cut) directly on any audible shot—`render.py` automatically crossfades the seam, routes the extension through the speech bus so music ducks around it, and preserves it in `--no-music` and FCPXML exports.
- **Light phone denoise & anti-silence room-tone:** Set `"location_denoise": "light"` (or `"medium"`, overridable per shot with `"denoise": false` for rain/ocean waves) in `audio` for pure-FFmpeg `afftdn` cleanup, and `"room_tone_tail": 0.8` to fade real trailing ambience gently into following silent stills or chapter cards.
- **Short tracks:** Set `"loop": true` (and optional `"loop_crossfade": 1.0`) when a short bed needs seamless equal-power looping.
- **Live musical footage:** Set `"highpass_hz": 0` on an individual shot if a live performance needs untouched sub-bass.

After rendering, always inspect `audio.loudness`, `audio.clipping_risk`, and `audio.warnings` in `check_cut.py`'s `index.json`—and listen to the opening entry, the loudest dialogue transition, the music recovery after speech, and the final 5 seconds.
