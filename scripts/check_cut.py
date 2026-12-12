"""Inspect exported cuts, the final shot, near-silence, and an optional aligned dialogue reference."""
import argparse
from bisect import bisect_left
from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess
import tempfile

from finish import measure_loudness, number, transition_overlaps
from render import STILLS, probe, tool
from styles import resolve_matte, resolve_style


def scan_audio(ffmpeg, ffprobe, movie, plan=None):
    streams = probe(ffprobe, movie)["streams"]
    if not any(stream["codec_type"] == "audio" for stream in streams):
        return {"has_audio": False, "near_silence": [], "warnings": []}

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

    loudness = measure_loudness(ffmpeg, movie)
    warnings = []
    lufs = loudness.get("integrated_lufs")
    peak = loudness.get("true_peak_dbfs")
    lra = loudness.get("loudness_range_lu")
    st_min = loudness.get("short_term_min_lufs")
    st_max = loudness.get("short_term_max_lufs")

    clipping_risk = peak is not None and peak > -0.5
    if clipping_risk:
        warnings.append(
            f"True peak is {peak:.1f} dBFS (> -0.5 dBFS); enable audio.master_limiter or lower gain_db to prevent clipping."
        )
    if lufs is not None:
        if lufs < -24.0:
            warnings.append(
                f"Integrated loudness is very quiet ({lufs:.1f} LUFS); target roughly -16 to -14 LUFS for playback."
            )
        elif lufs > -10.5:
            warnings.append(
                f"Integrated loudness is very loud ({lufs:.1f} LUFS); target roughly -16 to -14 LUFS to preserve dynamics."
            )
    if st_min is not None and st_max is not None and (st_max - st_min) > 15.0:
        warnings.append(
            f"Short-term loudness swings by {st_max - st_min:.1f} LU ({st_min:.1f} to {st_max:.1f} LUFS); check scene-to-scene balance."
        )
    if lra is not None and lra > 14.0:
        warnings.append(
            f"Wide loudness range ({lra:.1f} LU); consider balancing quiet/loud shots or enabling audio.auto_duck."
        )

    # Check common music-plan pitfalls when a plan is provided.
    if isinstance(plan, dict) and plan.get("music"):
        music = plan["music"]
        cues = music.get("cues", [music]) if isinstance(music, dict) else []
        for idx, cue in enumerate(cues, 1):
            if not isinstance(cue, dict):
                continue
            role = cue.get("role")
            src = str(cue.get("source", ""))
            is_music = (role == "music") or (role is None and not src.lower().endswith((".mov", ".mp4", ".m4v", ".mkv")))
            if is_music and cue.get("fade_out", 0) < 0.25 and not cue.get("note", ""):
                warnings.append(
                    f"Music cue {idx} ({src}) has little or no fade_out ({cue.get('fade_out', 0)}s); verify it ends on a natural cadence."
                )

    return {
        "has_audio": True,
        "threshold_dbfs": threshold,
        "minimum_seconds": minimum,
        "near_silence": intervals,
        "loudness": loudness,
        "clipping_risk": clipping_risk,
        "warnings": warnings,
    }



def _is_dark_matte(matte_cfg):
    if not isinstance(matte_cfg, dict) or matte_cfg.get("type") not in ("solid", "frame"):
        return False
    color = str(matte_cfg.get("color", "#000000")).lstrip("#")
    if len(color) != 6:
        return True
    try:
        r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
    except ValueError:
        return True
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return luma < 64.0


def _has_camera_motion(shot):
    framing = shot.get("framing")
    if not isinstance(framing, dict):
        return False
    zoom = framing.get("zoom")
    if isinstance(zoom, list) and len(zoom) == 2:
        try:
            z0, z1 = float(zoom[0]), float(zoom[1])
            if abs(z1 - z0) > 1e-4:
                return True
        except (TypeError, ValueError):
            pass
    to = framing.get("to")
    if isinstance(to, list) and len(to) == 2:
        try:
            x0, y0 = float(framing.get("x", 0.5)), float(framing.get("y", 0.5))
            x1, y1 = float(to[0]), float(to[1])
            if abs(x1 - x0) > 1e-4 or abs(y1 - y0) > 1e-4:
                return True
        except (TypeError, ValueError):
            pass
    return False


