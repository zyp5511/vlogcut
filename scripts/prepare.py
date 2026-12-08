#!/usr/bin/env python3
"""Prepare phone media for local rendering: convert HEIC to SDR JPEG and tone-map HDR video to SDR."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from render import STILLS, is_hdr_video, probe, tool

HEIC = {".heic", ".heif"}
MOVIES = {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".mts", ".webm"}


def has_ffmpeg_filter(ffmpeg, name):
    out = subprocess.run([ffmpeg, "-hide_banner", "-filters"], check=True,
                         capture_output=True, text=True).stdout
    return f" {name} " in out


def convert_heic(source, dest):
    if sys.platform == "darwin" and shutil.which("sips"):
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "92",
                        str(source), "--out", str(dest)],
                       check=True, stdout=subprocess.DEVNULL)
        return "sips"
    try:
        from PIL import Image, ImageOps
        with Image.open(source) as im:
            ImageOps.exif_transpose(im).convert("RGB").save(dest, "JPEG", quality=92)
        return "pillow"
    except Exception as exc:
        raise ValueError(f"Could not convert {source.name} from HEIC to JPEG ({exc}).") from exc


def tonemap_hdr(ffmpeg, source, dest, use_zscale, video_index=0):
    candidates = []
    if use_zscale:
        vf = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
              "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
        candidates.append(("zscale-hable", vf))
    candidates.extend([
        ("colorspace-bt709", "colorspace=all=bt709:iall=bt2020:fast=1,format=yuv420p"),
        ("swscale-bt709", "scale=in_color_matrix=bt2020:out_color_matrix=bt709,eq=gamma=1.1:contrast=1.06:saturation=1.06,format=yuv420p"),
    ])
    last_err = ""
    for method, vf in candidates:
        res = subprocess.run([
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source), "-map", f"0:{video_index}", "-map", "0:a?",
            "-vf", vf,
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(dest),
        ], capture_output=True, text=True)
        if res.returncode == 0 and dest.is_file() and dest.stat().st_size > 0:
            return method
        last_err = res.stderr.strip()
    raise ValueError(f"Tone-mapping failed for {source.name}: {last_err}")


def unique_dest(out_dir, stem, suffix):
    candidate = out_dir / f"{stem}{suffix}"
    n = 2
    while candidate.exists() or candidate.is_symlink():
        candidate = out_dir / f"{stem}-{n}{suffix}"
        n += 1
    return candidate


def _load_existing_manifest(manifest_path, out_dir):
    if not manifest_path.is_file():
        return {}
    try:
        rows = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    existing = {}
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict) or "original" not in row or "working" not in row:
                continue
            work_path = out_dir / row["working"]
            if work_path.exists():
                existing[row["original"]] = row
    return existing


def prepare_media(inputs, out_dir, copy_sdr=False):
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    use_zscale = has_ffmpeg_filter(ffmpeg, "zscale")
    sources = []
    for p in inputs:
        if p.is_dir():
            sources.extend(sorted(x for x in p.rglob("*") if x.is_file()
                                  and x.suffix.lower() in HEIC | STILLS | MOVIES))
        elif p.is_file() and p.suffix.lower() in HEIC | STILLS | MOVIES:
            sources.append(p)
        else:
            raise ValueError(f"Could not read {p}, or its format is unsupported.")
    sources = list(dict.fromkeys(p.resolve() for p in sources))
    if not sources:
        raise ValueError("No supported media files found.")

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    prior = _load_existing_manifest(manifest_path, out_dir)
    manifest = []
    for src in sources:
        src_key = str(src)
        if src_key in prior:
            prev = prior[src_key]
            # If user requested --copy-sdr and prior entry was a symlink, materialize a real copy.
            prev_path = out_dir / prev["working"]
            if not (copy_sdr and prev_path.is_symlink()):
                manifest.append(prev)
                continue
            prev_path.unlink()

        ext = src.suffix.lower()
        if ext in HEIC:
            dest = unique_dest(out_dir, src.stem, ".jpg")
            method = convert_heic(src, dest)
            manifest.append({"original": src_key, "working": dest.name, "action": f"heic-to-jpeg ({method})"})
            continue
        if ext in MOVIES:
            info = probe(ffprobe, src)
            video = next((s for s in info["streams"] if s["codec_type"] == "video"
                          and not s.get("disposition", {}).get("attached_pic")), None)
            if video and is_hdr_video(video):
                dest = unique_dest(out_dir, f"{src.stem}-sdr", ".mp4")
                method = tonemap_hdr(ffmpeg, src, dest, use_zscale, video_index=video["index"])
                manifest.append({"original": src_key, "working": dest.name, "action": f"hdr-to-sdr ({method})"})
                continue
        if src.parent == out_dir:
            manifest.append({"original": src_key, "working": src.name, "action": "ready-sdr"})
        elif copy_sdr:
            dest = unique_dest(out_dir, src.stem, ext)
            shutil.copy2(src, dest)
            manifest.append({"original": src_key, "working": dest.name, "action": "copied-sdr"})
        else:
            dest = unique_dest(out_dir, src.stem, ext)
            try:
                os.symlink(os.path.relpath(src, out_dir), dest)
                manifest.append({"original": src_key, "working": dest.name, "action": "linked-sdr"})
            except OSError:
                shutil.copy2(src, dest)
                manifest.append({"original": src_key, "working": dest.name, "action": "copied-sdr"})

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_path, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", nargs="+", type=Path, help="Source files or directories")
    parser.add_argument("--out", type=Path, required=True, help="Working directory for prepared SDR media")
    parser.add_argument("--copy-sdr", action="store_true", help="Also copy already-SDR files into --out")
    args = parser.parse_args()
    try:
        manifest_path, rows = prepare_media(args.media, args.out.resolve(), copy_sdr=args.copy_sdr)
        converted = sum(1 for r in rows if r["action"].startswith(("heic-", "hdr-")))
        print(f"{manifest_path}  ({len(rows)} files checked, {converted} converted)")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Prepare failed. {exc}\n")


if __name__ == "__main__":
    main()
