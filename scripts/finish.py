"""Compose overlapping shots and automate, duck, and master audio on the final timeline."""
import math
import re
import subprocess

from styles import denoise_filter_expr

TRANSITIONS = ("dissolve", "flash", "dip_black", "dip_warm")
FADE_CURVES = ("qsin", "hsin", "esin", "log", "exp", "tri")
CUE_ROLES = ("music", "dialogue", "narration", "sfx")
VIDEO_EXTENSIONS = {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".mts", ".webm"}


def number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number.")
    return value


def _db_to_linear(db):
    return 10.0 ** (db / 20.0)


def measure_loudness(ffmpeg, path, start=None, duration=None):
    """Measure EBU R128 integrated loudness (LUFS), LRA, true peak, and short-term range."""
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-nostats"]
    if start is not None and start > 0:
        cmd += ["-ss", f"{start:.6f}"]
    cmd += ["-i", str(path)]
    if duration is not None and duration > 0:
        cmd += ["-t", f"{duration:.6f}"]
    cmd += ["-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    stderr = result.stderr

    summary = stderr.split("Summary:")[-1] if "Summary:" in stderr else stderr

    def parse_float(pattern, text):
        match = re.search(pattern, text)
        if not match:
            return None
        val = float(match.group(1))
        return None if (not math.isfinite(val) or val <= -69.5) else round(val, 2)

    integrated = parse_float(r"Integrated loudness:\s+I:\s*([-+0-9.infINF]+)\s*LUFS", summary)
    lra_match = re.search(r"Loudness range:\s+LRA:\s*([-+0-9.]+)\s*LU", summary)
    lra = round(float(lra_match.group(1)), 2) if lra_match else None
    peak_match = re.search(r"True peak:\s+Peak:\s*([-+0-9.infINF]+)\s*dBFS", summary)
    true_peak = None
    if peak_match:
        val = float(peak_match.group(1))
        if math.isfinite(val) and val > -119.0:
            true_peak = round(val, 2)

    short_terms = [
        float(val)
        for val in re.findall(r"\bS:\s*([-+0-9.]+)", stderr)
        if float(val) > -69.5
    ]
    return {
        "integrated_lufs": integrated,
        "loudness_range_lu": lra,
        "true_peak_dbfs": true_peak,
        "short_term_min_lufs": round(min(short_terms), 2) if short_terms else None,
        "short_term_max_lufs": round(max(short_terms), 2) if short_terms else None,
    }


def transition_filter(kind, frames, fps):
    end = (frames - 1) / fps
    if kind == "dissolve":
        if frames > 1:
            p = f"clip(T/{end:.9f},0,1)"
            weight = f"({p})*({p})*(3-2*({p}))"
        else:
            weight = "0.5"
        return f"blend=all_expr='A*(1-({weight}))+B*({weight})':shortest=1"
    # In limited-range YUV, ease smoothly to a solid frame and back to the incoming shot.
    mid = (frames // 2) / fps
    outgoing = f"lt(T,{mid:.9f})"
    linear = f"clip(if({outgoing},T/{mid:.9f},({end:.9f}-T)/{end - mid:.9f}),0,1)"
    amount = f"({linear})*({linear})*(3-2*({linear}))"
    source = f"if({outgoing},A,B)"
    palette = {
        "flash": (235, 128, 128),
        "dip_black": (16, 128, 128),
        "dip_warm": (224, 122, 133),
    }[kind]
    return "blend=" + ":".join(
        f"c{i}_expr='{source}*(1-({amount}))+{level}*({amount})'"
        for i, level in enumerate(palette)
    ) + ":shortest=1"


def render_piece(ffmpeg, destination, inputs, fps, frames, transition=None):
    """Render one body or one overlap, holding at most two decoders at once."""
    args = [ffmpeg, "-nostdin", "-loglevel", "error", "-filter_complex_threads", "1"]
    graph = []
    for i, (part, first_frame) in enumerate(inputs):
        args += ["-i", str(part)]
        last = first_frame + frames
        graph += [f"[{i}:v]trim=start_frame={first_frame}:end_frame={last},setpts=PTS-STARTPTS[v{i}]",
                  f"[{i}:a]apad,atrim=start_sample={round(first_frame*48000/fps)}:"
                  f"end_sample={round(last*48000/fps)},asetpts=PTS-STARTPTS[a{i}]"]
    video, audio = "[v0]", "[a0]"
    if transition is not None:
        # Equal-power quarter-sine crossfade avoids a loudness dip across the transition.
        graph += [f"[v0][v1]{transition_filter(transition, frames, fps)}[v]",
                  f"[a0][a1]acrossfade=ns={round(frames*48000/fps)}:c1=qsin:c2=qsin[a]"]
        video, audio = "[v]", "[a]"
    args += ["-filter_complex", ";".join(graph), "-map", video, "-map", audio,
             "-t", f"{frames/fps:.9f}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-preset", "veryfast", "-crf", "19", "-c:a", "pcm_s16le", str(destination)]
    subprocess.run(args, check=True)


def transition_overlaps(shots, frame_counts, fps):
    if shots[0].get("transition_in") is not None:
        raise ValueError("The first shot cannot have an overlapping transition.")
    overlaps = [0]
    for i, shot in enumerate(shots[1:], 1):
        transition = shot.get("transition_in")
        if transition is None:
            overlaps.append(0)
            continue
        if not isinstance(transition, dict) or transition.get("type") not in TRANSITIONS:
            raise ValueError(f"transition_in.type must be one of {', '.join(TRANSITIONS)}.")
        frames = round(fps * number(transition["duration"], "transition_in.duration"))
        minimum = 1 if transition["type"] == "dissolve" else 3
        if not minimum <= frames <= min(frame_counts[i], frame_counts[i-1] - overlaps[-1]):
            raise ValueError(f"The transition into shot {i+1} needs at least {minimum} frames and must fit both adjacent shots.")
        overlaps.append(frames)
    return overlaps


def compose_parts(ffmpeg, work, parts, frame_counts, shots, fps):
    overlaps = transition_overlaps(shots, frame_counts, fps)
    overlaps.append(0)
    ready = []
    for i, part in enumerate(parts):
        incoming, outgoing = overlaps[i:i+2]
        if not (incoming or outgoing):
            ready.append(part)
            continue
        if incoming:
            merged = work / f"transition-{i:05}.mov"
            inputs = [(parts[i-1], frame_counts[i-1] - incoming), (part, 0)]
            render_piece(ffmpeg, merged, inputs, fps, incoming, shots[i]["transition_in"]["type"])
            ready.append(merged)
        length = frame_counts[i] - incoming - outgoing
        if length:
            body = work / f"body-{i:05}.mov"
            render_piece(ffmpeg, body, [(part, incoming)], fps, length)
            ready.append(body)
    return ready, sum(frame_counts) - sum(overlaps)


def gain_envelope(levels, gain):
    """Smoothly lower music before dialogue and restore it after dialogue."""
    if not isinstance(levels, list):
        raise ValueError("music.levels must be an array of time windows.")
    spans = sorted((number(s["start"], "levels.start"), number(s["end"], "levels.end"),
                    number(s["gain_db"], "levels.gain_db")) for s in levels)
    events = {}
    last_end = 0
    for start, end, relative in spans:
        if start < last_end or end <= start:
            raise ValueError("Music level windows must have positive duration, start at or after zero, and avoid overlap.")
        events[start] = relative
        events[end] = 0
        last_end = end

    terms = [f"{gain:.4f}"]
    times = list(events)
    previous = 0
    for i, time in enumerate(times):
        change = events[time] - previous
        previous = events[time]
        if not change:
            continue
        # Reserve half of the gap for the neighboring change when cues are close.
        if change < 0:
            before = times[i-1] if i else 0
            ramp = min(0.35, (time - before)/2)
            begin = time - ramp
        else:
            after = times[i+1] if i+1 < len(times) else time+1.1
            ramp = min(0.55, (after - time)/2)
            begin = time
        if ramp:
            terms.append(f"({change})*clip((t-{begin:.9f})/{ramp:.9f},0,1)")
        elif time == 0:
            terms.append(str(change))
    return "+".join(terms)


def infer_cue_role(cue, path):
    role = cue.get("role")
    if role is not None:
        if role not in CUE_ROLES:
            raise ValueError(f"cue.role must be one of {', '.join(CUE_ROLES)}.")
        return role
    return "dialogue" if path.suffix.lower() in VIDEO_EXTENSIONS else "music"


def resolve_cue_gain(cue, path, audio_cfg, ffmpeg, start=0.0, audible=None, role="music"):
    """Compute effective static gain in dB from explicit gain_db and/or target_lufs."""
    has_explicit_gain = "gain_db" in cue and cue["gain_db"] is not None
    trim_db = number(cue["gain_db"], "gain_db") if has_explicit_gain else 0.0

    target_lufs = cue.get("target_lufs")
    if target_lufs is not None:
        target_lufs = number(target_lufs, "target_lufs")
        if not (-40.0 <= target_lufs <= -6.0):
            raise ValueError("target_lufs must be between -40 and -6 LUFS.")
    elif not has_explicit_gain and role == "music" and audio_cfg and audio_cfg.get("music_target_lufs") is not None:
        target_lufs = float(audio_cfg["music_target_lufs"])

    if target_lufs is not None and ffmpeg is not None:
        stats = measure_loudness(ffmpeg, path, start=start, duration=audible)
        measured = stats.get("integrated_lufs")
        if measured is not None:
            level_gain = max(-36.0, min(18.0, target_lufs - measured))
            return round(level_gain + trim_db, 3)

    if has_explicit_gain:
        return trim_db
    return -16.0 if role == "music" else 0.0


def _atempo_chain(speed):
    """Build chained FFmpeg atempo filters for speeds in [0.25, 8.0]."""
    chain = []
    remaining = float(speed)
    while remaining > 2.0 + 1e-6:
        chain.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5 - 1e-6:
        chain.append("atempo=0.5")
        remaining /= 0.5
    if abs(remaining - 1.0) > 1e-5:
        chain.append(f"atempo={remaining:.6f}")
    return chain


def soundtrack_filters(music, audible, start=0, default_fade_curve="qsin", effective_gain_db=None):
    gain = effective_gain_db if effective_gain_db is not None else number(music.get("gain_db", -16), "music.gain_db")
    fade_in = number(music.get("fade_in", 0), "music.fade_in")
    fade_out = number(music.get("fade_out", 0), "music.fade_out")
    if min(fade_in, fade_out) < 0:
        raise ValueError("Music fade durations must be nonnegative.")
    curve = music.get("fade_curve", default_fade_curve)
    if curve not in FADE_CURVES:
        raise ValueError(f"fade_curve must be one of {', '.join(FADE_CURVES)}.")
    fade_in_curve = music.get("fade_in_curve", curve)
    fade_out_curve = music.get("fade_out_curve", curve)
    if fade_in_curve not in FADE_CURVES or fade_out_curve not in FADE_CURVES:
        raise ValueError(f"fade_curve must be one of {', '.join(FADE_CURVES)}.")

    speed = number(music.get("speed", 1.0), "cue.speed")
    if not (0.25 <= speed <= 8.0):
        raise ValueError("cue.speed must be between 0.25 and 8.0.")
    hp_hz = number(music.get("highpass_hz", 0.0) or 0.0, "cue.highpass_hz")
    if hp_hz != 0 and not (20.0 <= hp_hz <= 250.0):
        raise ValueError("cue.highpass_hz must be 0 or between 20 and 250 Hz.")
    dn_expr = denoise_filter_expr(music.get("denoise", False))

    db = gain_envelope(music.get("levels", []), gain)
    first_sample = round(start * 48000)
    src_span = audible * speed
    end_sample = first_sample + round(src_span * 48000)
    filters = ["aresample=48000", "aformat=channel_layouts=stereo",
               f"atrim=start_sample={first_sample}:end_sample={end_sample}", "asetpts=PTS-STARTPTS"]
    if abs(speed - 1.0) > 1e-4:
        filters += _atempo_chain(speed)
        # Restore a fixed layout before splitting the music into ducking bands.
        filters.append("aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo")
        filters += ["apad", f"atrim=end_sample={round(audible * 48000)}", "asetpts=PTS-STARTPTS"]
    if hp_hz > 0:
        filters.append(f"highpass=f={hp_hz:.1f}")
    if dn_expr:
        filters.append(dn_expr)
    filters.append(f"volume='pow(10,({db})/20)':eval=frame")
    if fade_in:
        filters.append(f"afade=t=in:d={min(fade_in, audible):.9f}:curve={fade_in_curve}")
    if fade_out:
        length = min(fade_out, audible)
        filters.append(f"afade=t=out:st={audible - length:.9f}:d={length:.9f}:curve={fade_out_curve}")
    return filters


def _build_cue_graph(input_idx, cue, audible, start, source_duration, default_fade_curve,
                     effective_gain_db, delay_samples, out_label):
    """Build filter nodes for one cue, supporting optional equal-power looping."""
    loop = bool(cue.get("loop", False))
    seg = (source_duration - start) if source_duration else audible
    fade_in = number(cue.get("fade_in", 0), "fade_in")
    fade_out = number(cue.get("fade_out", 0), "fade_out")
    if min(fade_in, fade_out) < 0:
        raise ValueError("Music fade durations must be nonnegative.")
    curve = cue.get("fade_curve", default_fade_curve)
    if curve not in FADE_CURVES:
        raise ValueError(f"fade_curve must be one of {', '.join(FADE_CURVES)}.")

    db = gain_envelope(cue.get("levels", []), effective_gain_db)
    post = [f"volume='pow(10,({db})/20)':eval=frame"]
    if fade_in:
        post.append(f"afade=t=in:d={min(fade_in, audible):.9f}:curve={curve}")
    if fade_out:
        length = min(fade_out, audible)
        post.append(f"afade=t=out:st={audible - length:.9f}:d={length:.9f}:curve={curve}")
    if delay_samples > 0:
        post.append(f"adelay={delay_samples}S:all=1")

    if loop and source_duration and seg < audible - 0.02:
        if seg < 0.5:
            raise ValueError("A looped audio cue needs at least 0.5 seconds of usable source audio.")
        loop_xf = number(cue.get("loop_crossfade", 0.75), "loop_crossfade")
        if loop_xf < 0:
            raise ValueError("loop_crossfade must be nonnegative.")
        xf = min(loop_xf, seg / 4.0)
        step = seg - xf
        copies = max(2, math.ceil((audible - xf) / step))
        if copies > 64:
            raise ValueError("Looped cue requires too many repetitions (>64); use a longer audio track.")
        first_s = round(start * 48000)
        end_s = first_s + round(seg * 48000)
        split_labels = "".join(f"[lp{input_idx}_{k}]" for k in range(copies))
        nodes = [
            f"[{input_idx}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
            f"atrim=start_sample={first_s}:end_sample={end_s},asetpts=PTS-STARTPTS,"
            f"asplit={copies}{split_labels}"
        ]
        prev = f"[lp{input_idx}_0]"
        xf_samples = max(1, round(xf * 48000))
        for k in range(1, copies):
            nxt = f"[lp{input_idx}_m{k}]"
            if xf > 0:
                nodes.append(f"{prev}[lp{input_idx}_{k}]acrossfade=ns={xf_samples}:c1=qsin:c2=qsin{nxt}")
            else:
                nodes.append(f"{prev}[lp{input_idx}_{k}]concat=n=2:v=0:a=1{nxt}")
            prev = nxt
        nodes.append(
            f"{prev}atrim=end_sample={round(audible * 48000)},asetpts=PTS-STARTPTS,"
            + ",".join(post) + out_label
        )
        return nodes

    filters = soundtrack_filters(
        cue, audible, start=start, default_fade_curve=default_fade_curve,
        effective_gain_db=effective_gain_db,
    )
    if delay_samples > 0:
        filters.append(f"adelay={delay_samples}S:all=1")
    return [f"[{input_idx}:a:0]" + ",".join(filters) + out_label]


def _sidechain_duck_params(duck_cfg):
    depth_db = abs(float(duck_cfg.get("depth_db", -8.0)))
    threshold_db = float(duck_cfg.get("threshold_db", -28.0))
    attack_ms = float(duck_cfg.get("attack_ms", 40.0))
    release_ms = float(duck_cfg.get("release_ms", 600.0))

    # Cap the sidechain detector ceiling above threshold so loud laughs duck smoothly
    # by roughly depth_db without crushing the music to silence.
    headroom_db = max(12.0, depth_db + 2.5)
    ceiling_db = min(-1.0, threshold_db + headroom_db)
    effective_headroom = max(depth_db + 0.5, ceiling_db - threshold_db)
    ratio = min(18.0, max(1.5, 1.0 / max(0.05, 1.0 - depth_db / effective_headroom)))

    return {
        "threshold": max(0.001, min(1.0, _db_to_linear(threshold_db))),
        "ceiling": max(0.01, min(0.98, _db_to_linear(ceiling_db))),
        "ratio": ratio,
        "attack_ms": attack_ms,
        "release_ms": release_ms,
    }


def build_mix_options(entries, paths, duration, available, ffmpeg=None,
                      audio_cfg=None, has_location_audio=True, legacy_single=False, split_music=False):
    """Build FFmpeg inputs and filter_complex for bus-separated mixing, auto-ducking, and limiting."""
    cfg = audio_cfg or {}
    default_curve = cfg.get("fade_curve", "qsin")
    total_samples = round(duration * 48000)

    inputs = []
    graph = [
        f"[0:a:0]aresample=48000,aformat=channel_layouts=stereo,apad,"
        f"atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[loc_base]"
    ]
    speech_labels = ["[loc_base]"]
    music_labels = []
    sfx_labels = []
    has_speech_cues = False

    for i, (cue, path, source_duration) in enumerate(zip(entries, paths, available), 1):
        role = "music" if legacy_single else infer_cue_role(cue, path)
        cue_speed = number(cue.get("speed", 1.0), "cue.speed")
        if not 0.25 <= cue_speed <= 8:
            raise ValueError("cue.speed must be between 0.25 and 8.0.")
        if legacy_single:
            at = 0.0
            start = number(cue.get("start", 0), "music.start")
            loop = bool(cue.get("loop", False))
            if start < 0:
                raise ValueError("music.start must be nonnegative.")
            audible = duration if loop else (min(duration, (source_duration - start) / cue_speed) if source_duration else duration)
        else:
            at = number(cue["at"], "cue.at")
            start = number(cue.get("start", 0), "cue.start")
            length = number(cue["duration"], "cue.duration")
            loop = bool(cue.get("loop", False))
            if not 0 <= at < duration or start < 0 or length <= 0:
                raise ValueError(f"Music cue {i} has a start time or duration outside the allowed range.")
            audible = min(length, duration - at)
            if source_duration and not loop:
                audible = min(audible, (source_duration - start) / cue_speed)
        if round(audible * 48000) < 1:
            raise ValueError(f"Music cue {i} has no usable audio samples.")

        # Match the source span consumed by soundtrack_filters before tempo conversion.
        span = audible * (1.0 if loop else cue_speed)
        measure_dur = min(span, source_duration - start) if source_duration else span
        gain_db = resolve_cue_gain(cue, path, cfg, ffmpeg, start=start, audible=measure_dur, role=role)
        label = f"[cue{i}]"
        inputs += ["-i", str(path)]
        graph += _build_cue_graph(
            i, cue, audible, start, source_duration, default_curve,
            gain_db, round(at * 48000), label,
        )
        if role in ("dialogue", "narration"):
            speech_labels.append(label)
            has_speech_cues = True
        elif role == "sfx":
            sfx_labels.append(label)
        else:
            music_labels.append(label)

    # Assemble speech / location bus (exact timeline length).
    if len(speech_labels) == 1:
        speech_bus = "[loc_base]"
    else:
        graph.append(
            "".join(speech_labels)
            + f"amix=inputs={len(speech_labels)}:duration=first:normalize=0,"
              f"atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[speech_bus]"
        )
        speech_bus = "[speech_bus]"

    has_speech = bool(has_location_audio or has_speech_cues)
    final_inputs = []

    # Assemble music bus with optional vocal-band EQ carve and sidechain ducking.
    if music_labels:
        if len(music_labels) == 1:
            graph.append(
                f"{music_labels[0]}apad,atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[music_raw]"
            )
        else:
            graph.append(
                "".join(music_labels)
                + f"amix=inputs={len(music_labels)}:duration=longest:normalize=0,apad,"
                  f"atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[music_raw]"
            )

        music_stage = "[music_raw]"
        carve_db = float(cfg.get("voice_carve_db", 0.0) or 0.0)
        duck_cfg = cfg.get("auto_duck") or {}
        if has_speech and duck_cfg.get("enabled"):
            graph.append(f"{speech_bus}asplit=2[speech_mix][sc_raw]")
            if carve_db < -0.05:
                # Pure-CPU Linkwitz-Riley 4th-order multiband vocal-pocket ducking:
                # during silence the music stays 100% full-spectrum; during speech the
                # 300-3400 Hz vocal zone ducks deeper while bass warmth & high air stay alive.
                base_depth = abs(float(duck_cfg.get("depth_db", -8.0)))
                outer_cfg = {**duck_cfg, "depth_db": -max(2.0, base_depth * 0.65)}
                mid_cfg = {
                    **duck_cfg,
                    "depth_db": -min(16.0, base_depth + abs(carve_db)),
                    "attack_ms": max(5.0, float(duck_cfg.get("attack_ms", 40.0)) * 0.8),
                }
                outer_p = _sidechain_duck_params(outer_cfg)
                mid_p = _sidechain_duck_params(mid_cfg)
                graph.append(
                    f"[sc_raw]highpass=f=200,lowpass=f=3500,asplit=2[sc_o_in][sc_m_in]"
                )
                graph.append(
                    f"[sc_o_in]alimiter=limit={outer_p['ceiling']:.6f}:attack=5:release=50:level=disabled[sc_o]"
                )
                graph.append(
                    f"[sc_m_in]alimiter=limit={mid_p['ceiling']:.6f}:attack=5:release=50:level=disabled[sc_m]"
                )
                graph.append(f"{music_stage}acrossover=split=300 3400:order=4th[m_lo][m_mid][m_hi]")
                graph.append("[m_lo][m_hi]amix=inputs=2:duration=first:normalize=0[m_outer]")
                graph.append(
                    f"[m_outer][sc_o]sidechaincompress="
                    f"threshold={outer_p['threshold']:.6f}:ratio={outer_p['ratio']:.3f}:"
                    f"attack={outer_p['attack_ms']:.1f}:release={outer_p['release_ms']:.1f}:"
                    f"knee=4:detection=rms:link=average[m_outer_d]"
                )
                graph.append(
                    f"[m_mid][sc_m]sidechaincompress="
                    f"threshold={mid_p['threshold']:.6f}:ratio={mid_p['ratio']:.3f}:"
                    f"attack={mid_p['attack_ms']:.1f}:release={mid_p['release_ms']:.1f}:"
                    f"knee=4:detection=rms:link=average[m_mid_d]"
                )
                graph.append(
                    "[m_outer_d][m_mid_d]amix=inputs=2:duration=first:normalize=0,"
                    f"atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[music_bus]"
                )
            else:
                params = _sidechain_duck_params(duck_cfg)
                graph.append(
                    f"[sc_raw]highpass=f=200,lowpass=f=3500,"
                    f"alimiter=limit={params['ceiling']:.6f}:attack=5:release=50:level=disabled[sc_key]"
                )
                graph.append(
                    f"{music_stage}[sc_key]sidechaincompress="
                    f"threshold={params['threshold']:.6f}:ratio={params['ratio']:.3f}:"
                    f"attack={params['attack_ms']:.1f}:release={params['release_ms']:.1f}:"
                    f"knee=4:detection=rms:link=average[music_bus]"
                )
            final_inputs.append("[speech_mix]")
            final_inputs.append("[music_bus]")
        else:
            if has_speech and carve_db < -0.05:
                graph.append(f"{music_stage}equalizer=f=1400:t=q:w=0.95:g={carve_db:.2f}[music_eq]")
                music_stage = "[music_eq]"
            final_inputs.append(speech_bus)
            final_inputs.append(music_stage)
    else:
        final_inputs.append(speech_bus)

    if split_music:
        if not music_labels:
            raise ValueError("A music stem requires at least one music cue.")
        # Split after speech ducking and EQ, before summing in effects and mastering.
        graph.append(f"{final_inputs[-1]}asplit=2[score_to_mix][score_reference]")
        final_inputs[-1] = "[score_to_mix]"

    if sfx_labels:
        if len(sfx_labels) == 1:
            graph.append(
                f"{sfx_labels[0]}apad,atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[sfx_bus]"
            )
        else:
            graph.append(
                "".join(sfx_labels)
                + f"amix=inputs={len(sfx_labels)}:duration=longest:normalize=0,apad,"
                  f"atrim=end_sample={total_samples},asetpts=PTS-STARTPTS[sfx_bus]"
            )
        final_inputs.append("[sfx_bus]")

    limiter = ""
    if cfg.get("master_limiter"):
        peak_db = float(cfg.get("true_peak_db", -1.0))
        limit = max(0.25, min(0.99, _db_to_linear(peak_db)))
        limiter = f",alimiter=limit={limit:.6f}:attack=5:release=50:level=disabled"

    if len(final_inputs) == 1:
        graph.append(
            f"{final_inputs[0]}atrim=end_sample={total_samples}{limiter}[mix]"
        )
    else:
        graph.append(
            "".join(final_inputs)
            + f"amix=inputs={len(final_inputs)}:duration=first:normalize=0,"
              f"atrim=end_sample={total_samples}{limiter}[mix]"
        )

    return [*inputs, "-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", "[mix]"]


def soundtrack_options(music, source, duration, available, ffmpeg=None,
                       audio_cfg=None, has_location_audio=True, split_music=False):
    return build_mix_options(
        [music], [source], duration, [available], ffmpeg=ffmpeg,
        audio_cfg=audio_cfg, has_location_audio=has_location_audio, legacy_single=True, split_music=split_music,
    )


def cue_options(cues, paths, duration, available, ffmpeg=None,
                audio_cfg=None, has_location_audio=True, split_music=False):
    return build_mix_options(
        cues, paths, duration, available, ffmpeg=ffmpeg,
        audio_cfg=audio_cfg, has_location_audio=has_location_audio, legacy_single=False, split_music=split_music,
    )


def stem_output(path):
    """Extra FFmpeg output options for a new, duration-aligned diagnostic WAV."""
    if path is None:
        return []
    if path.suffix.lower() != ".wav" or path.exists() or path.is_symlink():
        raise ValueError("Choose a new WAV path for --music-stem.")
    path.parent.mkdir(parents=True, exist_ok=True)
    return ["-map", "[score_reference]", "-c:a", "pcm_f32le", str(path)]


def apply_master_leveling(ffmpeg, source_mp4, output_mp4, audio_cfg, has_music=True):
    """Apply clean static master LUFS trim + true-peak limiter without re-encoding video."""
    target_lufs = (audio_cfg or {}).get("master_lufs")
    if target_lufs is None:
        return False
    stats = measure_loudness(ffmpeg, source_mp4)
    measured = stats.get("integrated_lufs")
    if measured is None:
        return False
    # Avoid boosting whisper-quiet ambient-only scenes into audible noise floor hiss.
    if not has_music and measured < -30.0:
        return False
    delta = target_lufs - measured
    if abs(delta) < 0.5:
        return False
    delta = max(-12.0, min(12.0, delta))
    peak_db = float((audio_cfg or {}).get("true_peak_db", -1.0))
    limit = max(0.25, min(0.99, _db_to_linear(peak_db)))
    af = f"volume={delta:.3f}dB,alimiter=limit={limit:.6f}:attack=5:release=50:level=disabled"
    subprocess.run([
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", str(source_mp4), "-map", "0:v:0", "-map", "0:a:0",
        "-map_metadata", "-1", "-c:v", "copy",
        "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output_mp4),
    ], check=True)
    return True
