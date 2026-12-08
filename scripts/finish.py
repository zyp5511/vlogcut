"""Compose overlapping shots and automate a soundtrack on the final timeline."""
import math
import subprocess

TRANSITIONS = ("dissolve", "flash", "dip_black")


def number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number.")
    return value


def transition_filter(kind, frames, fps):
    end = (frames - 1) / fps
    if kind == "dissolve":
        weight = f"min(1,T/{end:.9f})" if frames > 1 else "0.5"
        return f"blend=all_expr='A*(1-({weight}))+B*({weight})':shortest=1"
    # In limited-range YUV, blend from the first shot to a solid frame and back to the second.
    mid = (frames // 2) / fps
    outgoing = f"lt(T,{mid:.9f})"
    amount = f"clip(if({outgoing},T/{mid:.9f},({end:.9f}-T)/{end - mid:.9f}),0,1)"
    source = f"if({outgoing},A,B)"
    luma = 235 if kind == "flash" else 16
    return "blend=" + ":".join(
        f"c{i}_expr='{source}*(1-({amount}))+{level}*({amount})'"
        for i, level in enumerate((luma, 128, 128))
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
        # At the two edges use the actual outgoing and incoming frames respectively.
        graph += [f"[v0][v1]{transition_filter(transition, frames, fps)}[v]",
                  f"[a0][a1]acrossfade=ns={round(frames*48000/fps)}:c1=tri:c2=tri[a]"]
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

    terms = [str(gain)]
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


def soundtrack_filters(music, audible, start=0):
    gain = number(music.get("gain_db", -16), "music.gain_db")
    fade_in = number(music.get("fade_in", 0), "music.fade_in")
    fade_out = number(music.get("fade_out", 0), "music.fade_out")
    if min(fade_in, fade_out) < 0:
        raise ValueError("Music fade durations must be nonnegative.")
    db = gain_envelope(music.get("levels", []), gain)
    first_sample = round(start * 48000)
    end_sample = first_sample + round(audible * 48000)
    filters = ["aresample=48000", "aformat=channel_layouts=stereo",
               f"atrim=start_sample={first_sample}:end_sample={end_sample}", "asetpts=PTS-STARTPTS",
               f"volume='pow(10,({db})/20)':eval=frame"]
    if fade_in:
        filters.append(f"afade=t=in:d={min(fade_in,audible):.9f}")
    if fade_out:
        length = min(fade_out, audible)
        filters.append(f"afade=t=out:st={audible-length:.9f}:d={length:.9f}")
    return filters


def soundtrack_options(music, source, duration, available):
    audible = min(duration, available) if available else duration
    filters = soundtrack_filters(music, audible)
    # Cut the mix on the exact sample instead of amix's final input-buffer boundary.
    graph = ("[1:a:0]" + ",".join(filters) + "[music];[0:a:0]apad[location];"
             "[location][music]amix=inputs=2:duration=longest:normalize=0,"
             f"atrim=end_sample={round(duration*48000)}[mix]")
    return ["-i", str(source), "-filter_complex", graph, "-map", "0:v:0", "-map", "[mix]"]


def cue_options(cues, paths, duration, available):
    inputs = []
    graph = ["[0:a:0]apad[location]"]
    labels = ["[location]"]
    for i, (cue, path, source_duration) in enumerate(zip(cues, paths, available), 1):
        at = number(cue["at"], "cue.at")
        start = number(cue.get("start", 0), "cue.start")
        length = number(cue["duration"], "cue.duration")
        if not 0 <= at < duration or start < 0 or length <= 0:
            raise ValueError(f"Music cue {i} has a start time or duration outside the allowed range.")
        audible = min(length, duration - at)
        if source_duration:
            audible = min(audible, source_duration - start)
        if round(audible * 48000) < 1:
            raise ValueError(f"Music cue {i} has no usable audio samples.")
        filters = soundtrack_filters(cue, audible, start)
        filters.append(f"adelay={round(at * 48000)}S:all=1")
        label = f"[cue{i}]"
        inputs += ["-i", str(path)]
        graph.append(f"[{i}:a:0]" + ",".join(filters) + label)
        labels.append(label)
    graph.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
                 f"atrim=end_sample={round(duration*48000)}[mix]")
    return [*inputs, "-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", "[mix]"]