def scan_vlog_craft(plan, audio_report, duration):
    """Flag common photo-slideshow and silent-export anti-patterns."""
    shots = plan.get("shots", [])
    total = len(shots)
    still_shots = 0
    static_stills = 0
    framed_shots = 0
    location_captions = 0
    has_live_video_audio = False

    for shot in shots:
        src = str(shot.get("source") or "")
        is_still = bool(src) and Path(src).suffix.lower() in STILLS
        if is_still:
            still_shots += 1
            if not _has_camera_motion(shot):
                static_stills += 1
        elif src and shot.get("audio") != "mute":
            has_live_video_audio = True

        if shot.get("framing") or shot.get("collage") or shot.get("card"):
            framed_shots += 1

        cap = shot.get("caption")
        if cap:
            role = cap.get("role") if isinstance(cap, dict) else None
            if role in (None, "location", "date", "title"):
                location_captions += 1

    still_ratio = round(still_shots / total, 3) if total else 0.0
    static_still_ratio = round(static_stills / still_shots, 3) if still_shots else 0.0
    framed_ratio = round(framed_shots / total, 3) if total else 0.0

    music = plan.get("music")
    cues = []
    if isinstance(music, dict):
        cues = music.get("cues", [music]) if "cues" in music else ([music] if music.get("source") else [])
    has_narration_or_dialogue = (
        has_live_video_audio
        or bool(plan.get("subtitles"))
        or any(isinstance(c, dict) and c.get("role") in ("narration", "dialogue") for c in cues)
    )

    warnings = []

    # 1. Effectively silent export check.
    has_audio = bool(audio_report.get("has_audio"))
    lufs = (audio_report.get("loudness") or {}).get("integrated_lufs")
    near_silence = audio_report.get("near_silence") or []
    silent_seconds = sum(float(iv.get("duration", 0.0)) for iv in near_silence)
    silent_ratio = (silent_seconds / duration) if duration > 0 else 0.0
    is_silent = (not has_audio) or (lufs is None) or (lufs < -60.0) or (silent_ratio >= 0.90)
    if duration >= 10.0 and is_silent:
        msg = (
            "Export is effectively silent across the timeline; deliver a scored final.mp4 "
            "(music, narration, or live sound) and keep --no-music only as an additional platform-master.mp4."
        )
        warnings.append(msg)
        audio_warnings = audio_report.setdefault("warnings", [])
        if msg not in audio_warnings:
            audio_warnings.append(msg)

    # 2. Frozen stills slideshow check.
    if total >= 8 and still_ratio >= 0.80 and static_still_ratio >= 0.75:
        warnings.append(
            f"Timeline is {still_shots}/{total} stills with {static_stills}/{still_shots} completely frozen "
            "(slideshow feel); add subtle framing zoom/pan, rhythmic duration contrast, or chapter transitions."
        )

    # 3. Portrait dark letterbox framing check.
    width = float(plan.get("width") or 0)
    height = float(plan.get("height") or 0)
    if height > width > 0 and total >= 6 and still_ratio >= 0.50 and framed_ratio <= 0.30:
        try:
            style_defaults = resolve_style(plan)
            matte_cfg = resolve_matte(style_defaults.get("matte"))
        except ValueError:
            matte_cfg = {"type": "solid", "color": "#000000"}
        if _is_dark_matte(matte_cfg):
            warnings.append(
                f"Only {framed_shots}/{total} shots use framing under a dark {matte_cfg['type']} matte on a vertical canvas, "
                "risking letterboxed slideshow framing; use full-bleed framing crops, matte='blur', or curated paper framing."
            )

    # 4. Location/date caption spam check.
    if total >= 10 and (location_captions / total) > 0.40:
        warnings.append(
            f"High density of location/date captions ({location_captions}/{total} shots) reads like a slide deck; "
            "reserve location tags for major chapter/place turns and carry voice with story/dialogue lines instead."
        )

    return {
        "total_shots": total,
        "still_shots": still_shots,
        "static_still_shots": static_stills,
        "still_ratio": still_ratio,
        "static_still_ratio": static_still_ratio,
        "framed_shots": framed_shots,
        "framed_ratio": framed_ratio,
        "location_caption_shots": location_captions,
        "has_narration_or_dialogue": has_narration_or_dialogue,
        "warnings": warnings,
    }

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
        def _label(shot):
            if "source" in shot:
                return shot["source"]
            if "card" in shot:
                return f"card({shot['card'].get('title', '')[:20]})"
            if "collage" in shot:
                return f"collage({len(shot['collage'].get('sources', []))})"
            return "shot"
        cuts.append({"from_shot": i, "from_source": _label(shots[i - 1]),
                     "to_shot": i + 1, "to_source": _label(shots[i]),
                     "type": shots[i]["transition_in"]["type"] if overlap else "cut",
                     "at_seconds": start / fps, "overlap_frames": overlap, "frames": frames})
    return fps, end, cuts


