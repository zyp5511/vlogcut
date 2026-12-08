#!/usr/bin/env python3
"""Analyze music structure, loudness, beats, natural endings, and rough-cut speech windows."""
import argparse
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys

from finish import measure_loudness, number, transition_overlaps
from render import probe, tool


SAMPLE_RATE = 8000
FRAME_SECONDS = 0.05  # 50 ms analysis hop (20 Hz)
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_SECONDS)


def _dbfs(rms):
    return round(20.0 * math.log10(max(rms, 1e-6)), 2)


def _extract_pcm(ffmpeg, path, filter_complex, channels, map_label="[out]"):
    cmd = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", str(path),
        "-filter_complex", filter_complex,
        "-map", map_label,
        "-f", "s16le", "-acodec", "pcm_s16le",
        "-ar", str(SAMPLE_RATE), "-ac", str(channels),
        "-",
    ]
    raw = subprocess.check_output(cmd)
    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def _track_band_frames(ffmpeg, path):
    """Extract 50 ms RMS curves for fullband, low (<220 Hz), mid (300-3400 Hz), and high (>3500 Hz)."""
    graph = (
        f"[0:a:0]aresample={SAMPLE_RATE},aformat=sample_fmts=dblp:channel_layouts=mono,asplit=4[f][l][m][h];"
        "[l]lowpass=f=220[lo];"
        "[m]highpass=f=300,lowpass=f=3400[mi];"
        "[h]highpass=f=3500[hi];"
        "[f][lo][mi][hi]amerge=inputs=4,aformat=sample_fmts=s16[out]"
    )
    samples = _extract_pcm(ffmpeg, path, graph, channels=4)
    total_mono = len(samples) // 4
    num_frames = total_mono // FRAME_SAMPLES
    full, low, mid, high = [], [], [], []
    scale = 1.0 / 32768.0
    for idx in range(num_frames):
        base = idx * FRAME_SAMPLES * 4
        sf = sl = sm = sh = 0.0
        for j in range(0, FRAME_SAMPLES * 4, 4):
            vf = samples[base + j] * scale
            vl = samples[base + j + 1] * scale
            vm = samples[base + j + 2] * scale
            vh = samples[base + j + 3] * scale
            sf += vf * vf
            sl += vl * vl
            sm += vm * vm
            sh += vh * vh
        inv = 1.0 / FRAME_SAMPLES
        full.append(math.sqrt(sf * inv))
        low.append(math.sqrt(sl * inv))
        mid.append(math.sqrt(sm * inv))
        high.append(math.sqrt(sh * inv))
    return full, low, mid, high


