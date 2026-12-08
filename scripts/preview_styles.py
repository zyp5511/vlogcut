#!/usr/bin/env python3
"""Render a visual style lookbook comparing built-in and custom aesthetics on real footage."""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from captions import caption_overlay, pick_font
from render import STILLS, is_hdr_video, probe, tool, video_filtergraph
from styles import STYLE_PRESETS, resolve_matte, resolve_style


def parse_canvas(spec):
    parts = spec.lower().split("x")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValueError("Use WIDTHxHEIGHT for --canvas, e.g. 960x540 or 540x960.")
    w, h = int(parts[0]), int(parts[1])
    if w < 64 or h < 64 or w % 2 or h % 2:
        raise ValueError("Canvas dimensions must be even integers >= 64.")
    return w, h


def extract_preview_source(ffmpeg, ffprobe, media_path, at, work):
    """Extract a single SDR PNG frame from a video or image (handling HEIC and HDR)."""
    src = media_path
    if src.suffix.lower() in {".heic", ".heif"}:
        if sys.platform != "darwin":
            raise ValueError(f"Convert {src.name} to JPEG first.")
        jpg = work / "heic.jpg"
        subprocess.run(["sips", "-s", "format", "jpeg", str(src), "--out", str(jpg)],
                       check=True, stdout=subprocess.DEVNULL)
        src = jpg
    info = probe(ffprobe, src)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if video is None:
        raise ValueError(f"No video or image stream found in {media_path.name}.")
    is_still = src.suffix.lower() in STILLS
    frame = work / "source_frame.png"
    hdr = is_hdr_video(video)
    base_cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    if not is_still:
        if video.get("codec_name") == "hevc":
            base_cmd += ["-i", str(src), "-ss", str(at)]
        else:
            base_cmd += ["-ss", str(at), "-i", str(src)]
    else:
        base_cmd += ["-i", str(src)]
    base_cmd += ["-map", f"0:{video['index']}", "-frames:v", "1"]
    if hdr:
        res = subprocess.run([*base_cmd, "-vf", "colorspace=all=bt709:iall=bt2020:fast=1", str(frame)],
                             capture_output=True)
        if res.returncode != 0 or not frame.is_file() or frame.stat().st_size == 0:
            subprocess.run([*base_cmd, str(frame)], check=True)
    else:
        subprocess.run([*base_cmd, str(frame)], check=True)
    frame_info = probe(ffprobe, frame)["streams"][0]
    return frame, int(frame_info["width"]), int(frame_info["height"])


def render_tile(ffmpeg, frame_path, spec, title, subtext, canvas, work, idx):
    width, height = canvas
    defaults = resolve_style(spec)
    matte_spec = defaults["matte"]
    grade_spec = defaults["grade"]
    resolved_matte = resolve_matte(matte_spec)
    inset_px = 0
    if resolved_matte["type"] == "frame" and resolved_matte["margin"] > 0:
        inset_px = max(0, round(min(width, height) * resolved_matte["margin"] / 2) * 2)

    graph = video_filtergraph(
        "0:v:0", None, matte_spec, grade_spec, (width, height, 24), 1,
    )
    args = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-loop", "1", "-framerate", "24", "-i", str(frame_path)]
    video_map = "[base]"
    if title:
        cap = {"text": title, "at": 0, "duration": 1.0}
        if subtext and defaults["caption_style"].get("style") != "stamp":
            cap["subtext"] = subtext
        cap_png = work / f"cap-{idx}.png"
        caption_overlay(
            cap, None, (width, height, 24), 1.0, 24, cap_png,
            defaults=defaults["caption_style"], inset_px=inset_px,
        )
        args += ["-i", str(cap_png)]
        graph += ";[base][1:v:0]overlay=0:0[captioned]"
        video_map = "[captioned]"
    out_tile = work / f"tile-{idx}.png"
    args += ["-filter_complex", graph, "-map", video_map, "-frames:v", "1", str(out_tile)]
    subprocess.run(args, check=True)
    return out_tile


def load_custom_specs(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = [data]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("--custom JSON must be an object or array of style specs.")
    labeled = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError("Each custom style entry must be a JSON object.")
        name = (item.get("aesthetic", {}).get("name")
                if isinstance(item.get("aesthetic"), dict) else None) or item.get("name") or f"custom-{i}"
        labeled.append((name, item))
    return labeled


def compose_sheet(tiles, labels, output_path):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise ValueError("Generating a style lookbook requires Python Pillow.") from exc

    images = [Image.open(t).convert("RGB") for t in tiles]
    tw, th = images[0].size
    cols = 2 if len(images) >= 2 else 1
    rows = math.ceil(len(images) / cols)
    gap = max(18, round(min(tw, th) * 0.045))
    header_h = max(32, round(min(tw, th) * 0.085))
    outer = gap

    sheet_w = outer * 2 + cols * tw + (cols - 1) * gap
    sheet_h = outer * 2 + rows * (th + header_h) + (rows - 1) * gap
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 18, 20))
    draw = ImageDraw.Draw(sheet)

    font_path = pick_font(None, "sans", " ".join(labels))
    font = ImageFont.truetype(str(font_path), size=max(14, round(header_h * 0.48)))

    for idx, (img, label) in enumerate(zip(images, labels)):
        r, c = divmod(idx, cols)
        x = outer + c * (tw + gap)
        y = outer + r * (th + header_h + gap)
        draw.text((x + 2, y + round(header_h * 0.22)), label, font=font, fill=(235, 232, 226))
        sheet.paste(img, (x, y + header_h))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="Representative photo or video file")
    parser.add_argument("--out", type=Path, required=True, help="Output lookbook PNG path")
    parser.add_argument("--at", type=float, default=1.0, help="Timestamp in seconds for video input")
    parser.add_argument("--canvas", help="Tile canvas WIDTHxHEIGHT (default: auto from orientation)")
    parser.add_argument("--styles", default="editorial,airy,film,kinetic",
                        help="Comma-separated built-in styles (or 'none' when using --custom only)")
    parser.add_argument("--custom", type=Path,
                        help="Optional JSON file with one or more custom style specs to include")
    parser.add_argument("--title", default="Day One", help="Sample caption title")
    parser.add_argument("--subtext", default="STYLE PREVIEW", help="Sample caption subtext")
    args = parser.parse_args()

    try:
        ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
        media = args.media.resolve(strict=True)
        out = args.out.absolute()
        entries = []
        if args.styles.strip().lower() != "none":
            for raw in args.styles.split(","):
                name = raw.strip()
                if not name:
                    continue
                if name not in STYLE_PRESETS:
                    raise ValueError(f"Unknown built-in style '{name}'. Choose from {', '.join(STYLE_PRESETS)}.")
                entries.append((name, {"style": name}))
        if args.custom is not None:
            entries.extend(load_custom_specs(args.custom.resolve(strict=True)))
        if not entries:
            raise ValueError("Provide at least one style via --styles or --custom.")

        with tempfile.TemporaryDirectory(prefix=".lookbook-") as tmp:
            work = Path(tmp)
            frame, sw, sh = extract_preview_source(ffmpeg, ffprobe, media, args.at, work)
            if args.canvas:
                canvas = parse_canvas(args.canvas)
            else:
                canvas = (450, 800) if sh > sw else (640, 360)
            tiles = []
            labels = []
            for idx, (label, spec) in enumerate(entries):
                tiles.append(render_tile(ffmpeg, frame, spec, args.title, args.subtext, canvas, work, idx))
                labels.append(label)
            compose_sheet(tiles, labels, out)
        print(out)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Lookbook preview failed. {exc}\n")


if __name__ == "__main__":
    main()
