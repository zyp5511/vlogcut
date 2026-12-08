# Context Inserts (External Background Visuals)

Personal footage captures what happened in front of the lens, not always the story behind it. Used sparingly, external background images—maps, archival photos, cultural references, or architectural prints—give a personal vlog the depth and clarity of a short documentary without breaking its lived-in feel.

## When an external image helps the story

Reach for a context insert only when the camera did not capture something that makes the moment richer to understand:

- **Place and route orientation:** a clean map, coastal chart, or vintage map showing where a drive, hike, or train leg went in 2–3 seconds.
- **History and contrast:** an archival photo, historic postcard, or architectural drawing of a landmark, old neighborhood, or century-old shop paired directly with today's footage.
- **Cultural or conversational references:** when companions mention a film location, local dish, book, painting, or historical figure, flash a single verified reference image while their real voices keep playing underneath.
- **Context bridges:** an occasional verified visual detail (a weather chart, trail elevation, or regional overview) that connects two parts of a trip when transitional footage is sparse.

## Visual honesty and editorial restraint

External images look cheap when spliced full-screen like a slideshow or disguised as personal B-roll. Keep them clearly distinct and intentional:

- **Never pretend an external image is your own footage.** Present it as an editorial card floating over gently dimmed live footage (`shot["insert"]`), or inside a clearly labeled gallery frame.
- **Let your own voice or location sound carry across it.** Time the insert inside a real spoken beat or ambient stretch (2.0–3.5 seconds) so the audience hears the trip continuing underneath.
- **Use restraint.** One to four well-chosen inserts in an entire vlog feel curated; ten feel like a lecture.
- **Check rights and record provenance.** Prefer **Wikimedia Commons** (Public Domain, CC0, CC BY, CC BY-SA), museum open-access collections, or openly licensed photography (Unsplash, Pexels). Never use watermarked stock images. Keep the license sidecar in `context/` and include a concise `credit` on the card (for example, `1924 · Wikimedia Commons` or `Photo by ... · CC BY-SA 4.0`) whenever attribution is required or adds documentary charm.

## Search and download with `fetch_context.py`

Use the built-in Wikimedia Commons helper (no API key required) to search openly licensed maps, archival photographs, and landmarks, inspect candidates, and download with automatic license metadata:

```bash
python3 scripts/fetch_context.py search "Santa Cruz Wharf 1924" --limit 6
python3 scripts/fetch_context.py download "File:Santa_Cruz_Wharf_example.jpg" --out context/wharf-1924.jpg
```

`download` saves both the resized raster image (`context/wharf-1924.jpg`) and a JSON sidecar (`context/wharf-1924.json`) containing `page_url`, `license`, `artist`, `date`, and `suggested_credit`. Review the downloaded image and verify its license terms before publishing.

## Render floating documentary inserts in `cut.json`

Attach an `"insert"` object to any video or photo shot. The renderer dims the live shot gently in sync with the card's fade-in and fade-out, adds soft elevation shadow, and matches the active `style` automatically (`polaroid` for `airy`/`film`, `card` for `editorial`, `clean` for `kinetic`):

```json
{
  "source": "working/pier-walk.mp4",
  "start": 1.2,
  "duration": 4.2,
  "audio": "keep",
  "insert": {
    "source": "context/wharf-1924.jpg",
    "at": 0.7,
    "duration": 2.7,
    "label": "Santa Cruz Wharf, 1924",
    "credit": "Public Domain · Wikimedia Commons",
    "layout": "polaroid",
    "position": "right",
    "scale": 0.48,
    "dim_bg": 0.22,
    "tilt": -1.2,
    "fade": 0.28
  }
}
```

- `layout`: `"polaroid"` (archival warm paper mount with caption strip), `"card"` (thin gallery mount matching dark/light style), or `"clean"` (rounded glass-edged floating card).
- `position`: `"center"` (lifted slightly to clear bottom subtitles), `"left"`, `"right"` (keeps a speaker visible beside the card), or `"upper"`.
- `scale`: fraction of canvas (`0.22`–`0.86`, defaults to `0.62` centered or `0.48` left/right).
- `dim_bg`: background dim strength (`0.0`–`0.8`, synced smoothly with the card's fade).
- `tilt`: optional subtle angle in degrees (`-6` to `6`, default `-1.2` for `film` polaroids, `0` otherwise).
- Works alongside both shot-level `caption` and top-level `subtitles`, and exports as a connected clip on lane `1` in `export_fcpxml.py`.
