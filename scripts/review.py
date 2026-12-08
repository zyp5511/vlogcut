"""Build time-labelled visual indexes for a small selection of local vlog media."""
import argparse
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
        video = next(s for s in streams if s["codec_type"] == "video")
        seconds = None if still else float(video.get("duration") or info["format"]["duration"])
        times = [0] if still else [round(seconds * x, 3) for x in (0.08, 0.33, 0.63, 0.88)]
        # HEVC open GOPs can show damaged frames when FFmpeg seeks before decoding.
        accurate_seek = video["codec_name"] == "hevc"
        frames = []
        for t in times:
            frame = work / f"frame-{len(frames)}.jpg"
            seek = [] if still else ["-ss", str(t)]
            input_args = ["-i", source, *seek] if accurate_seek else [*seek, "-i", source]
            run(ffmpeg, "-v", "error", "-y", *input_args, "-map", "0:v:0",
                "-frames:v", "1", "-vf",
                "scale=320:240:force_original_aspect_ratio=decrease,pad=320:240:(ow-iw)/2:(oh-ih)/2,setsar=1",
                "-q:v", "3", frame)
            if frame.is_file() and frame.stat().st_size:
                frames.append(t)
        if not frames:
            raise ValueError(f"Could not extract a frame from {path}.")
        run(ffmpeg, "-v", "error", "-y", "-i", work / "frame-%d.jpg", "-vf",
            f"tile={len(frames)}x1", "-frames:v", "1", "-q:v", "3", work / "sheet.jpg")
        os.replace(work / "sheet.jpg", sheet)
    return {"source": os.path.relpath(path, output), "sheet": sheet.name,
            "sample_seconds": frames, "duration": seconds, "has_audio": any(
                s["codec_type"] == "audio" for s in streams), "transfer": video.get("color_transfer")}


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
