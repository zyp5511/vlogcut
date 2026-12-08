# Polish a Vlog with Local Tools

Use HyperFrames for editable motion, animated captions, and music analysis. Use FFmpeg to join shots, reframe, composite, and mix audio. Start from the verified story and cut plan. Try the treatment on the current opening or cut where the viewer most needs to see or hear the difference, then review it in context before using it elsewhere in the edit. [HyperFrames source and license](https://github.com/heygen-com/hyperframes) · [CLI documentation](https://hyperframes.heygen.com/packages/cli)

## Local commands

Run the loaded skill's `scripts/hyperframes_local.py`. Use `doctor` to check an existing installation. On a new machine, install Node.js 22.19 or newer, pnpm, Chrome, FFmpeg, and FFprobe, then install the tested HyperFrames version under `~/.cache/personal-vlog`. Set `vlog_skill` to the actual installed folder.

```bash
vlog_skill="/path/to/personal-vlog"
vlog_hf_dir="$HOME/.cache/personal-vlog/hyperframes"
mkdir -p "$vlog_hf_dir"
pnpm --dir "$vlog_hf_dir" add --ignore-scripts --save-exact hyperframes@0.10.15
python3 "$vlog_skill/scripts/hyperframes_local.py" doctor
```

The wrapper renders and analyzes audio locally, with telemetry and update checks disabled. Use local fonts, scripts, images, and videos in the HTML project. Review frames and listen to private media locally. To use the [official public components](https://hyperframes.heygen.com/packages/cli#catalog), find a component with `presets --tag transition`, then use `add-preset cut-the-curve motion/section` to fetch it. Point the command at a self-contained motion project with an `index.html` and put the output on the timeline. These commands access the public catalog for templates.

## Animated titles, transitions, and framing

Copy `assets/motion-title/index.html` from the skill to a motion project in the trip directory. It is a responsive transparent title lasting 2.8 seconds (default `1080 × 1920`, scaling proportionally via `vmin` for landscape canvases too). It accepts `headline`, `place`, `theme` (`editorial`, `airy`, `film`, or `kinetic`), `placement` (`upper`, `center`, or `lower`), `align` (`left`, `center`, or `right`), `accent`, and `ink`. Set the text, theme, and place for the scene. For another canvas, change `data-width` and `data-height` on the root. If you change the length, set `data-duration` so the exit animation moves with it. For a newly discovered custom aesthetic, freely edit the local HTML, CSS, font stack, and motion curves—or author a bespoke HyperFrames title project inspired by the reference.

```bash
mkdir -p motion/title
cp "$vlog_skill/assets/motion-title/index.html" motion/title/index.html
python3 "$vlog_skill/scripts/hyperframes_local.py" lint motion/title
python3 "$vlog_skill/scripts/hyperframes_local.py" render motion/title motion/title.mov --fps 30
```

Use `--variables-file motion/title.json` for values such as `{"headline":"At the overlook","place":"Friday evening","theme":"editorial","placement":"lower"}`. Use `--start` and `--end` to preview an excerpt. For a longer sequence involving footage and complex transitions, build it locally in HyperFrames and export an SDR MP4. Reference that output as a regular shot, and preserve the underlying sources and timecodes in the cut plan. Export transparent animation as MOV at the delivery canvas and frame rate.

Add the transparent MOV to the top-level `overlays` array in `cut.json`. Time it from the final timeline. It can run across cuts and keeps the underlying audio.

```json
{
  "overlays": [
    {"source": "motion/title.mov", "at": 1.2, "start": 0, "duration": 2.8}
  ]
}
```

`at` is the timeline in-point, `start` is the source in-point, and `duration` defaults to the rest of the overlay. Later overlays composite over earlier ones. Preview captions and titles over the real shot to check room for faces, hands, and platform UI. For an eased flash, dip to black, or warm archival dip, set `"transition_in":{"type":"flash","duration":0.167}`, `"transition_in":{"type":"dip_black","duration":0.3}`, or `"transition_in":{"type":"dip_warm","duration":0.35}` on the incoming shot. These transitions overlap for at least three frames, ease smoothly through the midpoint, and crossfade location audio over the overlap. Align highlights, cuts, and effects using the actual export timecodes.

To fill the canvas, set `"framing":{"x":0.65,"y":0.5,"zoom":[1,1.08]}` on a shot. `x` and `y` are fractions between 0 and 1 across the available crop margin, from left to right and top to bottom. They are fixed across the shot. `zoom` gives the opening and closing scale, with a static crop when omitted. Add `"inset":true` to keep a gallery `paper`/`charcoal` frame around a cropped or zooming shot. Omit `framing` to fit the full picture inside the active `matte` (`black`, `blur`, `paper`, `charcoal`, or custom object). Recheck framing at the start, middle, and end of the actual shot. [Style presets and taste discovery](style-presets.md) · [Photos, video, and mixed orientations](visual-editing.md)

## Place sound on the action

Choose music that fits the scene and the intended use, then use its beats where a cut needs to meet an action. The command below maps source beat times to the timeline. In the example, eight seconds starting at track time 12 enter at edit time 4, and `cut_seconds` can be compared directly with the cut plan. If beat detection returns an empty list, listen for a phrase, an action in the location sound, or a pause.

```bash
python3 "$vlog_skill/scripts/hyperframes_local.py" beats music/track.wav --start 12 --at 4 --duration 8
python3 "$vlog_skill/scripts/hyperframes_local.py" sounds whoosh-short
python3 "$vlog_skill/scripts/hyperframes_local.py" audio music/whoosh-short.mp3
```

`sounds` lists the bundled sound effects and their local paths. Copy an applicable sound into the trip working media, record its license, and use it as a regular `music.cues` entry. `audio` reports peaks, transients, and loudness. For a short hit, align the peak with the action. For a swell, find the fastest onset. Leave room for dialogue and consider footsteps, doors, or laughter from the scene as meaningful transitions. The bundled effects are subject to the [Pixabay Content License](https://pixabay.com/service/license-summary/).

Export with `render.py` and use `check_cut.py` to sample both sides and the middle of the transition. Watch the sequence with sound, and check dialogue and music cue points at both ends of the effect. Let the last event or musical phrase come to its natural end.