SAFE_ZONES = {
    # Fractions of (x0, y0, x1, y1) covered by platform UI overlays on portrait 9:16 video.
    "douyin": [
        (0.0, 0.0, 1.0, 0.11, "TOP UI"),
        (0.0, 0.78, 1.0, 1.0, "CAPTION / NAV"),
        (0.84, 0.42, 1.0, 0.78, "ACTIONS"),
    ],
    "xiaohongshu": [
        (0.0, 0.0, 1.0, 0.11, "TOP UI"),
        (0.0, 0.80, 1.0, 1.0, "CAPTION / NAV"),
        (0.85, 0.48, 1.0, 0.80, "ACTIONS"),
    ],
    "reels": [
        (0.0, 0.0, 1.0, 0.12, "TOP UI"),
        (0.0, 0.76, 1.0, 1.0, "CAPTION / NAV"),
        (0.85, 0.45, 1.0, 0.76, "ACTIONS"),
    ],
}


def draw_safe_zone(image_path, platform):
    """Overlay translucent platform UI danger zones on a review frame only (never alters MP4)."""
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise ValueError("--safe-zone requires Python Pillow.") from exc
    im = Image.open(image_path).convert("RGBA")
    w, h = im.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for x0, y0, x1, y1, label in SAFE_ZONES[platform]:
        box = (round(w * x0), round(h * y0), round(w * x1) - 1, round(h * y1) - 1)
        draw.rectangle(box, fill=(225, 58, 72, 62), outline=(255, 110, 120, 195), width=max(1, round(min(w, h) * 0.003)))
        draw.text((box[0] + 6, box[1] + 5), label, fill=(255, 225, 225, 225))
    Image.alpha_composite(im, overlay).convert("RGB").save(image_path)


def sample_frames(ffmpeg, ffprobe, movie, out, fps, total, cuts, safe_zone=None):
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
    # The last cut's "after" frame only shows the arrival of the final shot.
    # Keep its later motion and the actual exit visible, even in a one-shot edit.
    start = cuts[-1]["frames"]["after"] if cuts else 0
    ending = {"start": start, "middle": (start + total - 1) // 2, "last": total - 1}
    groups = [cut["frames"] for cut in cuts] + [ending]
    selected = {}
    for frames in groups:
        for role, frame in frames.items():
            target = frame / fps
            pos = bisect_left(times, target)
            index = min(range(max(0, pos - 1), min(total, pos + 1)), key=lambda j: abs(times[j] - target))
            if abs(times[index] - target) > 0.5 / fps + timebase:
                raise ValueError(f"No exported frame matches the presentation time near {target:.3f}s.")
            selected[index] = {"frame_index": index, "pts": pts[index], "seconds": times[index]}
            frames[role] = index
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
        if safe_zone:
            draw_safe_zone(image, safe_zone)
        selected[index]["image"] = image.name
    for frames in groups:
        for role, index in frames.items():
            frames[role] = selected[index]
    return ending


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
    parser.add_argument("--safe-zone", choices=tuple(SAFE_ZONES),
                        help="Overlay translucent portrait UI safe-zone guides on review frames")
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
            ending = sample_frames(ffmpeg, ffprobe, movie, stage, fps, total, cuts, safe_zone=args.safe_zone)
            audio_report = scan_audio(ffmpeg, ffprobe, movie, plan=plan)
            vlog_checks = scan_vlog_craft(plan, audio_report, total / fps)
            report = {"movie": str(movie), "fps": fps, "frames": total, "duration": total / fps,
                      "cuts": cuts, "ending_frames": ending, "audio": audio_report, "vlog_checks": vlog_checks}
            if args.safe_zone:
                report["safe_zone"] = args.safe_zone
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
