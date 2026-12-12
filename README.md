<p align="center">
  <img src="assets/vlogcut-icon.png" width="132" height="132" alt="Two friends waving from film frames">
</p>

<h1 align="center">vlogcut</h1>

<p align="center"><strong>Turn the videos and photos on your phone into a vlog you’ll want to share.</strong></p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/after.mp4">
    <img src="assets/vlogcut-demo.gif" width="608" alt="An 11.5-second illustrated vlog that ends with the two friends together">
  </a>
</p>

<p align="center">
  <a href="GETTING_STARTED.md#english"><strong>Try it on your footage</strong></a> · <a href="https://github.com/zyp5511/vlogcut/releases/download/v1.1.0/after.mp4">Download the sample with sound</a> · <a href="SKILL.md">Skill spec</a>
</p>

---

**[v1.1.0](CHANGELOG.md)** · Music follows the action. The ending answers the opening. [Upgrade once for future release notices](GETTING_STARTED.md#updates).

### What’s inside

- **Selectable visual taste & custom look discovery** — Compare 4 distinct built-in styles (`editorial`, `airy`, `film`, `kinetic`) or a freshly synthesized custom look on your own footage with a one-command 2×2 lookbook (`scripts/preview_styles.py`), complete with gallery/blur mattes, pure-FFmpeg film grading, exposure matching (`scripts/match_exposure.py`), and typography presets (`minimal`, `subtitle`, `pill`, `stamp`).
- **Real vlog editing craft, zero GPU** — iPhone HEIC & HDR/Dolby Vision SDR preparation (`scripts/prepare.py`), slow-mo/timelapse (`speed`), smooth keyframe pans (`framing.to`), handheld stabilization (`stabilize`), 2–3 panel film collages (`collage`), minimalist chapter cards (`card`), and continuous cross-cut `.srt` subtitles (`subtitles`).
- **Documentary context inserts** — Search openly licensed maps, archival photos, and landmark references via Wikimedia Commons (`scripts/fetch_context.py`, no API key required) and float them over live shots as `polaroid`, `card`, or `clean` inserts with automatic provenance tracking.
- **Hear the music in the scene** — Try different phrases against the same footage. Let the music ease back when someone speaks and return when the conversation ends. Keep a separate cut with location sound for adding music in your app.
- **Stay for the reply** — When a friend waves, give the other person time to wave back. Let the last chord land when they finally share the frame.
- **Keep editing** — Take the MP4, cover and cut plan with you, or continue in an editor that supports FCPXML.
