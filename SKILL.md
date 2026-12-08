---
name: personal-vlog
description: Turn phone videos, photos, and Live Photos into a polished vlog with a clear story, selectable visual styles (or custom taste discovery), zero-key music sourcing and pure-CPU vocal-aware mixing, documentary context inserts, and reproducible cut plans, covers, and FCPXML exports.
---

# Personal Vlog

Turn raw phone footage into a story-first, share-ready vlog backed by a reproducible `cut.json`. Resolve `scripts/` from the loaded skill folder, and keep media, review files, and exports inside the trip project folder. Carry accepted editing and taste preferences over when switching trips.

## Scope, length, and checkpoint rules

- **Scale runtime to the story (never cherry-pick a tiny stub):** Honor the user's requested duration, aspect ratio, trip, and required shots. When the user does **not** specify a length:
  - **Single outing or full-day event:** typically **~45–90 seconds** (roughly 10–20+ shots across multiple moments/beats).
  - **Multi-day trip (2+ days):** scale naturally with the days and chapters—commonly **1.5–4+ minutes** (or longer when the footage has rich chapters, conversations, and progression across days). Do not cram a multi-day journey into a rushed 60-second highlight reel unless asked for a short recap.
  - **Short micro-clip (< 35s, 4–6 shots):** only when the user explicitly asks for a short teaser/clip, or when the specified event genuinely contains only a handful of files (flag that coverage limit upfront). **Never slice one 4-clip walk out of a fuller day or pass over richer trips just to finish faster.**
- **Default workflow (Understand → Slice → Fan-out → Merge → Checkpoint → Polish):**
  1. Understand the whole trip/story first and slice it into ordered scenes/chapters.
  2. For multi-scene or multi-day trips, **fan out parallel scene workers** (one worker owns one complete scene from originals through shot selection), while optional context/music prep runs alongside.
  3. Merge verified scene plans into a cohesive `rough.cut.json`, render `rough.mp4`, and **pause once before polishing** with: (a) story chapters + runtime + media mix (video vs. stills, or 2–3 ranked candidates if no trip was specified), (b) a real-footage `lookbook.png` (`scripts/preview_styles.py`) with one style recommendation + alternatives + custom-taste option, and (c) proposed music direction & target platform (**always** deliver a scored `final.mp4` so pacing and mood can be watched; add `platform-master.mp4 --no-music` as a **second** file for Douyin/Xiaohongshu/Reels in-app music).
  4. Once confirmed, polish, review scene by scene, and deliver `final.mp4` + `cut.json` (plus `platform-master.mp4` when requested).
- **One-shot mode (only when explicitly requested):** If the user asks to finish end-to-end without pausing (or in an automated batch), still pick a full-sized story, run the full slice/fan-out/merge/polish/review pipeline, save `review/lookbook.png` for easy style switching, and report all editorial, style, and music choices in the delivery summary.
- **Local revisions:** For targeted changes ("hold the second shot longer", "try `film` style"), edit the existing `cut.json`, re-render, and recheck the affected cuts. When the user says an edit feels "incomplete" ("不够全"), restore missed **human moments, experiential peaks, and story turns**—do **not** pad the timeline into an exhaustive itinerary audit full of routine filler or unverified date-filler photos.

## 1. Understand the trip and slice into scenes

When finding a story in a library or taking on a trip, inspect the full picture before copying selects or writing a cut plan. Follow [story and shot selection](references/story-selection.md).

- **Compare candidates across the library:** Look at local capture dates, places, companions, and material richness across both multi-day trips and complete day outings. Before narrowing to one short stop or walk, check earlier and later timestamps from the **same day and trip**.
- **Map the full trip first:** Use a date-and-place project folder and reuse it for revisions. Review **every local date** of the trip, including the last day even if it holds only a few photos, plus footage before and after key events. Separate user recollections, verified footage evidence, and leads still to check.
- **Find the throughline and slice into scenes:** Identify **what the group starts doing, what changes along the way, and where it naturally ends** (departure, goodbye, completion, or reaction; if the end is only a sunset, check what happened right before it). Slice the trip into **ordered, self-contained scenes/chapters**—each defined by an event or place even if it spans files, cameras, or adjacent audio—recording each scene's date/place, source files, and narrative job.
- **For batches:** Compare scope and originals of prior cuts (including Live Photo companions), resolve filename collisions by capture date and content, apply reuse rules, and give each cut its own media list and directory.

