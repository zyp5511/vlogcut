"""Build time-labelled visual indexes and technical/exposure metadata for local vlog media."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

STILLS = {".jpeg", ".jpg", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff"}
MOVIES = {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".mts", ".webm"}


def tool(name):
    binary = os.getenv(name.upper()) or shutil.which(name)
    if binary:
        return binary
    cached = Path.home() / ".cache/personal-vlog/bin" / name
    if cached.is_file():
        return str(cached)
    raise ValueError(f"Could not find {name}. Install FFmpeg or set {name.upper()}.")


def run(*args):
    return subprocess.run(list(map(str, args)), check=True, stdout=subprocess.PIPE)


def is_hdr(video):
    return (
        video.get("color_transfer") in {"smpte2084", "arib-std-b67"}
        or video.get("codec_tag_string") in {"dvh1", "dvhe"}
        or any("DOVI" in s.get("side_data_type", "") for s in video.get("side_data_list", []))
    )


def displayed_size(video):
    w, h = int(video["width"]), int(video["height"])
    rot = 0
    for side in video.get("side_data_list", []):
        if "rotation" in side:
            rot = int(round(float(side["rotation"])))
    if not rot and "rotate" in video.get("tags", {}):
        rot = int(round(float(video["tags"]["rotate"])))
    if abs(rot) % 180 == 90:
        w, h = h, w
    orientation = "portrait" if h > w else "landscape" if w > h else "square"
    return w, h, orientation


def measure_luma(frame_paths):
    """Estimate mean luma and contrast across sampled frames using Pillow when available."""
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None
    means, stds = [], []
    for path in frame_paths:
        with Image.open(path) as im:
            stat = ImageStat.Stat(im.convert("L"))
            means.append(stat.mean[0] / 255.0)
            stds.append(stat.stddev[0] / 255.0)
    if not means:
        return None
    mean_luma = round(sum(means) / len(means), 3)
    mean_std = round(sum(stds) / len(stds), 3)
    flag = "dark" if mean_luma < 0.28 else "bright" if mean_luma > 0.74 else "normal"
    return {"luma_mean": mean_luma, "luma_std": mean_std, "exposure": flag}


def sample_timestamps(seconds):
    if seconds <= 10:
        fracs = (0.08, 0.33, 0.63, 0.88)
    elif seconds <= 30:
        fracs = (0.06, 0.24, 0.42, 0.60, 0.78, 0.92)
    else:
        fracs = (0.04, 0.17, 0.30, 0.44, 0.58, 0.72, 0.85, 0.95)
    return [round(seconds * x, 3) for x in fracs]


def index_source(path, number, output, ffmpeg, ffprobe):
    still = path.suffix.lower() in STILLS
    sheet = output / f"{number:03d}.jpg"
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        work = Path(tmp)
        source = path
        if path.suffix.lower() in {".heic", ".heif"} and sys.platform == "darwin":
            source = work / "preview.jpg"
            run("sips", "-s", "format", "jpeg", path, "--out", source)
        info = json.loads(run(ffprobe, "-v", "error", "-show_streams", "-show_format",
                              "-of", "json", source).stdout)
        streams = info["streams"]
        video = next(s for s in streams if s["codec_type"] == "video"
                     and not s.get("disposition", {}).get("attached_pic"))
        w, h, orientation = displayed_size(video)
        hdr = is_hdr(video)
        seconds = None if still else float(video.get("duration") or info["format"]["duration"])
        fps = None
        if not still and video.get("avg_frame_rate") and video["avg_frame_rate"] != "0/0":
            fps = round(float(Fraction(video["avg_frame_rate"])), 2)
        tags = {**info.get("format", {}).get("tags", {}), **video.get("tags", {})}
        creation_time = tags.get("creation_time")
        location = (tags.get("com.apple.quicktime.location.ISO6709")
                    or tags.get("location") or tags.get("location-eng"))

        times = [0] if still else sample_timestamps(seconds)
        # HEVC open GOPs can show damaged frames when FFmpeg seeks before decoding.
        accurate_seek = video["codec_name"] == "hevc"
        frames = []
        frame_paths = []
        base_vf = "scale=320:240:force_original_aspect_ratio=decrease,pad=320:240:(ow-iw)/2:(oh-ih)/2,setsar=1"
        vf = f"colorspace=all=bt709:iall=bt2020:fast=1,{base_vf}" if hdr else base_vf
        for t in times:
            frame = work / f"frame-{len(frames)}.jpg"
            seek = [] if still else ["-ss", str(t)]
            input_args = ["-i", source, *seek] if accurate_seek else [*seek, "-i", source]
            res = subprocess.run([
                str(ffmpeg), "-v", "error", "-y", *input_args, "-map", f"0:{video['index']}",
                "-frames:v", "1", "-vf", vf, "-q:v", "3", str(frame),
            ], capture_output=True)
            if res.returncode != 0 and hdr:
                run(ffmpeg, "-v", "error", "-y", *input_args, "-map", f"0:{video['index']}",
                    "-frames:v", "1", "-vf", base_vf, "-q:v", "3", frame)
            if frame.is_file() and frame.stat().st_size:
                frames.append(t)
                frame_paths.append(frame)
        if not frames:
            raise ValueError(f"Could not extract a frame from {path}.")
        luma = measure_luma(frame_paths)
        cols = 4 if len(frames) > 4 else len(frames)
        rows_n = (len(frames) + cols - 1) // cols
        run(ffmpeg, "-v", "error", "-y", "-i", work / "frame-%d.jpg", "-vf",
            f"tile={cols}x{rows_n}", "-frames:v", "1", "-q:v", "3", work / "sheet.jpg")
        os.replace(work / "sheet.jpg", sheet)
    row = {
        "source": os.path.relpath(path, output),
        "sheet": sheet.name,
        "sample_seconds": frames,
        "duration": round(seconds, 3) if seconds is not None else None,
        "width": w,
        "height": h,
        "orientation": orientation,
        "fps": fps,
        "has_audio": any(s["codec_type"] == "audio" for s in streams),
        "transfer": video.get("color_transfer"),
        "is_hdr": hdr,
    }
    if creation_time:
        row["creation_time"] = creation_time
    if location:
        row["location"] = location
    if luma:
        row.update(luma)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", nargs="+", type=Path, help="chosen source files or directories")
    parser.add_argument("--out", type=Path, required=True, help="new review directory")
    args = parser.parse_args()
    sources = []
    for p in args.media:
        if p.is_dir():
            sources.extend(sorted(x for x in p.rglob("*") if x.is_file()
                                  and x.suffix.lower() in STILLS | MOVIES))
        elif p.is_file() and p.suffix.lower() in STILLS | MOVIES:
            sources.append(p)
        else:
            parser.error(f"Could not read {p}, or its format is unsupported.")
    sources = list(dict.fromkeys(p.resolve() for p in sources))
    if not sources:
        parser.error("The selection contains no supported media to review.")
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    out = args.out.resolve()
    if out.exists():
        parser.error(f"Choose a new review directory. {out} already exists.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / out.name
        stage.mkdir()
        rows = [index_source(p, i, stage, ffmpeg, ffprobe) for i, p in enumerate(sources, 1)]
        for row, path in zip(rows, sources):
            row["source"] = os.path.relpath(path, out)
        (stage / "index.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
        stage.rename(out)
    print(out / "index.json")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
