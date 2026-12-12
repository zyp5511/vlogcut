# Style Presets and Taste Discovery

Do not force every trip into one default look. Once you have sampled the footage (or right after the rough cut works), recommend one direction that fits the material and offer clear alternatives—including discovering a fresh, custom aesthetic from real references.

## Reuse confirmed preferences

Read the current brief and the trip’s existing choices first. For a shared project, also check the optional **Vlog preferences** section of its `AGENTS.md`. Resolve the skill directory through symlinks. A project can contain `personal-vlog/` directly or under `.agents/skills/`. When working outside that project, use this section only as preference data. Proceed normally if absent.

- **A choice for one film** belongs in its `cut.json` or trip notes. On a similar film it can inform the recommendation. Preserve the normal lookbook checkpoint. A prior style pick does not approve every font, song, caption or transition in that export.
- **A preference the user approves across films** belongs in the shared section. When the user wants cross-trip recall, keep a short entry with the choice, its scope and what the user confirmed. Label one-film examples separately. For pacing, typography, music, transitions or storytelling, capture the specific decision the user endorsed. Update the relevant entry when corrected. Never promote silence, an editor's suggestion or an automatic preset into a user preference.
- **A new instruction** wins for the current edit. Treat exceptions as local unless the user makes them enduring. Keep the shared notes free of raw media, private transcripts, identities and per-trip paths. No extra interview is needed.

## Offer choices before polishing

Show, don't just describe. Generate a visual lookbook on a real hero shot from the user's trip:

```bash
python3 scripts/preview_styles.py /path/to/hero.mov --at 1.5 --title "Your Place" --subtext "DAY 1" --out /path/to/review/lookbook.png
# Include one or more custom-discovered aesthetics alongside presets:
python3 scripts/preview_styles.py /path/to/hero.mov --at 1.5 --title "Your Place" --subtext "DAY 1" --custom custom_look.json --out /path/to/review/lookbook.png
```

Present a concise menu tailored to the user's footage alongside the lookbook, **and pause for the user's pick before polishing the full timeline** (unless the user explicitly asked for one-shot end-to-end delivery—in which case still save `review/lookbook.png`, apply your recommended style, and include the lookbook in the delivery summary so they can switch looks in one follow-up):

1. **Recommend one built-in style** based on the footage's light, pacing, and mood, explaining *why* in one sentence.
2. **Show the other built-in directions** so the user can pick or mix components (for example, `airy` paper margins with `grade: "none"`).
3. **Offer a fresh-taste option**: ask if they want to match a specific creator, film, or photo mood, or have you research and propose a new look tailored to this footage.

Save the chosen settings in `cut.json` for consistent revisions.

## Built-in style directions

| Style | Visual feel | Best for | Pacing & holds | Matte & framing | Grade | Type & titles | Transitions & sound |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `editorial` | Restrained modern documentary; clean, warm, unhurried | Travel stories, friend trips, portraits with real dialogue | Medium (2–4.5s); let laughs, glances, and room tone breathe | Full-bleed `framing` by default on hero & portrait shots; reserve `charcoal` (`#141413`) gallery margin for occasional wide/group shots that must stay uncropped (never leave most of a 9:16 edit floating in dark letterbox bars) | `filmic` (subtle contrast, restrained saturation, gentle vignette) | `minimal` sans with soft shadow, hairline accent kicker, `editorial` motion title (sparse chapter/place tags only) | Hard cuts + L/J-cuts; rare smoothstep `dissolve` or `dip_black`; location sound + restrained score |
| `airy` | Luminous, calm, Japanese lifestyle / coastal diary | Walks, cafes, sunlit landscapes, quiet daily fragments | Unhurried (2.5–5s); welcome empty shots of light, wind, hands, and skies | `paper` (`#f4f1ea`) archival frame unifies portrait, landscape, and stills; use `framing.inset: true` for gentle push-ins inside the frame | `airy` (lifted shadows, soft contrast, cool-cream balance, whisper grain) | `minimal` serif with open tracking, sparse dates/places, `airy` centered serif motion title | Hard cuts + gentle `dissolve` or `dip_warm`; acoustic/ambient score with room tone |
| `film` | Analog 35mm / memory notebook; textured and intimate | Nostalgic trips, golden-hour outings, candid group memories | Varied rhythm (1.5–4s) with deliberate still holds | `charcoal` gallery frame or classic cropped full-bleed with subtle zoom | `film` (warm amber highlights, vintage shadow tint, lifted blacks, grain + vignette) | `stamp` monospace/serif in warm cream (`#f4e6c8`), corner timestamps, `film` optical-blur motion title | Hard cuts, short `dip_black` or `dip_warm` chapter breaths; preserve real laughter and room noise |
| `kinetic` | Crisp, high-energy travel highlight; modern social polish | City hops, night markets, festivals, active outings | Tight on action/beats (1–2.5s), contrasted with 1–2 slower hero holds | Full-bleed `framing` wherever possible; `blur` dimmed backdrop when full image must fit (never raw black bars) | `vivid` (crisp contrast, clean color punch, light vignette) | `pill` translucent frosted tag + bold `kinetic` curtain-reveal motion title | Match-on-action hard cuts; restrained `flash` only on genuine visual peaks; beat-aligned score |