def _estimate_beats(full, low):
    """Estimate BPM and beat/downbeat grid from fullband + low-end onset flux."""
    n = len(full)
    if n < int(4.0 / FRAME_SECONDS):
        return None, []

    onset = [0.0] * n
    for i in range(1, n):
        df = max(0.0, math.log1p(full[i] * 80.0) - math.log1p(full[i - 1] * 80.0))
        dl = max(0.0, math.log1p(low[i] * 80.0) - math.log1p(low[i - 1] * 80.0))
        onset[i] = df + 1.4 * dl

    # Normalize onset flux by local mean so quiet intros and loud choruses contribute evenly.
    win = 20  # 1 second
    norm = [0.0] * n
    running = sum(onset[:win])
    for i in range(n):
        if i >= win:
            running += onset[i] - onset[i - win]
        local = running / min(i + 1, win)
        norm[i] = max(0.0, onset[i] - 0.85 * local)

    if max(norm) < 1e-4:
        return None, []

    # Autocorrelation over plausible vlog BPM range (68 to 170 BPM).
    min_lag = max(2, round((60.0 / 170.0) / FRAME_SECONDS))
    max_lag = min(n // 3, round((60.0 / 68.0) / FRAME_SECONDS))
    if min_lag >= max_lag:
        return None, []

    best_lag = None
    best_score = -1.0
    scores = {}
    for lag in range(min_lag, max_lag + 1):
        acc = 0.0
        count = n - lag
        for i in range(count):
            acc += norm[i] * norm[i + lag]
        bpm = 60.0 / (lag * FRAME_SECONDS)
        # Gentle prior favoring typical vlog tempos (85-145 BPM) to reduce octave errors.
        prior = 1.0 - 0.18 * ((math.log2(bpm / 112.0)) ** 2)
        score = (acc / max(count, 1)) * max(0.5, prior)
        scores[lag] = score
        if score > best_score:
            best_score = score
            best_lag = lag

    if best_lag is None or best_score <= 0:
        return None, []

    # Parabolic refinement around best_lag.
    refined = float(best_lag)
    if (best_lag - 1) in scores and (best_lag + 1) in scores:
        y0, y1, y2 = scores[best_lag - 1], scores[best_lag], scores[best_lag + 1]
        denom = (y0 - 2.0 * y1 + y2)
        if abs(denom) > 1e-12:
            delta = 0.5 * (y0 - y2) / denom
            if abs(delta) < 0.75:
                refined = best_lag + delta

    period = refined * FRAME_SECONDS
    bpm = round(60.0 / period, 1)

    # Lock beat phase to the strongest onset alignment.
    steps = max(1, round(refined))
    best_phase = 0
    best_phase_score = -1.0
    for phase in range(steps):
        total = 0.0
        pos = float(phase)
        while int(round(pos)) < n:
            total += norm[int(round(pos))]
            pos += refined
        if total > best_phase_score:
            best_phase_score = total
            best_phase = phase

    # Build beat list and snap each beat within +/- 1 frame to local onset peak.
    beats = []
    pos = float(best_phase)
    beat_idx = 0
    while int(round(pos)) < n:
        center = int(round(pos))
        lo = max(0, center - 1)
        hi = min(n - 1, center + 1)
        snapped = max(range(lo, hi + 1), key=lambda k: norm[k])
        beats.append((round(snapped * FRAME_SECONDS, 3), beat_idx))
        pos += refined
        beat_idx += 1

    # Pick which beat mod 4 has the strongest low-end/onset energy as the bar downbeat.
    if len(beats) >= 8:
        mod_scores = [0.0, 0.0, 0.0, 0.0]
        for t, idx in beats:
            frame = min(n - 1, int(round(t / FRAME_SECONDS)))
            mod_scores[idx % 4] += norm[frame] + 0.5 * low[frame]
        downbeat_mod = max(range(4), key=lambda m: mod_scores[m])
    else:
        downbeat_mod = 0

    beat_list = [
        {"source_seconds": t, "is_downbeat": (idx % 4 == downbeat_mod)}
        for t, idx in beats
    ]
    return bpm, beat_list


def _segment_sections(full, mid, duration):
    """Segment track into energy sections with musical role and vocal/mid-band density."""
    n = len(full)
    if n == 0:
        return []

    win = max(1, int(2.0 / FRAME_SECONDS))  # 2-second smoothing window
    smooth_db = []
    for i in range(n):
        lo = max(0, i - win // 2)
        hi = min(n, i + win // 2 + 1)
        rms = math.sqrt(sum(v * v for v in full[lo:hi]) / (hi - lo))
        smooth_db.append(_dbfs(rms))

    active = sorted(db for db in smooth_db if db > -55.0)
    if not active:
        return [{
            "index": 1, "role": "silence", "energy": "silence",
            "start": 0.0, "end": round(duration, 2), "duration": round(duration, 2),
            "rms_dbfs": -90.0, "mid_band_ratio": 0.0, "vocal_or_lead_density": "low",
        }]

    p25 = active[int(0.25 * (len(active) - 1))]
    p60 = active[int(0.60 * (len(active) - 1))]
    p85 = active[int(0.85 * (len(active) - 1))]

    def classify(db):
        if db <= -48.0:
            return "silence"
        if db < p25 - 1.5:
            return "quiet"
        if db < p60:
            return "moderate"
        if db < p85:
            return "energetic"
        return "peak"

    raw_runs = []
    cur_label = classify(smooth_db[0])
    cur_start = 0
    for i in range(1, n):
        label = classify(smooth_db[i])
        if label != cur_label:
            raw_runs.append([cur_label, cur_start, i])
            cur_label = label
            cur_start = i
    raw_runs.append([cur_label, cur_start, n])

    # Merge tiny runs (< 2.5s) into their nearest neighbor to avoid choppy micro-sections.
    min_frames = int(2.5 / FRAME_SECONDS)
    merged = []
    for run in raw_runs:
        if merged and (run[2] - run[1]) < min_frames:
            merged[-1][2] = run[2]
        elif merged and merged[-1][0] == run[0]:
            merged[-1][2] = run[2]
        else:
            merged.append(run)

    # Also merge an overly short leading run into the second run.
    if len(merged) > 1 and (merged[0][2] - merged[0][1]) < min_frames:
        merged[1][1] = merged[0][1]
        merged.pop(0)

    sections = []
    for idx, (energy, f0, f1) in enumerate(merged):
        start_s = round(f0 * FRAME_SECONDS, 2)
        end_s = round(min(duration, f1 * FRAME_SECONDS), 2)
        seg_full = full[f0:f1]
        seg_mid = mid[f0:f1]
        rms_f = math.sqrt(sum(v * v for v in seg_full) / max(len(seg_full), 1))
        rms_m = math.sqrt(sum(v * v for v in seg_mid) / max(len(seg_mid), 1))
        ratio = round(rms_m / max(rms_f, 1e-6), 3)
        if ratio >= 0.72 and _dbfs(rms_f) > -26.0:
            density = "high"
        elif ratio >= 0.55 and _dbfs(rms_f) > -32.0:
            density = "medium"
        else:
            density = "low"

        # Assign an intuitive musical role.
        if energy == "silence":
            role = "silence"
        elif idx == 0 and energy in ("quiet", "moderate") and (end_s - start_s) <= max(20.0, duration * 0.35):
            role = "intro"
        elif idx == len(merged) - 1 and energy in ("quiet", "moderate"):
            role = "outro"
        elif energy == "peak":
            role = "peak"
        elif energy == "quiet":
            role = "valley"
        elif energy == "energetic":
            role = "chorus_or_drive"
        else:
            role = "groove"

        sections.append({
            "index": idx + 1,
            "role": role,
            "energy": energy,
            "start": start_s,
            "end": end_s,
            "duration": round(end_s - start_s, 2),
            "rms_dbfs": _dbfs(rms_f),
            "mid_band_ratio": ratio,
            "vocal_or_lead_density": density,
        })
    return sections


def _detect_ending(full, beats, duration):
    """Find where the track's natural outro / final chord resolves."""
    n = len(full)
    if n == 0:
        return {"outro_start": 0.0, "audible_end": round(duration, 2), "tail_duration": 0.0, "has_natural_decay": False}

    # Find last audible frame above -45 dBFS.
    audible_idx = n - 1
    while audible_idx > 0 and _dbfs(full[audible_idx]) < -45.0:
        audible_idx -= 1
    audible_end = round(min(duration, (audible_idx + 1) * FRAME_SECONDS), 2)

    # Check if the final 3-10s decay gracefully compared to the track's upper-quartile energy.
    active = sorted(_dbfs(v) for v in full if _dbfs(v) > -55.0)
    ref_db = active[int(0.75 * (len(active) - 1))] if active else -20.0

    # Walk backwards from audible_end to find the start of the final decay (last ~6-10s).
    tail_target = max(4.0, min(10.0, audible_end * 0.25))
    raw_outro_start = max(0.0, audible_end - tail_target)

    # Snap outro_start to the nearest downbeat (or beat) for clean bar-aligned tail splicing.
    downbeats = [b["source_seconds"] for b in beats if b["is_downbeat"]]
    candidates = downbeats if downbeats else [b["source_seconds"] for b in beats]
    outro_start = raw_outro_start
    if candidates:
        valid = [t for t in candidates if 2.5 <= (audible_end - t) <= min(14.0, audible_end * 0.45)]
        if valid:
            outro_start = min(valid, key=lambda t: abs(t - raw_outro_start))

    last_2s_idx = max(0, audible_idx - int(2.0 / FRAME_SECONDS))
    last_2s_rms = math.sqrt(sum(v * v for v in full[last_2s_idx:audible_idx + 1]) / max(audible_idx - last_2s_idx + 1, 1))
    has_decay = (_dbfs(last_2s_rms) < ref_db - 4.5) or (duration - audible_end >= 0.4)

    return {
        "outro_start": round(outro_start, 3),
        "audible_end": audible_end,
        "tail_duration": round(max(0.0, audible_end - outro_start), 3),
        "has_natural_decay": has_decay,
    }


def _detect_highlight(full, low, beats, sections, duration):
    """Detect the track's strongest chorus/hook window (Jianying/Douyin-style 高潮片段)."""
    n = len(full)
    if n == 0:
        return {"hook_start": 0.0, "window_end": round(duration, 2), "duration": round(duration, 2), "rms_dbfs": -90.0}

    win_s = min(15.0, max(4.0, duration * 0.35))
    win_f = max(1, min(n, int(win_s / FRAME_SECONDS)))
    step_f = max(1, int(0.5 / FRAME_SECONDS))

    best_start = 0
    best_score = -1.0
    # Avoid starting the hook inside the very last 12% outro unless the track is very short.
    max_start = max(0, min(n - win_f, int((duration * 0.88) / FRAME_SECONDS)))
    for f0 in range(0, max_start + 1, step_f):
        f1 = min(n, f0 + win_f)
        rms_f = math.sqrt(sum(v * v for v in full[f0:f1]) / max(f1 - f0, 1))
        rms_l = math.sqrt(sum(v * v for v in low[f0:f1]) / max(f1 - f0, 1))
        # Reward a real energy lift compared to the 2 seconds immediately before f0 (a drop/chorus entry).
        pre0 = max(0, f0 - int(2.0 / FRAME_SECONDS))
        pre_rms = math.sqrt(sum(v * v for v in full[pre0:f0]) / max(f0 - pre0, 1)) if f0 > pre0 else rms_f
        lift = max(0.0, rms_f - pre_rms)
        score = rms_f + 0.5 * rms_l + 0.4 * lift
        if score > best_score:
            best_score = score
            best_start = f0

    raw_start = best_start * FRAME_SECONDS
    # If there is a clear peak/chorus section overlapping best_start, prefer its clean section boundary.
    for sec in sections:
        if sec["role"] in ("peak", "chorus_or_drive") and abs(sec["start"] - raw_start) <= 4.0:
            raw_start = sec["start"]
            break

    hook_start = _nearest_downbeat(beats, raw_start, lo=0.0, hi=max(0.0, duration - 2.0))
    window_end = round(min(duration, hook_start + win_s), 2)
    f0 = min(n - 1, int(round(hook_start / FRAME_SECONDS)))
    f1 = min(n, max(f0 + 1, int(round(window_end / FRAME_SECONDS))))
    rms_hook = math.sqrt(sum(v * v for v in full[f0:f1]) / max(f1 - f0, 1))
    return {
        "hook_start": round(hook_start, 3),
        "window_end": window_end,
        "duration": round(window_end - hook_start, 2),
        "rms_dbfs": _dbfs(rms_hook),
    }


def _nearest_downbeat(beats, target, lo=0.0, hi=None):
    downbeats = [b["source_seconds"] for b in beats if b["is_downbeat"]]
    pool = downbeats if downbeats else [b["source_seconds"] for b in beats]
    pool = [t for t in pool if t >= lo and (hi is None or t <= hi)]
    if not pool:
        return round(target, 3)
    return round(min(pool, key=lambda t: abs(t - target)), 3)


def _build_target_plan(source_label, duration, target_duration, target_lufs, sections, beats, ending, highlight, at, hook_at=None):
    """Suggest copy-pasteable music.cues for intro cut, hook opening, back-timed reveal, tail-splice, or loop."""
    if target_duration <= 0:
        return None

    # Prefer entering on a non-silent intro or groove section.
    first_usable = next((s for s in sections if s["role"] != "silence"), None)
    entry_raw = first_usable["start"] if first_usable else 0.0
    entry = _nearest_downbeat(beats, entry_raw, lo=0.0, hi=max(0.0, duration - min(duration, target_duration)))
    if entry + target_duration > duration:
        entry = max(0.0, round(duration - target_duration, 3))

    plan = {}
    hook_start = highlight["hook_start"]
    if duration >= target_duration:
        plan["single_cut"] = {
            "source": source_label,
            "role": "music",
            "at": round(at, 3),
            "start": round(entry, 3),
            "duration": round(target_duration, 3),
            "target_lufs": target_lufs,
            "fade_in": 0.8,
            "fade_out": 2.2,
            "fade_curve": "qsin",
        }

        if hook_start > 1.0 and hook_start + target_duration <= duration:
            plan["hook_opening"] = {
                "note": "Starts directly on the chorus/highlight (Douyin/Xiaohongshu 3-second hook style).",
                "source": source_label,
                "role": "music",
                "at": round(at, 3),
                "start": round(hook_start, 3),
                "duration": round(target_duration, 3),
                "target_lufs": target_lufs,
                "fade_in": 0.35,
                "fade_out": 2.2,
                "fade_curve": "qsin",
            }

        if hook_at is not None and hook_at >= at:
            offset_needed = hook_at - at
            if hook_start >= offset_needed:
                back_start = round(hook_start - offset_needed, 3)
                back_at = round(at, 3)
            else:
                # Track doesn't have enough intro before hook_start; delay cue entry so the hook still lands on hook_at.
                back_start = 0.0
                back_at = round(hook_at - hook_start, 3)
            back_dur = round(min(target_duration - (back_at - at), duration - back_start), 3)
            if back_dur > 0:
                plan["hook_aligned"] = {
                    "note": f"Back-timed so the track's highlight ({hook_start:.2f}s) lands right at timeline {hook_at:.2f}s.",
                    "source": source_label,
                    "role": "music",
                    "at": back_at,
                    "start": back_start,
                    "duration": back_dur,
                    "target_lufs": target_lufs,
                    "fade_in": 0.8,
                    "fade_out": 2.2,
                    "fade_curve": "qsin",
                }

        # Tail-splice: body from entry + natural outro crossfaded on a downbeat so the song resolves naturally.
        tail = ending["tail_duration"]
        xf = min(1.2, max(0.4, tail * 0.2))
        if tail >= 2.5 and target_duration >= tail + 3.0 and (entry + target_duration - tail) < ending["outro_start"] - 1.0:
            body_len = round(target_duration - tail + xf, 3)
            # Snap body cut point to nearest beat/downbeat if available.
            body_end_source = _nearest_downbeat(
                beats, entry + body_len, lo=entry + 2.0, hi=ending["outro_start"]
            )
            snapped_body_len = round(body_end_source - entry, 3)
            outro_at = round(at + snapped_body_len - xf, 3)
            outro_dur = round(max(1.5, at + target_duration - outro_at), 3)
            outro_start = round(max(0.0, ending["audible_end"] - outro_dur), 3)
            if snapped_body_len >= 2.0 and outro_start + outro_dur <= duration + 0.05:
                plan["tail_splice"] = {
                    "note": "Crossfades the body into the track's natural ending so the music resolves cleanly on the final frame.",
                    "cues": [
                        {
                            "source": source_label,
                            "role": "music",
                            "at": round(at, 3),
                            "start": round(entry, 3),
                            "duration": snapped_body_len,
                            "target_lufs": target_lufs,
                            "fade_in": 0.8,
                            "fade_out": round(xf, 3),
                            "fade_curve": "qsin",
                        },
                        {
                            "source": source_label,
                            "role": "music",
                            "at": outro_at,
                            "start": outro_start,
                            "duration": round(min(outro_dur, duration - outro_start), 3),
                            "target_lufs": target_lufs,
                            "fade_in": round(xf, 3),
                            "fade_out": 0.4 if ending["has_natural_decay"] else 1.8,
                            "fade_curve": "qsin",
                        },
                    ],
                }
    else:
        plan["loop_cut"] = {
            "note": "Track is shorter than target duration; uses equal-power looping to cover the sequence.",
            "source": source_label,
            "role": "music",
            "at": round(at, 3),
            "start": round(entry, 3),
            "duration": round(target_duration, 3),
            "loop": True,
            "loop_crossfade": 1.0,
            "target_lufs": target_lufs,
            "fade_in": 0.8,
            "fade_out": 2.2,
            "fade_curve": "qsin",
        }
    return plan


def analyze_track(args):
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    source = args.source.resolve(strict=True)
    info = probe(ffprobe, source)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if audio is None:
        raise ValueError(f"{source.name} has no audio stream.")
    duration = float(audio.get("duration") or info["format"].get("duration") or 0)
    if duration <= 0:
        raise ValueError(f"Could not determine duration for {source.name}.")

    loudness = measure_loudness(ffmpeg, source)
    full, low, mid, _high = _track_band_frames(ffmpeg, source)
    bpm, raw_beats = _estimate_beats(full, low)
    sections = _segment_sections(full, mid, duration)
    ending = _detect_ending(full, raw_beats, duration)
    highlight = _detect_highlight(full, low, raw_beats, sections, duration)

    start = number(args.start, "start")
    at = number(args.at, "at")
    window_dur = None if args.duration is None else number(args.duration, "duration")
    if start < 0 or at < 0 or (window_dur is not None and window_dur <= 0):
        raise ValueError("start and at must be nonnegative, and duration must be positive.")

    mapped_beats = [
        {
            "source_seconds": b["source_seconds"],
            "cut_seconds": round(at + b["source_seconds"] - start, 3),
            "is_downbeat": b["is_downbeat"],
        }
        for b in raw_beats
        if start <= b["source_seconds"] and (window_dur is None or b["source_seconds"] < start + window_dur)
    ]

    lufs = loudness.get("integrated_lufs")
    target_lufs = number(args.target_lufs, "target-lufs")
    gain_recs = None
    if lufs is not None:
        gain_recs = {
            "target_lufs": target_lufs,
            "gain_db": round(target_lufs - lufs, 1),
            "under_dialogue_gain_db": round(-26.0 - lufs, 1),
            "montage_gain_db": round(-18.5 - lufs, 1),
        }

    suggested_entries = []
    for wanted in ("intro", "groove", "chorus_or_drive", "peak"):
        sec = next((s for s in sections if s["role"] == wanted), None)
        if sec is not None:
            suggested_entries.append({
                "role": wanted,
                "source_seconds": _nearest_downbeat(raw_beats, sec["start"]),
                "energy": sec["energy"],
                "vocal_or_lead_density": sec["vocal_or_lead_density"],
            })

    result = {
        "source": str(source),
        "duration": round(duration, 3),
        "loudness": loudness,
        "bpm_estimate": bpm,
        "beat_interval_seconds": round(60.0 / bpm, 4) if bpm else None,
        "bar_duration_seconds": round(240.0 / bpm, 4) if bpm else None,
        "gain_recommendations": gain_recs,
        "sections": sections,
        "suggested_entries": suggested_entries,
        "highlight": highlight,
        "ending": ending,
    }
    hook_at = None if args.hook_at is None else number(args.hook_at, "hook-at")
    if hook_at is not None and hook_at < 0:
        raise ValueError("hook-at must be nonnegative.")
    if args.target_duration is not None:
        td = number(args.target_duration, "target-duration")
        result["target_plan"] = _build_target_plan(
            str(args.source), duration, td, target_lufs, sections, raw_beats, ending, highlight, at, hook_at=hook_at
        )
    elif hook_at is not None:
        result["target_plan"] = _build_target_plan(
            str(args.source), duration, max(duration - at, 1.0), target_lufs, sections, raw_beats, ending, highlight, at, hook_at=hook_at
        )
    result["beats"] = mapped_beats
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _analyze_media_speech(ffmpeg, ffprobe, source, threshold_override, min_gap, duck_db):
    info = probe(ffprobe, source)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if audio is None:
        raise ValueError(f"{source.name} has no audio stream.")
    duration = float(audio.get("duration") or info["format"].get("duration") or 0)
    loudness = measure_loudness(ffmpeg, source)

    graph = f"[0:a:0]aformat=channel_layouts=mono,aresample={SAMPLE_RATE},highpass=f=180,lowpass=f=3600[out]"
    samples = _extract_pcm(ffmpeg, source, graph, channels=1)
    num_frames = len(samples) // FRAME_SAMPLES
    scale = 1.0 / 32768.0
    frame_db = []
    frame_peak = []
    for idx in range(num_frames):
        chunk = samples[idx * FRAME_SAMPLES:(idx + 1) * FRAME_SAMPLES]
        rms = math.sqrt(sum((v * scale) ** 2 for v in chunk) / FRAME_SAMPLES)
        peak = max(abs(v) for v in chunk) * scale
        frame_db.append(_dbfs(rms))
        frame_peak.append(_dbfs(peak))

    active = sorted(db for db in frame_db if db > -70.0)
    noise_floor = active[int(0.15 * (len(active) - 1))] if active else -60.0
    if threshold_override is not None:
        threshold = float(threshold_override)
    else:
        threshold = round(max(-38.0, min(-22.0, noise_floor + 9.0)), 1)

    raw_spans = []
    in_span = False
    span_start = 0
    for i, db in enumerate(frame_db):
        if db >= threshold and not in_span:
            in_span = True
            span_start = i
        elif db < threshold and in_span:
            in_span = False
            raw_spans.append([span_start, i])
    if in_span:
        raw_spans.append([span_start, num_frames])

    # Drop brief clicks (< 0.20s) and merge nearby words/sentences separated by < min_gap.
    min_frames = max(1, int(0.20 / FRAME_SECONDS))
    gap_frames = max(1, int(min_gap / FRAME_SECONDS))
    merged = []
    for f0, f1 in raw_spans:
        if (f1 - f0) < min_frames:
            continue
        if merged and (f0 - merged[-1][1]) <= gap_frames:
            merged[-1][1] = f1
        else:
            merged.append([f0, f1])

    speech_windows = []
    suggested_levels = []
    for f0, f1 in merged:
        s_start = round(max(0.0, f0 * FRAME_SECONDS - 0.15), 2)
        s_end = round(min(duration, f1 * FRAME_SECONDS + 0.20), 2)
        if speech_windows and s_start <= speech_windows[-1]["end"]:
            speech_windows[-1]["end"] = max(speech_windows[-1]["end"], s_end)
            speech_windows[-1]["duration"] = round(speech_windows[-1]["end"] - speech_windows[-1]["start"], 2)
            suggested_levels[-1]["end"] = speech_windows[-1]["end"]
            continue
        seg_db = frame_db[f0:f1]
        seg_pk = frame_peak[f0:f1]
        speech_windows.append({
            "start": s_start,
            "end": s_end,
            "duration": round(s_end - s_start, 2),
            "rms_dbfs": round(sum(seg_db) / max(len(seg_db), 1), 1),
            "peak_dbfs": round(max(seg_pk) if seg_pk else -90.0, 1),
        })
        suggested_levels.append({"start": s_start, "end": s_end, "gain_db": duck_db})

    quiet_gaps = []
    cursor = 0.0
    for win in speech_windows:
        if win["start"] - cursor >= 2.0:
            quiet_gaps.append({
                "start": round(cursor, 2),
                "end": win["start"],
                "duration": round(win["start"] - cursor, 2),
            })
        cursor = win["end"]
    if duration - cursor >= 2.0:
        quiet_gaps.append({
            "start": round(cursor, 2),
            "end": round(duration, 2),
            "duration": round(duration - cursor, 2),
        })

    return {
        "source": str(source),
        "duration": round(duration, 3),
        "loudness": loudness,
        "noise_floor_dbfs": round(noise_floor, 1),
        "detection_threshold_dbfs": threshold,
        "speech_windows": speech_windows,
        "quiet_gaps": quiet_gaps,
        "suggested_levels": suggested_levels,
    }


def _analyze_plan_shots(ffmpeg, ffprobe, plan_file, target_speech_lufs):
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    fps = number(plan["fps"], "fps")
    shots = plan["shots"]
    lengths = [round(number(s["duration"], "duration") * fps) for s in shots]
    overlaps = transition_overlaps(shots, lengths, fps)

    cursor = 0
    rows = []
    measured_values = []
    for i, (shot, frames, overlap) in enumerate(zip(shots, lengths, overlaps), 1):
        tl_start = (cursor - overlap) / fps
        tl_end = tl_start + frames / fps
        cursor = cursor - overlap + frames
        if "card" in shot:
            rows.append({
                "shot": i,
                "source": f"card({shot['card'].get('title', '')[:20]})",
                "timeline_start": round(tl_start, 3),
                "timeline_end": round(tl_end, 3),
                "audio": "mute",
                "current_gain_db": 0,
            })
            continue
        if "collage" in shot:
            rows.append({
                "shot": i,
                "source": "collage",
                "timeline_start": round(tl_start, 3),
                "timeline_end": round(tl_end, 3),
                "audio": "mute",
                "current_gain_db": 0,
            })
            continue
        src = (plan_file.parent / shot["source"]).resolve(strict=True)
        speed = number(shot.get("speed", 1.0), "speed")
        row = {
            "shot": i,
            "source": shot["source"],
            "timeline_start": round(tl_start, 3),
            "timeline_end": round(tl_end, 3),
            "audio": shot.get("audio", "keep"),
            "current_gain_db": shot.get("gain_db", 0),
        }
        if shot.get("audio", "keep") == "keep":
            streams = probe(ffprobe, src)["streams"]
            if any(s["codec_type"] == "audio" for s in streams):
                stats = measure_loudness(
                    ffmpeg, src,
                    start=number(shot.get("start", 0), "start"),
                    duration=number(shot["duration"], "duration") * speed,
                )
                lufs = stats.get("integrated_lufs")
                effective = round(lufs + row["current_gain_db"], 1) if lufs is not None else None
                row["source_lufs"] = lufs
                row["effective_lufs"] = effective
                row["true_peak_dbfs"] = stats.get("true_peak_dbfs")
                if lufs is not None:
                    measured_values.append(effective)
                    delta = round(max(-12.0, min(12.0, target_speech_lufs - lufs)), 1)
                    row["suggested_gain_db"] = delta
        rows.append(row)

    spread = round(max(measured_values) - min(measured_values), 1) if len(measured_values) >= 2 else 0.0
    warnings = []
    if spread > 6.0:
        warnings.append(
            f"Audible shots vary by {spread} LU across the cut; balance individual shot gain_db values before mixing music."
        )
    return {
        "plan": str(plan_file),
        "target_speech_lufs": target_speech_lufs,
        "loudness_spread_lu": spread,
        "warnings": warnings,
        "shots": rows,
    }


def analyze_speech(args):
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    target = args.source.resolve(strict=True)
    if target.suffix.lower() == ".json":
        result = _analyze_plan_shots(ffmpeg, ffprobe, target, number(args.target_speech_lufs, "target-speech-lufs"))
    else:
        result = _analyze_media_speech(
            ffmpeg, ffprobe, target,
            args.threshold_db,
            number(args.min_gap, "min-gap"),
            number(args.duck_db, "duck-db"),
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    tr = sub.add_parser("track", help="Analyze a music file's loudness, BPM, sections, and natural ending")
    tr.add_argument("source", type=Path, help="Local audio file (mp3, wav, m4a, flac, etc.)")
    tr.add_argument("--start", type=float, default=0.0, help="Source in-point for beat mapping")
    tr.add_argument("--at", type=float, default=0.0, help="Timeline in-point for beat mapping and cues")
    tr.add_argument("--duration", type=float, help="Optional excerpt duration for beat mapping")
    tr.add_argument("--target-duration", type=float, help="Target scene/video duration to compute single-cut, hook, and tail-splice plans")
    tr.add_argument("--hook-at", type=float, help="Timeline timestamp where the track's chorus/highlight should land (back-timed)")
    tr.add_argument("--target-lufs", type=float, default=-22.0, help="Target music bed loudness in LUFS (default: -22)")

    sp = sub.add_parser("speech", help="Detect speech/ducking windows on a rough-cut MP4/WAV or check per-shot loudness on a cut.json")
    sp.add_argument("source", type=Path, help="Rendered rough-cut MP4/WAV or a cut.json file")
    sp.add_argument("--threshold-db", type=float, help="Override voice-band activity threshold in dBFS")
    sp.add_argument("--min-gap", type=float, default=0.65, help="Merge speech windows separated by less than this many seconds (default: 0.65)")
    sp.add_argument("--duck-db", type=float, default=-9.0, help="Suggested ducking reduction in dB for levels output (default: -9)")
    sp.add_argument("--target-speech-lufs", type=float, default=-18.0, help="Target speech loudness in LUFS when inspecting a cut.json (default: -18)")

    args = parser.parse_args()
    try:
        if args.command == "track":
            analyze_track(args)
        else:
            analyze_speech(args)
    except (OSError, KeyError, ValueError, TypeError, ZeroDivisionError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Audio analysis failed. {exc}\n")


if __name__ == "__main__":
    main()
