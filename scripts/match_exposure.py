#!/usr/bin/env python3
"""Measure exposure and color cast across cut.json shots and suggest gentle per-shot grade matching."""
import argparse
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from render import STILLS, is_hdr_video, probe, tool
from styles import resolve_grade


def clamp(value, lo, hi):
    return max(lo, min(hi, value))


def sample_clip_color(ffmpeg, ffprobe, source, start, duration, work, tag):
    """Sample 1–3 SDR frames from a shot and return mean luma, contrast std, and warmth bias."""
    try:
        from PIL import Image, ImageStat
    except ImportError as exc:
        raise ValueError("match_exposure.py requires Python Pillow.") from exc

    info = probe(ffprobe, source)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if video is None:
        return None
    is_still = source.suffix.lower() in STILLS
    hdr = is_hdr_video(video)
    times = [0.0] if is_still else [
        round(start + duration * f, 3) for f in (0.15, 0.5, 0.85)
    ]
    base_vf = "scale=240:-2"
    vf = f"colorspace=all=bt709:iall=bt2020:fast=1,{base_vf}" if hdr else base_vf

    lumas, stds, warmths = [], [], []
    for idx, t in enumerate(times):
        out = work / f"{tag}-{idx}.jpg"
        cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
        if not is_still:
            if video.get("codec_name") == "hevc":
                cmd += ["-i", str(source), "-ss", str(t)]
            else:
                cmd += ["-ss", str(t), "-i", str(source)]
        else:
            cmd += ["-i", str(source)]
        base_args = [*cmd, "-map", f"0:{video['index']}", "-frames:v", "1"]
        res = subprocess.run([*base_args, "-vf", vf, "-q:v", "4", str(out)], capture_output=True)
        if res.returncode != 0 and hdr:
            subprocess.run([*base_args, "-vf", base_vf, "-q:v", "4", str(out)], check=True)
        elif res.returncode != 0:
            raise subprocess.CalledProcessError(res.returncode, res.args, res.stdout, res.stderr)
        with Image.open(out) as im:
            rgb = im.convert("RGB")
            stat = ImageStat.Stat(rgb)
            r, g, b = (c / 255.0 for c in stat.mean[:3])
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            l_std = ImageStat.Stat(rgb.convert("L")).stddev[0] / 255.0
            warmth = (r - b) / (luma + 0.18)
            lumas.append(luma)
            stds.append(l_std)
            warmths.append(warmth)
    return {
        "luma": round(sum(lumas) / len(lumas), 4),
        "std": round(sum(stds) / len(stds), 4),
        "warmth": round(sum(warmths) / len(warmths), 4),
    }


def compute_deltas(meas, ref, strength=0.65):
    """Compute restrained FFmpeg grade deltas to harmonize a clip toward a reference."""
    delta = {}
    d_luma = (ref["luma"] - meas["luma"]) * strength
    if abs(d_luma) >= 0.02:
        delta["brightness"] = round(clamp(d_luma * 0.55, -0.10, 0.10), 3)
    d_warm = (ref["warmth"] - meas["warmth"]) * strength
    if abs(d_warm) >= 0.03:
        delta["warmth"] = round(clamp(d_warm * 0.35, -0.09, 0.09), 3)
    if meas["std"] > 0.02 and ref["std"] > 0.02:
        ratio = ref["std"] / meas["std"]
        blended = 1.0 + (ratio - 1.0) * (strength * 0.35)
        if abs(blended - 1.0) >= 0.03:
            delta["contrast"] = round(clamp(blended, 0.92, 1.12), 3)
    return delta


def merge_grade(base_spec, delta):
    base = resolve_grade(base_spec)
    out = dict(base)
    if "brightness" in delta:
        out["brightness"] = round(clamp(out.get("brightness", 0.0) + delta["brightness"], -0.35, 0.35), 3)
    if "warmth" in delta:
        out["warmth"] = round(clamp(out.get("warmth", 0.0) + delta["warmth"], -0.25, 0.25), 3)
    if "contrast" in delta:
        out["contrast"] = round(clamp(out.get("contrast", 1.0) * delta["contrast"], 0.7, 1.4), 3)
    return out


