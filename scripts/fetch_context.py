#!/usr/bin/env python3
"""Search and download openly licensed context images (maps, archives, landmarks) from Wikimedia Commons."""
import argparse
import html
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request

API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "vlogcut/1.0 (https://github.com/zyp5511/vlogcut; local personal vlog editor)"
ALLOWED_MIMES = {"image/jpeg", "image/png", "image/webp"}
TAG_RE = re.compile(r"<[^>]+>")


def clean_html(raw):
    if not raw:
        return ""
    text = TAG_RE.sub(" ", str(raw))
    return " ".join(html.unescape(text).split())


def api_get(params):
    query = urllib.parse.urlencode({**params, "format": "json"})
    req = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_commons_pages(payload, min_width=600):
    pages = (payload.get("query") or {}).get("pages") or {}
    results = []
    for page in sorted(pages.values(), key=lambda p: p.get("index", 9999)):
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = info.get("mime", "")
        width = int(info.get("width") or 0)
        height = int(info.get("height") or 0)
        if mime not in ALLOWED_MIMES or width < min_width or height < 300:
            continue
        meta = info.get("extmetadata") or {}
        license_short = clean_html((meta.get("LicenseShortName") or {}).get("value"))
        artist = re.sub(r"\s*\(\s*talk\s*\)", "", clean_html((meta.get("Artist") or {}).get("value")), flags=re.I)
        date = clean_html((meta.get("DateTimeOriginal") or {}).get("value"))
        desc = clean_html((meta.get("ImageDescription") or {}).get("value"))
        usage = clean_html((meta.get("UsageTerms") or {}).get("value"))
        if len(artist) > 80:
            artist = artist[:77].rstrip() + "..."
        if len(desc) > 180:
            desc = desc[:177].rstrip() + "..."

        year_match = re.search(r"\b(1[5-9]\d{2}|20[0-2]\d)\b", date)
        year = year_match.group(1) if year_match else ""
        credit_parts = [p for p in (year, artist if "public domain" not in license_short.lower() else "", license_short or usage, "Wikimedia Commons") if p]
        suggested_credit = " · ".join(dict.fromkeys(credit_parts))

        results.append({
            "title": page.get("title", ""),
            "width": width,
            "height": height,
            "mime": mime,
            "download_url": info.get("thumburl") or info.get("url", ""),
            "original_url": info.get("url", ""),
            "page_url": info.get("descriptionurl", ""),
            "license": license_short or usage or "Verify on source page",
            "artist": artist,
            "date": date,
            "description": desc,
            "suggested_credit": suggested_credit,
        })
    return results


def search_commons(query, limit=6, max_thumb_width=1600):
    payload = api_get({
        "action": "query",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": query,
        "gsrlimit": str(min(max(limit * 2, 6), 25)),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(max_thumb_width),
    })
    return parse_commons_pages(payload)[:limit]


def fetch_file_info(file_title, max_thumb_width=1600):
    title = file_title if file_title.startswith("File:") else f"File:{file_title}"
    payload = api_get({
        "action": "query",
        "titles": title,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(max_thumb_width),
    })
    items = parse_commons_pages(payload, min_width=100)
    if not items:
        raise ValueError(f"Could not find a usable raster image for '{title}' on Wikimedia Commons.")
    return items[0]


def download_context(file_title, out_path, max_width=1600):
    item = fetch_file_info(file_title, max_thumb_width=max_width)
    url = item["download_url"]
    if not url:
        raise ValueError(f"No download URL returned for '{file_title}'.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    out_path.write_bytes(data)

    sidecar = out_path.with_suffix(".json")
    record = {
        "file": out_path.name,
        "source": "Wikimedia Commons",
        "title": item["title"],
        "page_url": item["page_url"],
        "download_url": url,
        "license": item["license"],
        "artist": item["artist"],
        "date": item["date"],
        "description": item["description"],
        "suggested_credit": item["suggested_credit"],
    }
    sidecar.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path, sidecar, record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    s_cmd = sub.add_parser("search", help="Search Wikimedia Commons for context images")
    s_cmd.add_argument("query", help="Search terms, e.g. 'Santa Cruz Wharf 1924' or 'Kamakura map'")
    s_cmd.add_argument("--limit", type=int, default=6, help="Maximum candidates to return (default: 6)")
    s_cmd.add_argument("--width", type=int, default=1600, help="Target download width in px (default: 1600)")

    d_cmd = sub.add_parser("download", help="Download a Wikimedia Commons file and write its license sidecar")
    d_cmd.add_argument("title", help="Commons file title from search output, e.g. 'File:Example.jpg'")
    d_cmd.add_argument("--out", type=Path, required=True, help="Destination image path, e.g. context/map.jpg")
    d_cmd.add_argument("--width", type=int, default=1600, help="Target download width in px (default: 1600)")

    args = parser.parse_args()
    try:
        if args.command == "search":
            items = search_commons(args.query, limit=args.limit, max_thumb_width=args.width)
            print(json.dumps({"query": args.query, "count": len(items), "results": items},
                             ensure_ascii=False, indent=2))
        else:
            out, sidecar, record = download_context(args.title, args.out.absolute(), max_width=args.width)
            print(json.dumps({"image": str(out), "metadata": str(sidecar), **record},
                             ensure_ascii=False, indent=2))
    except Exception as exc:
        parser.exit(1, f"Context fetch failed. {exc}\n")


if __name__ == "__main__":
    main()
