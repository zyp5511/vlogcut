"""Inspect exported cut frames, near-silence, and an optional aligned dialogue reference."""
import argparse
from bisect import bisect_left
from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess
import tempfile

from finish import number, transition_overlaps
from render import probe, tool


def scan_audio(ffmpeg, ffprobe, movie):
    streams = probe(ffprobe, movie)["streams"]
    if not any(stream["codec_type"] == "audio" for stream in streams):
        return {"has_audio": False, "near_silence": []}

    threshold = -48
    minimum = 0.5
    result = subprocess.run([
        ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-i", movie, "-map", "0:a:0",
        "-af", f"silencedetect=noise={threshold}dB:duration={minimum}", "-f", "null", "-",
    ], check=True, capture_output=True, text=True)
    intervals = []
    start = None
    for event, timestamp in re.findall(r"silence_(start|end):\s*([-+0-9.eE]+)", result.stderr):
        seconds = float(timestamp)
        if event == "start":
            start = seconds
        elif start is not None:
            intervals.append({"start": start, "end": seconds, "duration": round(seconds - start, 6)})
            start = None
    return {"has_audio": True, "threshold_dbfs": threshold, "minimum_seconds": minimum,
            "near_silence": intervals}


def cut_points(plan):
    fps = number(plan["fps"], "fps")
    shots = plan["shots"]
    if fps <= 0 or not shots:
        raise ValueError("Check the frame rate, the shot list, and the first shot's transition.")
    lengths = [round(number(s["duration"], "duration") * fps) for s in shots]
    if min(lengths) < 1:
        raise ValueError("Each shot must contain at least one frame.")
    overlaps = transition_overlaps(shots, lengths, fps)
    end = lengths[0]
    cuts = []
    for i, overlap in enumerate(overlaps[1:], 1):
        start = end - overlap
        end = start + lengths[i]
        frames = {"before": max(0, start - 1)}
        if overlap:
            frames["middle"] = start + overlap // 2
        frames["after"] = min(start + overlap, end - 1)
        cuts.append({"from_shot": i, "from_source": shots[i - 1]["source"],
                     "to_shot": i + 1, "to_source": shots[i]["source"],
                     "type": shots[i]["transition_in"]["type"] if overlap else "cut",
                     "at_seconds": start / fps, "overlap_frames": overlap, "frames": frames})
    return fps, end, cuts


def sample_frames(ffmpeg, ffprobe, movie, out, fps, total, cuts):
    info = json.loads(subprocess.check_output([
        ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames", "-show_streams",
        "-show_entries", "frame=best_effort_timestamp:stream=time_base,duration", "-of", "json", movie]))
    stream = info["streams"][0]
    timebase = float(Fraction(stream["time_base"]))
    pts = [int(frame["best_effort_timestamp"]) for frame in info["frames"]]
    if len(pts) != total or abs(float(stream["duration"]) - total / fps) > max(1 / fps, 0.04):
        raise ValueError("The exported frame count or duration differs from the cut plan. Check the file version.")
    if any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError("The exported video's presentation timestamps are out of order.")
    times = [(tick - pts[0]) * timebase for tick in pts]
    selected = {}
    for cut in cuts:
        for role, frame in cut["frames"].items():
            target = frame / fps
            pos = bisect_left(times, target)
            index = min(range(max(0, pos - 1), min(total, pos + 1)), key=lambda j: abs(times[j] - target))
            if abs(times[index] - target) > 0.5 / fps + timebase:
                raise ValueError(f"No exported frame matches the presentation time near {target:.3f}s.")
            selected[index] = {"frame_index": index, "pts": pts[index], "seconds": times[index]}
            cut["frames"][role] = index
    if not selected:
        return
    indices = sorted(selected)
    # Decode once in display order. The indices were resolved from the exported PTS above.
    expression = "+".join(f"eq(n,{i})" for i in indices)
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", movie, "-map", "0:v:0",
                    "-vf", f"select='{expression}'", "-vsync", "0",
                    out / "frame-%05d.png"], check=True)
    for order, index in enumerate(indices, 1):
        image = out / f"frame-{order:05d}.png"
        if not image.is_file():
            raise ValueError(f"Could not export frame {index}.")
        selected[index]["image"] = image.name
    for cut in cuts:
        cut["frames"] = {role: selected[index] for role, index in cut["frames"].items()}


def residual(ffmpeg, ffprobe, movie, ref, out, duration, fps):
    info = probe(ffprobe, ref)
    if info["format"]["format_name"] != "wav":
        raise ValueError("--dialogue-ref must be a full-length WAV aligned to the start of the export.")
    source = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if source is None:
        raise ValueError("The reference file has no audio track.")
    ref_duration = float(source.get("duration") or info["format"]["duration"])
    if abs(ref_duration - duration) > max(1 / fps, 1024 / 48000):
        raise ValueError(f"Align the reference ({ref_duration:.3f}s) with the export ({duration:.3f}s) first.")
    samples = round(duration * 48000)
    fmt = f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=end_sample={samples}"
    graph = (f"[0:a:0]{fmt}[mix];[1:a:0]{fmt},volume=-1[negative];"
             "[mix][negative]amix=inputs=2:normalize=0:duration=first[result]")
    output = out / "dialogue-residual.wav"
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", movie, "-i", ref, "-filter_complex",
                    graph, "-map", "[result]", "-c:a", "pcm_f32le", output], check=True)
    return {"file": output.name, "reference": str(ref), "reference_seconds": ref_duration}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("movie", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New directory for review output")
    parser.add_argument("--dialogue-ref", type=Path, help="Full-length dialogue WAV matching the export's timing, channels, levels, and fades")
    args = parser.parse_args()
    try:
        out = args.out.absolute()
        if out.exists() or out.is_symlink():
            raise ValueError(f"Choose a new output directory. {out} already exists.")
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        movie = args.movie.resolve(strict=True)
        fps, total, cuts = cut_points(plan)
        ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            stage = Path(tmp) / "review"
            stage.mkdir()
            sample_frames(ffmpeg, ffprobe, movie, stage, fps, total, cuts)
            report = {"movie": str(movie), "fps": fps, "frames": total, "duration": total / fps,
                      "cuts": cuts, "audio": scan_audio(ffmpeg, ffprobe, movie)}
            if args.dialogue_ref is not None:
                report["dialogue_residual"] = residual(ffmpeg, ffprobe, movie,
                    args.dialogue_ref.resolve(strict=True), stage, total / fps, fps)
            (stage / "index.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
            stage.rename(out)
        print(out / "index.json")
    except (OSError, KeyError, IndexError, ValueError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Review failed. {exc}\n")


if __name__ == "__main__":
    main()