def parse_shot_filter(spec, total_shots):
    """Parse 1-based shot selector like '1-5' or '1,3,5-8' into a set of shot indices."""
    selected = set()
    for part in spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            lo_s, hi_s = token.split("-", 1)
            lo, hi = int(lo_s), int(hi_s)
            if lo < 1 or hi < lo or hi > total_shots:
                raise ValueError(f"Shot range '{token}' is out of bounds (1..{total_shots}).")
            selected.update(range(lo, hi + 1))
        else:
            idx = int(token)
            if not (1 <= idx <= total_shots):
                raise ValueError(f"Shot index {idx} is out of bounds (1..{total_shots}).")
            selected.add(idx)
    if not selected:
        raise ValueError("--shots did not select any valid shot indices.")
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Input cut.json plan")
    parser.add_argument("--reference", type=int,
                        help="1-based reference shot index (default: median-luma shot)")
    parser.add_argument("--shots",
                        help="Optional 1-based shot indices/ranges to match together, e.g. '1-5' or '1,3,6-9'")
    parser.add_argument("--strength", type=float, default=0.65,
                        help="Matching strength between 0.1 and 1.0 (default: 0.65)")
    parser.add_argument("--write", type=Path,
                        help="Optional output cut.json path with suggested per-shot grades applied")
    args = parser.parse_args()

    try:
        if not (0.1 <= args.strength <= 1.0):
            raise ValueError("--strength must be between 0.1 and 1.0.")
        ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
        plan_file = args.plan.resolve(strict=True)
        plan = json.loads(plan_file.read_text(encoding="utf-8"))
        plan_dir = plan_file.parent
        shots = plan.get("shots", [])
        if not shots:
            raise ValueError("cut.json contains no shots.")
        allowed = parse_shot_filter(args.shots, len(shots)) if args.shots else None

        measurements = {}
        with tempfile.TemporaryDirectory(prefix=".match-") as tmp:
            work = Path(tmp)
            for idx, shot in enumerate(shots, 1):
                if allowed is not None and idx not in allowed:
                    continue
                if "card" in shot or "collage" in shot or "source" not in shot:
                    continue
                src = (plan_dir / shot["source"]).resolve(strict=True)
                start = float(shot.get("start", 0.0))
                dur = float(shot["duration"]) * float(shot.get("speed", 1.0))
                stats = sample_clip_color(ffmpeg, ffprobe, src, start, dur, work, f"s{idx:03d}")
                if stats:
                    measurements[idx] = stats

        if not measurements:
            raise ValueError("No video or still shots found to analyze.")

        if args.reference is not None:
            if args.reference not in measurements:
                raise ValueError(f"Reference shot {args.reference} is not a measurable media shot.")
            ref_idx = args.reference
            ref = measurements[ref_idx]
        else:
            median_luma = statistics.median(m["luma"] for m in measurements.values())
            ref_idx = min(measurements, key=lambda i: abs(measurements[i]["luma"] - median_luma))
            ref = measurements[ref_idx]

        luma_vals = [m["luma"] for m in measurements.values()]
        luma_span = round(max(luma_vals) - min(luma_vals), 3)
        warnings = []
        if luma_span >= 0.42 and args.shots is None:
            warnings.append(
                f"Large luma span across shots ({min(luma_vals):.2f}..{max(luma_vals):.2f}); "
                "this edit likely mixes bright daylight and dim/night scenes. Consider matching per lighting scene with --shots or lowering --strength (0.35-0.45)."
            )

        # Determine the plan's baseline grade so merged per-shot grades preserve the chosen style.
        from styles import resolve_style
        base_grade = resolve_style(plan)["grade"]

        report_shots = []
        updated = json.loads(json.dumps(plan))
        for idx, stats in sorted(measurements.items()):
            delta = {} if idx == ref_idx else compute_deltas(stats, ref, args.strength)
            entry = {"shot": idx, "source": shots[idx - 1]["source"], **stats, "delta": delta}
            report_shots.append(entry)
            if delta:
                existing = updated["shots"][idx - 1].get("grade", base_grade)
                updated["shots"][idx - 1]["grade"] = merge_grade(existing, delta)

        report = {
            "reference_shot": ref_idx,
            "reference_source": shots[ref_idx - 1]["source"],
            "reference_stats": ref,
            "luma_span": luma_span,
            "warnings": warnings,
            "shots": report_shots,
        }
        if args.write is not None:
            out_path = args.write.absolute()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            report["written"] = str(out_path)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Exposure matching failed. {exc}\n")


if __name__ == "__main__":
    main()