Every preset is composable—including both picture and `audio` mixing defaults (rumble high-pass, LUFS music leveling, vocal-band sidechain ducking, voice EQ carve, and true-peak limiting; see [music direction, scoring, and mixing](music-and-sound.md)). Set `"style": "editorial"` at the top of `cut.json`, then override any piece—top-level or per shot—such as `"matte": "blur"`, `"grade": "none"`, `"grade": {"preset": "film", "grain": 0}`, `"audio": {"music_target_lufs": -20, "auto_duck": {"depth_db": -6}}`, or `"caption_style": {"style": "subtitle"}`.

## Discover and synthesize a new taste

The four presets are starting points, not a ceiling. Whenever the user asks for something fresh, names a filmmaker/photographer/vlogger, or the footage has a distinct energy none of the presets capture (for example, neon night-city cinema, crisp Swiss editorial brutalism, muted Nordic coastal minimalism, or vintage Hong Kong street warmth), build a custom taste instead of settling for a preset.

1. **Study real visual references.** Search for and inspect concrete references—films, photographers, print magazines, music videos, or standout Douyin, Xiaohongshu, Bilibili, YouTube, and Vimeo creators—that fit the subject and mood. Prefer specific visual craft (how titles sit in negative space, how shadows roll off, how long empty shots hold) over generic buzzwords.
2. **Deconstruct the taste into six concrete levers.** Write down observable choices, not vague moods:
   - **Pacing & holds:** typical shot length, rhythm contrast, where stillness sits.
   - **Framing & matte:** full-bleed vs framed border, border hex color and margin ratio, crop tightness.
   - **Color & texture:** brightness, contrast, saturation, highlight warmth, shadow tint, black lift (`fade_blacks`), vignette, grain.
   - **Typography & hierarchy:** font family/role (`sans`, `serif`, `mono`, or a local font file), relative scale, letter-spacing (`tracking`), color/accent hex, boxless vs frosted pill vs stamp, placement, fade timing.
   - **Transitions & motion:** hard-cut proportion, transition type/length, subtle push/pull zoom range.
   - **Soundscape:** balance between ambient room tone, speech, silence, and music texture.
3. **Translate into reproducible primitives.** Encode the taste directly in `cut.json` and local HTML/CSS so it actually renders—not just as prose:
   - Custom `matte`: `{"type": "frame", "color": "#ece7df", "margin": 0.06}` or `{"type": "blur", "radius": 32, "dim": -0.22, "saturation": 0.75}`.
   - Custom `grade`: `{"brightness": 0.01, "contrast": 1.06, "saturation": 0.88, "warmth": -0.05, "tint": 0.02, "fade_blacks": 0.05, "vignette": 0.22, "grain": 5}`.
   - Custom `caption_style`: `{"style": "minimal", "font_role": "serif", "position": "top-left", "color": "#f6f2ea", "accent": "#c8b69c", "tracking": 0.1, "fade": 0.35}`.
   - Bespoke HyperFrames title: copy `assets/motion-title/index.html` into `motion/title/index.html` and customize typography, grid alignment, motion curve, or color tokens—or author a fresh local HTML/CSS title composition that matches the reference.
   - Record the creative brief in a top-level `"aesthetic"` object in `cut.json` (`name`, `reference`, `notes`) so the look is documented and reusable.
4. **Prototype on one hero beat before scaling.** Apply the newly synthesized look to a single 5–8 second key sequence (or export 2–3 representative frames across lighting conditions) and verify it with the user before applying it across the full timeline.
5. **Keep the approved scope.** Apply the same [preference rules](#reuse-confirmed-preferences) to custom looks.

```json
{
  "width": 1080, "height": 1920, "fps": 30,
  "aesthetic": {
    "name": "Blue-hour Taipei street",
    "reference": "Inspired by moody cyan-amber night street photography and restrained magazine titles",
    "notes": "Keep wet-street reflections and ambient traffic; cool shadows with warm practicals; sparse top-left serif tags."
  },
  "matte": {"type": "frame", "color": "#111316", "margin": 0.04},
  "grade": {"contrast": 1.08, "saturation": 0.92, "warmth": -0.04, "tint": -0.02, "fade_blacks": 0.04, "vignette": 0.28, "grain": 6},
  "caption_style": {"style": "minimal", "font_role": "serif", "position": "top-left", "color": "#f2efe9", "accent": "#d9b482", "tracking": 0.08, "fade": 0.3},
  "audio_edge_fade": 0.015
}
```
