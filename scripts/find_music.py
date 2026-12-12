#!/usr/bin/env python3
"""Search and download openly licensed vlog music and ambient beds via Openverse (no API key required)."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://api.openverse.org/v1/audio/"
USER_AGENT = "vlogcut/1.0 (https://github.com/zyp5511/vlogcut)"

VIBE_PRESETS = {
    "airy": {
        "source": "jamendo",
        "category": "music",
        "queries": ["piano", "ambient"],
        "prefer_tags": {"peaceful", "calm", "ambient", "piano", "dreamy", "chillout", "soft", "acoustic", "minimal", "relaxing"},
        "avoid_tags": {"heavy", "metal", "aggressive", "dark", "horror", "dubstep", "techno"},
        "description": "Luminous, calm piano/ambient textures for coastal diaries, cafes, walks, and quiet daily fragments.",
    },
    "editorial": {
        "source": "jamendo",
        "category": "music",
        "queries": ["acoustic", "folk"],
        "prefer_tags": {"acoustic", "guitar", "folk", "indie", "warm", "chill", "lounge", "peaceful", "travel", "hopeful"},
        "avoid_tags": {"metal", "dubstep", "techno", "aggressive", "horror", "children", "advertising"},
        "description": "Warm, restrained acoustic guitar and indie folk that supports travel stories and real dialogue.",
    },
    "film": {
        "source": "jamendo",
        "category": "music",
        "queries": ["jazz", "chill"],
        "prefer_tags": {"jazz", "lounge", "bossa", "chillout", "downtempo", "smooth", "warm", "vintage", "piano", "retro"},
        "avoid_tags": {"metal", "dubstep", "trance", "aggressive", "horror", "children"},
        "description": "Warm jazz, bossa, and mellow lounge textures for nostalgic trips, street walks, and analog moods.",
    },
    "kinetic": {
        "source": "jamendo",
        "category": "music",
        "queries": ["chill", "electronic"],
        "prefer_tags": {"groove", "funk", "house", "upbeat", "energetic", "electronic", "indie", "pop", "chillout", "rhythm"},
        "avoid_tags": {"metal", "horror", "sad", "funeral", "ambient", "sleep", "meditation"},
        "description": "Crisp rhythmic grooves and clean electronic pulse for city hops, night markets, and beat-cut montages.",
    },
    "roadtrip": {
        "source": "jamendo",
        "category": "music",
        "queries": ["acoustic vocal happy", "indie pop vocal", "road trip"],
        "prefer_tags": {"vocal", "male", "female", "singer", "indie", "pop", "folk", "poprock", "guitar", "happy", "summer", "uplifting", "upbeat", "funk"},
        "avoid_tags": {"advertising", "commercial", "corporate", "metal", "horror", "sleep", "meditation", "funeral", "ambient"},
        "prefer_vocals": True,
        "description": "Catchy real-band vocal indie pop, acoustic folk-rock, and upbeat road-trip songs for montages and low-dialogue vlogs.",
    },
    "ambience": {
        "source": "freesound",
        "category": None,
        "queries": ["ocean waves ambience", "rain ambience"],
        "prefer_tags": {"ambience", "nature", "ocean", "waves", "rain", "wind", "cafe", "forest", "field-recording", "atmosphere"},
        "avoid_tags": {"scream", "siren", "alarm", "gun", "explosion", "speech", "voice"},
        "description": "Natural environmental soundscapes (waves, rain, wind, cafe room tone) to keep still/muted shots alive.",
    },
}

CHINESE_VIBE_ALIASES = {
    "治愈": "airy", "日常": "airy", "温柔": "airy", "清新": "airy", "海边": "airy", "散步": "airy", "咖啡": "airy",
    "旅行": "editorial", "故事": "editorial", "公路": "editorial", "自驾": "editorial", "朋友": "editorial", "温暖": "editorial",
    "胶片": "film", "复古": "film", "爵士": "film", "慵懒": "film", "探店": "film", "夜街": "film", "怀旧": "film",
    "卡点": "kinetic", "快闪": "kinetic", "都市": "kinetic", "动感": "kinetic", "夜市": "kinetic", "活力": "kinetic",
    "热歌": "roadtrip", "人声": "roadtrip", "神曲": "roadtrip", "摇滚": "roadtrip", "流行": "roadtrip", "嗨曲": "roadtrip",
    "环境音": "ambience", "白噪音": "ambience", "海浪": "ambience", "雨声": "ambience", "自然": "ambience",
}

DEFAULT_REJECT_WORDS = {
    "christmas", "xmas", "jingle", "santa", "halloween", "spooky", "horror",
    "death metal", "heavy metal", "thrash", "ringtone", "siren", "alarm",
    "podcast", "interview", "audiobook", "lecture", "sermon", "karaoke",
    "ukulele", "corporate", "stock music",
}


def _http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        hint = " (Openverse rate limit—retry shortly, use a local track, or export a --no-music platform master)" if exc.code == 429 else ""
        raise RuntimeError(f"Openverse HTTP {exc.code}: {exc.reason}{hint} ({url})") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network request failed: {exc.reason} (use a local track or --no-music platform master offline)") from exc


def _resolve_vibe(vibe_arg, query_arg):
    if vibe_arg:
        key = vibe_arg.strip().lower()
        if key in VIBE_PRESETS:
            return key
        for zh, mapped in CHINESE_VIBE_ALIASES.items():
            if zh in vibe_arg:
                return mapped
        choices = ", ".join(VIBE_PRESETS)
        raise ValueError(f"Unknown vibe '{vibe_arg}'. Choose one of: {choices}.")
    if query_arg:
        for zh, mapped in CHINESE_VIBE_ALIASES.items():
            if zh in query_arg:
                return mapped
    return "editorial"


def _slugify(text):
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "track").strip()).strip("-").lower()
    return slug[:64] or "track"


STOCK_AD_PHRASES = ("full mix", "full version", "short version", "lite version", "background music", "music bed")


def _score_candidate(item, preset, explicit_query, is_ambience, vocal_mode="instrumental"):
    title = (item.get("title") or "").lower()
    tags = {str(t.get("name", "")).lower() for t in (item.get("tags") or []) if isinstance(t, dict)}
    genres = {str(g).lower() for g in (item.get("genres") or [])}
    all_terms = tags | genres
    haystack = title + " " + " ".join(all_terms)

    explicit_lower = (explicit_query or "").lower()
    for bad in DEFAULT_REJECT_WORDS:
        if bad in haystack and bad not in explicit_lower:
            return None

    dur_ms = item.get("duration") or 0
    dur_s = dur_ms / 1000.0 if dur_ms else 0.0
    if is_ambience:
        if dur_s and not (12.0 <= dur_s <= 600.0):
            return None
    else:
        if dur_s and not (35.0 <= dur_s <= 420.0):
            return None

    score = 0.0
    has_vocal_signal = bool(all_terms & {"vocal", "vocals", "singer", "male", "female", "lyrics"}) or ("vocal" in title)
    if not is_ambience:
        if vocal_mode == "prefer":
            if has_vocal_signal:
                score += 5.0
            if "instrumental" in all_terms and not has_vocal_signal:
                score -= 3.5
            if any(p in title for p in STOCK_AD_PHRASES):
                score -= 4.0
        elif vocal_mode == "allow":
            if has_vocal_signal:
                score += 1.0
            if any(p in title for p in STOCK_AD_PHRASES):
                score -= 2.5
        else:
            if "instrumental" in all_terms:
                score += 4.0
            if "vocal" in haystack or "vocals" in all_terms or "lyrics" in all_terms:
                score -= 5.0
        if all_terms & {"advertising", "commercial"}:
            score -= 2.5
        if 80.0 <= dur_s <= 260.0:
            score += 2.0
    else:
        if 30.0 <= dur_s <= 300.0:
            score += 2.0

    score += 1.5 * len(all_terms & preset["prefer_tags"])
    score -= 3.0 * len(all_terms & preset["avoid_tags"])

    lic = (item.get("license") or "").lower()
    if lic == "cc0":
        score += 2.0
    elif lic == "by":
        score += 1.5
    elif lic == "by-sa":
        score += 0.8

    if item.get("url"):
        score += 1.0
    else:
        return None
    return round(score, 2)


def _format_candidate(item, score):
    lic = (item.get("license") or "").lower()
    ver = item.get("license_version") or ""
    dur_s = round((item.get("duration") or 0) / 1000.0, 1) if item.get("duration") else None
    tags = [t["name"] for t in (item.get("tags") or []) if isinstance(t, dict) and t.get("name")]
    return {
        "id": item.get("id"),
        "title": item.get("title"),
        "creator": item.get("creator"),
        "source": item.get("source"),
        "duration_seconds": dur_s,
        "license": f"cc-{lic}" if lic and not lic.startswith("cc") else lic,
        "license_version": ver,
        "license_url": item.get("license_url"),
        "commercial_ok": "nc" not in lic,
        "genres": item.get("genres") or [],
        "tags": tags[:10],
        "url": item.get("url"),
        "landing_url": item.get("foreign_landing_url"),
        "attribution": item.get("attribution"),
        "score": score,
    }


def shortlist(items, limit, diverse_artists=False):
    """Optionally surface the strongest result by each named artist before repeats."""
    ranked = sorted(items, key=lambda x: (-x["score"], x["title"] or ""))
    if not diverse_artists:
        return ranked[:limit]
    first, repeats, artists = [], [], set()
    for track in ranked:
        artist = " ".join((track.get("creator") or "").casefold().split())
        if artist and artist in artists:
            repeats.append(track)
        else:
            first.append(track)
            artists.add(artist)
    return (first + repeats)[:limit]


def cmd_search(args):
    vibe = _resolve_vibe(args.vibe, args.query)
    preset = VIBE_PRESETS[vibe]
    is_ambience = (vibe == "ambience")

    # Strip Chinese characters from query sent to Openverse (which indexes English metadata).
    english_query = re.sub(r"[\u4e00-\u9fff]+", " ", args.query or "").strip()
    queries = [english_query] if english_query else preset["queries"]

    if is_ambience:
        vocal_mode = "instrumental"
    elif args.vocals:
        vocal_mode = "prefer"
    elif args.allow_vocals:
        vocal_mode = "allow"
    elif preset.get("prefer_vocals"):
        vocal_mode = "prefer"
    else:
        vocal_mode = "instrumental"

    def _fetch_pass(tag_filter):
        for q in queries:
            params = {
                "q": q,
                "source": preset["source"],
                "page_size": max(15, min(20, args.limit * 3)),
            }
            if preset["category"]:
                params["category"] = preset["category"]
            if not is_ambience:
                params["length"] = "medium"
                if tag_filter:
                    params["tags"] = tag_filter
            if args.commercial:
                params["license_type"] = "commercial,modification"
            else:
                params["license_type"] = "modification"

            url = API_ROOT + "?" + urllib.parse.urlencode(params)
            data = _http_json(url)
            for item in data.get("results", []):
                item_id = item.get("id")
                if not item_id or item_id in seen:
                    continue
                score = _score_candidate(item, preset, english_query, is_ambience, vocal_mode=vocal_mode)
                if score is not None:
                    seen[item_id] = _format_candidate(item, score)

    seen = {}
    initial_tag = "instrumental" if (vocal_mode == "instrumental" and not is_ambience) else ("vocal" if vocal_mode == "prefer" else None)
    _fetch_pass(initial_tag)
    relaxed = False
    if initial_tag and len(seen) < max(2, args.limit // 2):
        relaxed = True
        _fetch_pass(None)

    ranked = shortlist(seen.values(), args.limit, args.diverse_artists)
    print(json.dumps({
        "vibe": vibe,
        "vibe_description": preset["description"],
        "commercial_only": bool(args.commercial),
        "vocal_mode": vocal_mode,
        "instrumental_only": (vocal_mode == "instrumental" and not is_ambience),
        "relaxed_instrumental_tag": relaxed,
        "count": len(ranked),
        "results": ranked,
    }, ensure_ascii=False, indent=2))


def _infer_ext(item, content_type):
    ct = (content_type or "").lower()
    if "mpeg" in ct or "mp3" in ct:
        return ".mp3"
    if "wav" in ct or "wave" in ct:
        return ".wav"
    if "ogg" in ct:
        return ".ogg"
    if "flac" in ct:
        return ".flac"
    if "mp4" in ct or "m4a" in ct or "aac" in ct:
        return ".m4a"
    ft = (item.get("filetype") or "").lower()
    if ft.startswith("mp3"):
        return ".mp3"
    if ft in {"wav", "ogg", "flac", "m4a"}:
        return f".{ft}"
    return ".mp3"


def cmd_download(args):
    detail_url = API_ROOT + urllib.parse.quote(args.id.strip()) + "/"
    item = _http_json(detail_url)
    audio_url = item.get("url")
    if not audio_url:
        raise ValueError(f"Openverse item {args.id} has no direct audio URL.")

    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = args.name or _slugify(item.get("title") or args.id)

    req = urllib.request.Request(audio_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            ext = _infer_ext(item, resp.headers.get("Content-Type"))
            audio_path = out_dir / f"{slug}{ext}"
            data = resp.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Download failed with HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Download failed: {exc.reason}") from exc

    if not data:
        raise RuntimeError("Downloaded audio file is empty.")
    audio_path.write_bytes(data)

    license_meta = {
        "id": item.get("id"),
        "title": item.get("title"),
        "creator": item.get("creator"),
        "creator_url": item.get("creator_url"),
        "source": item.get("source"),
        "landing_url": item.get("foreign_landing_url"),
        "download_url": audio_url,
        "license": item.get("license"),
        "license_version": item.get("license_version"),
        "license_url": item.get("license_url"),
        "commercial_ok": "nc" not in (item.get("license") or "").lower(),
        "attribution": item.get("attribution"),
        "local_file": audio_path.name,
    }
    license_path = out_dir / f"{slug}.license.json"
    license_path.write_text(json.dumps(license_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    output = {
        "file": str(audio_path),
        "license_file": str(license_path),
        "metadata": license_meta,
    }

    if args.analyze:
        analyze_script = Path(__file__).resolve().parent / "analyze_music.py"
        cmd = [sys.executable, str(analyze_script), "track", str(audio_path)]
        if args.target_duration is not None:
            cmd += ["--target-duration", str(args.target_duration)]
        if args.hook_at is not None:
            cmd += ["--hook-at", str(args.hook_at)]
        analysis_raw = subprocess.check_output(cmd, text=True)
        output["analysis"] = json.loads(analysis_raw)

    print(json.dumps(output, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    srch = sub.add_parser("search", help="Search openly licensed vlog music or ambient beds")
    srch.add_argument("--vibe", help="Style/vibe preset: airy, editorial, film, kinetic, roadtrip, ambience (or Chinese mood like 治愈/旅行/胶片/卡点/热歌/环境音)")
    srch.add_argument("--query", help="Optional keyword override or refinement (e.g. 'piano', 'bossa', 'rain')")
    srch.add_argument("--limit", type=int, default=8, help="Maximum candidates to return (default: 8)")
    srch.add_argument("--diverse-artists", action="store_true",
                      help="Surface different artists before returning more tracks by the same artist")
    srch.add_argument("--commercial", action="store_true", help="Restrict to commercial-friendly licenses (CC0, CC-BY, CC-BY-SA; excludes NC)")
    srch.add_argument("--allow-vocals", action="store_true", default=False,
                      help="Include tracks with vocals alongside instrumentals (no vocal penalty)")
    srch.add_argument("--vocals", action="store_true", default=False,
                      help="Prefer real-band vocal songs over stock instrumentals (great for photo/montage vlogs without heavy dialogue)")

    dl = sub.add_parser("download", help="Download a track by Openverse ID and save its license sidecar")
    dl.add_argument("id", help="Openverse audio ID from search output")
    dl.add_argument("--out", type=Path, required=True, help="Directory to save audio and .license.json")
    dl.add_argument("--name", help="Optional output filename stem")
    dl.add_argument("--analyze", action="store_true", help="Run analyze_music.py track immediately after download")
    dl.add_argument("--target-duration", type=float, help="Target vlog duration passed to analyze_music.py")
    dl.add_argument("--hook-at", type=float, help="Timeline timestamp where the track's chorus/highlight should land")

    args = parser.parse_args()
    try:
        if args.command == "search":
            cmd_search(args)
        else:
            cmd_download(args)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Music search/download failed. {exc}\n")


if __name__ == "__main__":
    main()
