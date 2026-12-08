# Editing Aesthetics

Good vlog editing feels intentional and lived-in, never assembled by a template. Start from the footage's actual light, rhythm, and human presence, choose or discover a coherent visual direction with the user ([style presets and taste discovery](style-presets.md)), and enforce clear visual restraint across the timeline.

## Taste guardrails and anti-patterns

Avoid the shortcuts that immediately make an automated edit look cheap or generic:

- **No heavy black caption boxes.** Default to boxless `minimal` typography with soft shadow, refined `subtitle` alignment for dialogue, `stamp` for dates, or a translucent `pill` when footage is visually busy. Keep text under ~12% of the frame height and leave generous margins clear of faces, hands, and platform UI.
- **Do not label every shot.** Introduce a place or time once when orientation genuinely changes, then let the images speak. Give location labels, dates, and dialogue distinct sizes and placements so they never compete.
- **Never leave random black pillarboxes jumping between full-bleed shots.** Pick one deliberate framing strategy for the sequence—full-bleed `framing`, a unified `paper`/`charcoal` gallery matte, or a dimmed `blur` backdrop—so aspect-ratio changes feel designed rather than accidental.
- **Earn every transition.** Straight hard cuts should carry 85–95% of a vlog. Reserve `dissolve`, `dip_black`, or `dip_warm` for true chapter or mood shifts, and avoid `flash` unless a high-energy `kinetic` cut genuinely peaks on motion and beat.
- **Avoid metronomic pacing (and sluggish monotony).** Cutting every clip to the same 2.0-second duration feels robotic, and dragging a handful of shots to 6 seconds each feels inert. Contrast tighter action beats with intentional 3.5–5s holds on light, reactions, food, water, or silence.
- **Leave room for atmosphere—without cutting out human warmth.** Sensory shots (sunlight on a table, footsteps, waves, a shared quiet glance) give a vlog emotional weight between active beats, **but atmosphere never outranks real human presence**. Never trim off a genuine joke, laugh, banter, or companion's reply just to linger on an empty path or scenery hold.
- **Unify exposure and color across phone clips—without flattening day into night.** Phone footage swings wildly in white balance and contrast between cameras and hours. Use a light global `grade` plus subtle per-shot `grade` adjustments (`brightness`, `warmth`, `contrast`) so adjacent shots belong to the same film. When running `scripts/match_exposure.py` on a multi-scene vlog that mixes bright daylight and dim interiors/night, match each lighting scene separately (`--shots <range>`) or use a gentle `--strength 0.35–0.45` so bright scenes stay luminous and night scenes keep their mood.
- **Protect real sound and score with musicality.** Generic stock music blasting over muted or muddy phone footage strips a vlog of life. Keep authentic room tone, wind, laughter, and clinking glasses; clean low-end rumble (`location_highpass_hz`), smooth cut edges (`audio_edge_fade`), level music by LUFS rather than blind `gain_db`, use vocal-band ducking + EQ carving, and end on a real musical cadence or tail-splice rather than chopping mid-bar. [Music direction, scoring, and mixing](music-and-sound.md)
- **Never turn a vlog into a silent photo slideshow.** A sequence of frozen horizontal photos inside black 9:16 letterbox bars, stamped with dozens of tiny corner location labels and zero audio, reads like a museum slide deck rather than a vlog. On portrait canvases, fill the frame (`framing` crop) or use `matte: "blur"` / intentional `paper` framing; give still runs life through varied rhythmic durations, subtle push/pull motion (`zoom`/`to`), one full picture on screen at a time (keep `collage` to 0–1 genuine contrast beat max), restrained location tags (major chapter turns only), first-person story lines or narration when live speech is absent, and real scored audio.
- **Never splice external images in as fake personal B-roll.** When adding maps, historical archives, or cultural references to explain backstory, frame them transparently as floating editorial inserts (`shot["insert"]`) over live sound so viewers feel curated documentary depth rather than stock-photo filler ([context inserts](context-inserts.md)).

## Make choices across adjacent shots

Once the rough cut works, look for reactions that are hard to read, jarring visual jumps where portrait/landscape or stills and motion meet, brightness swings, or captions competing with faces. Pick the run of adjacent shots where the problem matters most and set a visible goal. Record that goal in the shot's `note` and review before, across, and after the cut at playback size.

- When an exchange continues offscreen, check the originals for a genuine visible response. Hold a two-shot when the relationship matters, or show the listener while location audio carries across.
- If a border, bright highlight, background, or caption pulls the eye before the subject does, adjust scale, crop, matte, grade, or text placement across the neighboring shots.
- Keep existing framing whenever it already communicates the moment cleanly—restraint beats over-editing.

## Attention, continuity, and contrast

Play the sequence and notice what catches your eye first: face, gesture, light, negative space, or text. Similarity in scale, light, and color makes shots feel continuous; deliberate contrast marks a real turn in space, energy, or emotion. Establish visual hierarchy among titles, location tags, and dialogue subtitles through size, weight, letter-spacing, and placement—never let metadata shout louder than the picture. [Pixar in a Box on visual language](https://www.khanacademy.org/humanities/hass-storytelling/storytelling-pixar-in-a-box/storytelling-pixar-in-a-box/ah-piab-visual-language/v/visual-language) · [Bruce Block's The Visual Story](https://www.oreilly.com/library/view/the-visual-story/9781317745693/xhtml/Ch02.xhtml) · [Ellen Lupton's Thinking with Type](https://www.chroniclebooks.com/products/thinking-with-type-1)

## Emotion and the cut point

Watch and listen on both sides of a cut. When a line lands or an action finishes, ask what the viewer is still feeling—a reply, an expression, a laugh settling, or a breath of stillness. Hold the shot while information or feeling is still unfolding; cut as soon as the viewer has absorbed the beat and is ready to move on. Prioritize emotion and story before rhythm and eye-trace. [Walter Murch's In the Blink of an Eye](https://www.provideocoalition.com/aotc-murch-books/) · [Every Frame a Painting on cutting](https://www.youtube.com/watch?v=3Q3eITC01Fg)

## Learn from references and invent new looks

Treat references as visual laboratories, not rigid templates. Study how a reference directs the eye, paces holds, balances ambient sound against music, sets type in negative space, and colors shadows—then translate only what serves the user's real footage. When exploring a new taste beyond the built-in styles, follow [Discover and synthesize a new taste](style-presets.md#discover-and-synthesize-a-new-taste), prototype on one hero sequence, and record the reference, parameters, and export timecodes in `cut.json`. [Kogonada's comparison at the BFI](https://www.bfi.org.uk/sight-and-sound/video/what-neorealism) · [Travel vlog comparison](travel-editing-review.md)