## 2. Gather media and fan out per scene

Prepare working media once, then process scenes cleanly—in parallel for multi-scene or multi-day trips.

- **Normalize source media:** Export candidates from Photos or authorized `osxphotos` (or use the user's folder). Run `python3 scripts/prepare.py /path/to/raw --out /path/to/working` to convert HEIC to SDR JPEG, tone-map iPhone HDR/Dolby Vision clips to SDR MP4, and link already-SDR files into `working/` with a provenance `manifest.json`.
- **Index & metadata:** Run `python3 scripts/review.py /path/to/working --out /path/to/review` for adaptive contact sheets, orientation, `fps` (slow-mo candidates), capture time/GPS, and per-clip exposure stats in `index.json`. Use offline tools whenever the user requests local-only processing.
- **Multi-agent fan-out by scene:** On multi-scene or multi-day trips, assign **one worker ownership of each complete scene** from originals through shot selection (using separate working directories and explicit source lists). Independent tasks—such as context-insert lookup (`fetch_context.py`) or music search/analysis (`find_music.py`, `analyze_music.py`)—can run in parallel. Each scene worker returns:
  - Verified beginning, turn, and response/outcome from originals at `sample_seconds` (listening to location audio before setting in/out points).
  - Exact source paths, in/out points, complete spoken lines/jokes/laughs, and verified location label evidence (GPS/EXIF/venue name).
  - Best burst/Live Photo frames for portraits or closing stills (on macOS, run `swift scripts/review_faces.swift /path/to/review/faces first.jpg second.heic` for headroom-safe `suggestedFraming`, then inspect full frames for missed faces).
  - A scene-level shot list with per-shot `note` explaining why each clip stays and distinguishing evidence from inference.

## 3. Cut people, changes, and sound

Apply these craft rules inside each scene and when merging scenes together:

- **Open on something happening.** Start with a real action, exchange, or reaction so viewers quickly know who to follow. Put the date or location over ongoing action. An opening drawn from a later beat should return to chronology and resolve.
- **Put people and real exchanges ahead of empty scenery.** Show who initiates, who responds, and how the group carries on—with wide shots for place, closer shots for gestures/reactions, B-roll for what is discussed, and occasional verified [context inserts](references/context-inserts.md) for backstory the camera could not capture. Leave breathing room (light, wind, waves, quiet holds) to pace and connect scenes, **never to replace genuine human moments—do not trim off a real joke, laugh, or companion's reply just to linger on an empty path or scenery hold**.
- **Make it feel like a lived-in vlog, never a silent photo slideshow.** A vlog is first-person experience driven by people, energy, and emotional turns—not a mechanical slide deck.
  - **Fill the vertical frame & give stills life:** On 9:16 portrait delivery, default to full-bleed `framing` crops (keeping faces/subjects clear) or `matte: "blur"` / curated `paper` framing—**never leave most of a portrait vlog as small horizontal stills floating inside dark letterbox bars**. In photo-heavy sequences, create visual life through rhythmic duration contrast (punchy 0.8–1.8s runs against 2.5–3.5s hero holds), subtle `framing` push/pull (`zoom: [1.0, 1.05–1.08]` or gentle pan `to`), and restrained `dissolve`/`dip_black` chapter breaths rather than dozens of uniform 3-second frozen hard cuts. Keep **one picture on screen at a time** by default (at most 0–1 `collage` spread in an entire vlog, only when a direct side-by-side contrast truly earns it—never stack horizontal photos routinely).
  - **Restrain location tags; carry a human voice:** Reserve `location`/`date` captions for major chapter or place turns (roughly <= 1 per scene, never stamping 30+ museum-plaque labels across half the shots). When footage lacks live dialogue, carry first-person vlog voice with concise conversational `subtitles` or narration (`role: "narration"`) alongside beat-aware music.
- **Frame and style around what the shot communicates.** Choose canvas, visual direction, matte, grade, crops, and portrait/landscape transitions for the footage. Keep one picture on screen at a time (use diptych/triptych `collage` sparingly where contrast earns it). See [style presets and taste discovery](references/style-presets.md), [editing aesthetics](references/editing-aesthetics.md), and [visual editing](references/visual-editing.md).
- **Let people finish speaking as the picture moves on.** Keep complete lines that advance the scene; cut long aimless chatter. Use declarative `"audio_in": -0.6` (J-cut) or `"audio_out": 0.8` (L-cut) on shots—or `"role": "dialogue"` cues—plus optional `audio.location_denoise` and `audio.room_tone_tail`. Verify unclear names/negations against original audio; if still unclear, keep the full line and caption only what is confirmed.
- **Let music follow action, taste, and location sound.** Let real sound open the door, score in chapters with room to breathe, keep prominent singing off active dialogue, and land endings on a natural cadence or `tail_splice`. In batches, vary music choices across cuts. See [music direction, scoring, and mixing](references/music-and-sound.md) and [sound, captions, and rendering](references/sound-and-render.md).

## Rough-cut the full video

**Merge all scene plans into one timeline (`rough.cut.json`).** The lead editor verifies each scene worker's evidence, merges the scenes in story order, trims redundant transitions between scenes, and checks that the opening, chapter turns, responses, total runtime, and ending work as one film.

Render `python3 scripts/render.py /path/to/trip/rough.cut.json /path/to/trip/rough.mp4` and [review it by scene](#review-the-exported-mp4-scene-by-scene). Fix missing beats, weak bridges, or clipped lines before polishing.

**Pre-polish checkpoint (required in default interactive mode):** Pick a representative hero shot from the approved rough cut and run:
```bash
python3 scripts/preview_styles.py /path/to/hero_shot --title "Your Place" --subtext "DAY 1" --out /path/to/trip/review/lookbook.png
```
(Add `--custom custom_look.json` when proposing a newly researched taste.) Present the merged story chapters + runtime, `lookbook.png` with one recommended style + alternatives + custom-taste option, and the music/platform direction. Wait for the user's pick before polishing unless they explicitly requested one-shot delivery.

## Polish the cut

Apply the confirmed visual direction and sonic treatment cleanly—restraint beats over-editing. Point `vlog_hf` to the skill's `scripts/hyperframes_local.py` (`python3 "$vlog_hf" doctor`) when using animated titles.

1. **Apply style and unify exposure per lighting scene.** Set `style` (or custom `matte`, `grade`, `caption_style`, `audio_edge_fade`, and `aesthetic` notes) in `cut.json`. Run `python3 scripts/match_exposure.py cut.json`—using `--shots <range>` for separate lighting scenes (e.g. sunny beach vs. night interior) or gentler `--strength 0.35–0.45` so daylight and night shots are never flattened into one gray median—then `--write` accepted adjustments. Check adjacent shots for eye-line, scale, and mixed-aspect continuity. ([Style presets](references/style-presets.md) · [Editing aesthetics](references/editing-aesthetics.md))
2. **Apply visual craft selectively.** Use only what each moment earns: `framing` (`to`, `zoom`, `inset`), `stabilize: true` on shaky handheld clips, `speed` (slow-mo on 60fps / travel lapses), `card` chapter dividers, rare `collage` spreads, top-level `subtitles` (`.srt` or cue array for cross-cut dialogue), shot-level `caption` tags (`location`/`date`), HyperFrames `assets/motion-title/index.html` overlays, and `scripts/fetch_context.py` + `shot["insert"]` for honest documentary context cards. ([Visual editing](references/visual-editing.md) · [HyperFrames](references/hyperframes.md) · [Context inserts](references/context-inserts.md))
3. **Analyze, score, and mix audio (never deliver a 100%-silent sole final).** Run `python3 scripts/analyze_music.py speech rough.cut.json` first and balance shot `gain_db` if spread > 6 LU. Source music from the user's library or `scripts/find_music.py search --vibe <vibe>` (for photo/montage vlogs with little or no dialogue, use `--vibe roadtrip` or `--vocals` to pull real-band vocal songs instead of bland stock instrumentals) + `download ... --analyze --target-duration <sec>`. Run `python3 scripts/analyze_music.py track <file> --target-duration <sec> --hook-at <sec>` to map downbeats, energy chapters, vocal density, and `tail_splice` endings. Level cues with `target_lufs`, rely on multiband `auto_duck` + `voice_carve_db` + `master_limiter`, and record track/creator/source/license in `cut.json`. **Always render a scored `final.mp4`** (with music and/or live sound/narration) so the user can actually watch and judge the vlog's rhythm; for Douyin/Xiaohongshu/Reels in-app music, render `platform-master.mp4 --no-music` as an **additional** companion file—never ship a completely silent MP4 as the only deliverable, especially on stills-only trips. ([Music & sound](references/music-and-sound.md) · [Sound & render](references/sound-and-render.md))
4. **Review the polished cut in sequence.** Watch adjacent shots with sound and captions at target playback size; fix framing, timing, or audio issues in `cut.json` before final export.

## Review the exported MP4 scene by scene

Render final output: `python3 scripts/render.py /path/to/trip/cut.json /path/to/trip/final.mp4`. Keep `cut.json` and all referenced media/music in the trip directory.

- **Run automated cut & audio QA:**
  ```bash
  python3 scripts/check_cut.py /path/to/trip/cut.json /path/to/trip/final.mp4 --out /path/to/trip/review/cuts-v1 --safe-zone <douyin|xiaohongshu|reels>
  ```
  (Omit `--safe-zone` on landscape edits; add `--dialogue-ref /path/to/dialogue.wav` when available; use a fresh output directory per pass.) Inspect PTS-sampled cut frames (before/after cuts and dissolve midpoints), the `audio` report (`loudness`, `clipping_risk`, `warnings`, `near_silence`, true peak `<= -1.0 dBTP`), and the `vlog_checks` diagnostics (`warnings` for silent exports, frozen-still slideshows, portrait dark letterboxing, and location-caption spam)—resolve any slideshow warnings before delivering.
- **Verify story, sound, and faces by scene:** On long multi-day edits, scene QA can also fan out per chapter before the lead editor integrates final fixes. Confirm each scene delivers its response or outcome, sentences and laughs finish cleanly without doubled syllables or sudden room-tone dropouts, location labels stay readable and clear of platform UI, dissolves do not confuse space, and faces/closing stills look sharp at playback size. For offline text-based review, pair extracted frames/OCR with timestamped transcripts. Recheck after every fix.
- **Optional share & NLE artifacts:** Generate a styled cover via `python3 scripts/make_cover.py` and/or an NLE timeline via `python3 scripts/export_fcpxml.py` when helpful. Keep routine music attribution in `cut.json` (add on-screen/description credit only when requested or required by license).
- **Required delivery summary:** Deliver `final.mp4` and `cut.json` (plus cover/FCPXML/platform master/`lookbook.png` if generated) and clearly state:
  1. **Story & scope:** what trip/event and chapters were cut, runtime, shot count, and why boundaries were set there.
  2. **Visual treatment:** chosen `style` (or custom aesthetic), whether `match_exposure.py` / titles / context inserts were used, and the `lookbook.png` path for switching styles.
  3. **Music & audio:** track name, source, license, mixing approach (or why location-sound-only), and QA loudness summary.
  4. **Editorial review hook:** 1–2 concrete editorial choices with export timecodes that the user can judge or tweak.

See [travel vlog comparison](references/travel-editing-review.md) for benchmarking against Douyin travel references.
