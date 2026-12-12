# Music Direction, Scoring, and Mixing

Follow [the available audio review route](audio-review.md) throughout. Match the music to the scene, then verify the effect in the export.

## Plan the score from the rough cut

Listen once across scene boundaries with location sound alone. In the existing edit notes mark the time and action where the mood changes, what the viewer should hear first there, and where the next cue can enter. Use those marks when proposing music. Carry the decisions into cue timings, levels and `note` in `cut.json`.

For example, let a departure gather momentum, bring the music out before a companion starts a joke, hold through the answer and the laugh, then let the next movement invite it back. Keep a continuous cue across a change of city if the feeling continues. A single quiet scene can be the emotional high point. Fit the arc to the material.

Review the exported joins at normal speed. Check the line before the music drops and the response before it returns. Listen for rhythmic clicks, repeated voices or conspicuous loops under held photos. Use a clean stretch of room tone from the scene or a shorter tail. Locate a loudness warning on the timeline before changing the mix. Preserve a deliberate decay when the preceding words remain clear.

## Audition music against picture

**Read the scene before the catalog.** Play the unscored rough cut. Mark a few precise times where the picture changes meaning, including movement within shots. Name the sound that would help, such as a hesitant pickup before a leap, a bass entrance when the horizon opens or a phrase ending before a reply. Note which words, laughs and pauses must remain clear. Listen separately for crowd noise or wind triggering the music ducking. Lower only distracting stretches with the relevant shot or SFX `gain_db` or `levels` and check the unscored render again.

**Give the scene a real choice.** Honor a specified song or reference first. Otherwise shortlist genuinely different performances, usually two or three when available. Search by the desired instrument, pulse or arrangement. For example, try a plucked melody with light percussion, a syncopated guitar or a sustained line. Draw from usable local tracks or licensed catalogs. When using the finder, `python3 scripts/find_music.py search --vibe editorial --query "plucked strings" --diverse-artists` surfaces different artists first. Check rights before use. A preset, title, BPM or search score only narrows the search. Listen for a distinctive phrase, how the sound develops and whether its character belongs with these people.

**Put each excerpt on the same scene.** Use a clean unscored export with the actual location mix. Include the lead-in, payoff and exit. Use the same approximate music loudness across candidates. Keep the performance and the picture fixed while choosing. For a requested track, audition different passages if needed. Compare the emotional effect, whether a specific musical event supports an action and what words or sounds disappear. Reject a catchy passage if the scene feels like an unrelated advertisement, or if the melody steals a reply. Leave a passage unscored when the original sound carries it better. Keep candidate files in the work area and present the strongest fit.

```bash
python3 scripts/audition_music.py rough.mp4 music/song.mp3 --plan rough.cut.json \
  --window 40 60 --cue 43 58 --sync 46 12 --sync 52 18.12 \
  --target-lufs -21 --out review/phrase.mp4 > review/phrase.json
```

All times are seconds. Window and cue bounds use the full rough timeline. Each `--sync` pairs a picture time with a heard accent's time in the music file. The first pair determines the source in-point. Additional pairs report predicted `offset_ms` (positive means late). Here the phrase starts at source 9 s, and its second accent arrives 120 ms late. `--plan` supplies the style and mixing settings. The preview uses the sound already in the rough cut and does not redo final mastering.

**Check the whole musical phrase.** A spot check can test a hit. For energy and momentum, review through the buildup, groove, a real lift and the next handoff to location sound. If the cue disappears just as it opens up, start earlier, carry the pulse across cuts and ease it under the exchange. Use a stronger performance or later section with bass, rhythm and melodic movement when the cue stays flat. Leave a foreground passage where the music can lead. Keep a natural ending rather than repeating a short loop. A longer preview or higher master gain alone will not fix an underdeveloped cue.

**Inspect the delivered balance.** Export an aligned WAV with `--music-stem` and [inspect the music and mix together](audio-review.md#produce-portable-local-evidence). Compare planned cue length to the audible section after fades and ducking. Check if crowd or wind keeps suppressing the groove. Respect intentional silences and dialogue. Keep fixed durations and loudness thresholds out of creative decisions.

**Correct the right thing.** If all accents lead or lag together, move the music in-point. If the gap grows, try a better-spaced phrase. For steady music, when the source allows edits, a small pitch-preserving tempo adjustment can help. Divide the interval between source accents by the interval between picture events. In the example, try `--speed 1.02` (6.12 / 6) with a fresh output. Listen for artifacts. Leave speech and human reactions at natural speed. For loose or rubato playing, follow audible swells, breaths and cadences. Automatic beats assume a regular pulse and estimated bar positions.

**Confirm in the actual export.** Copy the chosen JSON `cue` into `music.cues`, resolve its source relative to the cut plan, add credits and use `note` to record the supported action and intended timing. Recheck after picture edits. Play through the first accent, a later movement and the return to live sound. Verify what actually lands against the exported frames, using the decoded audio waveform for tight hits. The timing report describes planned placement. Deliberate anticipation or a held reaction can work better than a simultaneous cut.

## 1. Align on music direction before picking a track

Before downloading or placing music, clarify three things (or recommend a clear option based on the footage):

1. **Where will the vlog live?**
   - **Local share / WeChat / YouTube / personal archive:** Source a licensed or openly licensed local audio file (via `scripts/find_music.py` or the user's own music) and mix it directly into the MP4.
   - **Douyin / Xiaohongshu / Instagram Reels (dual-master workflow):** **Always render and deliver a scored `final.mp4`** (with real music + live sound/narration) so the user can actually watch and judge the vlog's rhythm and emotion; then **additionally** export `platform-master.mp4 --no-music` (strips only `role: "music"` cues while preserving L/J-cut dialogue, narration, SFX, rumble filtering, and `-15 LUFS` mastering) alongside the exact song title, artist/version, and in-point so the user adds the official trending song in-app where available for their account. **Never ship a 100%-silent `--no-music` file as the sole `final.mp4`**, especially on stills-only or silent footage.
2. **Which direction fits the user?** Check the current brief and [confirmed preferences](style-presets.md#reuse-confirmed-preferences) for a track, mood or reference. Propose any open choice at the existing style checkpoint.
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
3. **Follow the changes you heard in the rough cut.** Match the track's phrases to the action. Let music recede completely when a voice, a pause or the sound of the place carries the moment. A new chapter can begin under the same cue.
4. **Sync selectively.** Check `is_downbeat` against the track by ear. Let some shots cross a bar line and use a musical change to support a meaningful action. Keep whole sentences and laughs. Use `auto_duck` and `voice_carve_db` to give them space.
5. **Score the [chosen ending](story-selection.md#choose-the-ending).** Find the moment the action or exchange resolves in the rough cut, then fit the last musical phrase around it. Leave space for the final reply or natural sound.
   - **Tail-splice ending:** Splice the track's genuine `outro` onto the final downbeat using two overlapping `qsin` cues (`target_plan.tail_splice`) so the last chord resolves with the final image.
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
- **Short tracks:** Choose a repeatable musical passage without distinctive speech or foreground sounds. Set `"loop": true` (and optional `"loop_crossfade": 1.0`) when a short bed needs seamless equal-power looping.
- **Live musical footage:** Set `"highpass_hz": 0` on an individual shot if a live performance needs untouched sub-bass.

After rendering, always inspect `audio.loudness`, `audio.clipping_risk`, and `audio.warnings` in `check_cut.py`'s `index.json`—and listen to the opening entry, the loudest dialogue transition, the music recovery after speech, and the final 5 seconds.
