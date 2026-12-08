#!/usr/bin/env python3
"""Render a personal-vlog JSON cut list to an MP4 using local FFmpeg tools."""
import argparse
from fractions import Fraction
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from captions import caption_overlay
from finish import compose_parts, cue_options, number, soundtrack_options

STILLS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}


def tool(name):
    binary = os.environ.get(name.upper()) or shutil.which(name)
    if not binary:
        binary = Path.home() / ".cache/personal-vlog/bin" / name
    if not shutil.which(str(binary)):
        raise ValueError(f"Could not find {name}. Install FFmpeg or set {name.upper()}.")
    return str(binary)


def probe(binary, path):
    return json.loads(subprocess.check_output([
        binary, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
    ]))


def framing_filters(framing, canvas, frames):
    width, height, fps = canvas
    if framing is None:
        # Match the displayed aspect ratio after autorotation, including non-square pixels.
        return (f"scale=w='max(2,trunc(min({width},{height}*dar)/2)*2)':"
                f"h='max(2,trunc(min({height},{width}/dar)/2)*2)':out_range=tv,"
                f"setsar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")
    if not isinstance(framing, dict):
        raise ValueError("framing must be an object with x, y, and optional zoom.")
    x = number(framing.get("x", 0.5), "framing.x")
    y = number(framing.get("y", 0.5), "framing.y")
    zoom = framing.get("zoom", [1, 1])
    if not isinstance(zoom, list) or len(zoom) != 2:
        raise ValueError("framing.zoom must contain the opening and closing scales.")
    first, last = (number(z, "framing.zoom") for z in zoom)
    if not (0 <= x <= 1 and 0 <= y <= 1 and 1 <= first <= 10 and 1 <= last <= 10):
        raise ValueError("framing x and y must be between 0 and 1, and zoom between 1 and 10.")
    # Oversample the moving crop so subpixel changes do not visibly jump.
    moving = first != 1 or last != 1
    w, h = (2 * width, 2 * height) if moving else (width, height)
    fit = (f"scale=w='ceil(max({w},{h}*dar)/2)*2':"
           f"h='ceil(max({h},{w}/dar)/2)*2':flags=lanczos:out_range=tv,"
           f"setsar=1,crop={w}:{h}:(iw-ow)*{x}:(ih-oh)*{y}")
    if moving:
        progress = f"clip(on/{max(frames - 1, 1)},0,1)"
        ease = f"{progress}*{progress}*(3-2*{progress})"
        fit += (f",zoompan=z='{first}+({last - first})*{ease}':"
                f"x='(iw-iw/zoom)*{x}':y='(ih-ih/zoom)*{y}':d=1:s={width}x{height}:fps={fps}")
    return fit


def encode_shot(ffmpeg, ffprobe, source, shot, canvas, destination, font_path=None):
    width, height, fps = canvas
    if source.suffix.lower() in {".heic", ".heif"}:
        raise ValueError(f"Export {source.name} from HEIC/HEIF to SDR JPEG first.")
    metadata = probe(ffprobe, source)
    streams = metadata["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if video is None:
        raise ValueError(f"No picture stream found in {source.name}.")
    if (video.get("color_transfer") in {"smpte2084", "arib-std-b67"}
            or video.get("codec_tag_string") in {"dvh1", "dvhe"}
            or any("DOVI" in s.get("side_data_type", "") for s in video.get("side_data_list", []))):
        raise ValueError(f"Export a tone-mapped SDR copy of {source.name} first.")

    start = number(shot.get("start", 0), "start")
    duration = number(shot["duration"], "duration")
    if start < 0 or duration <= 0:
        raise ValueError(f"Use a nonnegative start and a positive duration for {source.name}.")
    if shot.get("audio", "keep") not in ("keep", "mute"):
        raise ValueError("audio must be keep or mute.")
    gain = number(shot.get("gain_db", 0), "gain_db")
    frames = round(duration * fps)
    if frames < 1:
        raise ValueError(f"The shot from {source.name} is shorter than one frame.")
    length = f"{frames / fps:.9f}"

    decode_start = None
    if source.suffix.lower() in STILLS:
        if start != 0:
            raise ValueError(f"Set start to 0 for the still image {source.name}.")
        input_args = ["-loop", "1", "-framerate", str(fps)]
    else:
        available = video.get("duration") or metadata["format"].get("duration")
        if not available or start + duration > float(available) + 0.001:
            raise ValueError(f"The range in {source.name} exceeds its available duration of {available}s.")
        if video["codec_name"] == "hevc":
            # Seeking into an open GOP can damage the first decoded pictures.
            # Decode from the beginning, then cut both tracks on the source clock.
            origin = float(metadata["format"].get("start_time", 0))
            video_start = float(video.get("start_time", origin)) - origin
            decode_start = start + video_start
            input_args = []
        else:
            input_args = ["-ss", str(start)]
    args = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
            *input_args, "-i", str(source)]
    audio_map = "0:a:0"
    if shot.get("audio") == "mute" or not any(s["codec_type"] == "audio" for s in streams):
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        audio_map = "1:a:0"
    fit = framing_filters(shot.get("framing"), canvas, frames)
    vf = (f"fps={fps},{fit},format=yuv420p,"
          f"tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},setpts=PTS-STARTPTS")
    af = f"aresample=48000:async=1:first_pts=0,volume={gain}dB,apad"
    if decode_start is not None:
        vf = f"trim=start={decode_start:.9f},setpts=PTS-STARTPTS," + vf
        if audio_map == "0:a:0":
            # Trim after first_pts/apad so a delayed or short audio track keeps its silence.
            af += f",atrim=start={decode_start:.9f},asetpts=PTS-STARTPTS"
    if "caption" in shot:
        overlay = destination.with_suffix(".png")
        first, end = caption_overlay(shot["caption"], font_path, canvas, duration, frames, overlay)
        overlay_input = 1 if audio_map == "0:a:0" else 2
        visible = f"gte(round(t*{fps}),{first})*lt(round(t*{fps}),{end})"
        graph = (f"[0:{video['index']}]{vf}[base];[base][{overlay_input}:v:0]"
                 f"overlay=enable='{visible}'[captioned]")
        args += ["-i", str(overlay), "-filter_complex", graph, "-map", "[captioned]"]
    else:
        args += ["-map", f"0:{video['index']}", "-vf", vf]
    args += ["-map", audio_map, "-map_metadata", "-1", "-af", af,
             "-t", length, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(destination)]
    subprocess.run(args, check=True)
    return frames


def composite_overlays(ffmpeg, ffprobe, movie, overlays, canvas, total_frames, output):
    """Add alpha movies on the final timeline and keep the encoded audio track."""
    width, height, fps = canvas
    args = [ffmpeg, "-nostdin", "-loglevel", "error", "-filter_complex_threads", "1", "-i", str(movie)]
    graph = [f"[0:v:0]settb=1/{fps},setpts=N[base0]"]
    for i, (item, path) in enumerate(overlays, 1):
        video = next((s for s in probe(ffprobe, path)["streams"] if s["codec_type"] == "video"), {})
        if (video.get("codec_name") != "prores" or not video.get("pix_fmt", "").startswith("yuva")
                or (video.get("width"), video.get("height")) != (width, height)
                or abs(float(Fraction(video["avg_frame_rate"])) - fps) > 0.001):
            raise ValueError(f"Use a transparent ProRes 4444 MOV with the export's dimensions and frame rate for {path.name}.")
        available = int(video["nb_frames"])
        at = number(item["at"], "overlays.at")
        start = number(item.get("start", 0), "overlays.start")
        offset, first = round(at * fps), round(start * fps)
        duration = number(item.get("duration", (available - first) / fps), "overlays.duration")
        frames = round(duration * fps)
        if (min(at, start) < 0 or frames < 1
                or first + frames > available or offset + frames > total_frames):
            raise ValueError(f"The overlay interval exceeds the source or export duration for {path.name}.")
        args += ["-i", str(path)]
        graph.append(f"[{i}:v:0]trim=start_frame={first}:end_frame={first + frames},"
                     f"settb=1/{fps},setpts=N+{offset}[layer{i}]")
        # Gate the repeated tail on the planned frame range, including its last frame.
        graph.append(f"[base{i-1}][layer{i}]overlay="
                     f"enable='between(round(t*{fps}),{offset},{offset + frames - 1})'[base{i}]")
    subprocess.run([*args, "-filter_complex", ";".join(graph), "-map", f"[base{len(overlays)}]",
                    "-map", "0:a:0", "-map_metadata", "-1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-preset", "veryfast", "-crf", "17", "-c:a", "copy", "-movflags", "+faststart",
                    str(output)], check=True)


def render(plan_file, output):
    if output.suffix.lower() != ".mp4" or output.is_symlink():
        raise ValueError("The output must be a regular .mp4 path.")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    width, height = plan["width"], plan["height"]
    if any(type(value) is not int or value < 2 or value % 2 for value in (width, height)):
        raise ValueError("width and height must be positive even integers.")
    fps = number(plan["fps"], "fps")
    if fps <= 0 or not isinstance(plan["shots"], list) or not plan["shots"]:
        raise ValueError("Use a positive fps and a nonempty shots array.")
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    sources = [(plan_file.parent / shot["source"]).resolve(strict=True) for shot in plan["shots"]]
    music = plan.get("music")
    entries = [] if music is None else [music]
    if music is not None and "cues" in music:
        if "source" in music or not isinstance(music["cues"], list):
            raise ValueError("Use an array for music.cues and omit music.source when using it.")
        if "levels" in music:
            raise ValueError("With music.cues, set levels on the relevant cue and time the windows from its start.")
        entries = music["cues"]
    music_paths = [(plan_file.parent / item["source"]).resolve(strict=True) for item in entries]
    overlays = plan.get("overlays", [])
    if not isinstance(overlays, list) or any(not isinstance(item, dict) for item in overlays):
        raise ValueError("overlays must be an array of objects.")
    overlay_paths = [(plan_file.parent / item["source"]).resolve(strict=True) for item in overlays]
    for path in [plan_file, *sources, *music_paths, *overlay_paths]:
        if output.exists() and output.samefile(path):
            raise ValueError(f"The output path conflicts with the input {path}.")

    output.parent.mkdir(parents=True, exist_ok=True)
    font_path = plan_file.parent / plan["font"] if plan.get("font") else None
    with tempfile.TemporaryDirectory(prefix=".vlog-", dir=output.parent) as tmp:
        work = Path(tmp)
        parts = []
        frame_counts = []
        for i, (shot, source) in enumerate(zip(plan["shots"], sources)):
            part = work / f"shot-{i:05}.mov"
            frame_counts.append(encode_shot(ffmpeg, ffprobe, source, shot, (width, height, fps),
                                            part, font_path))
            parts.append(part)
        parts, total_frames = compose_parts(ffmpeg, work, parts, frame_counts, plan["shots"], fps)
        files = [f"file '{part.name}'" for part in parts]
        manifest = work / "parts.ffconcat"
        manifest.write_text("\n".join(files) + "\n", encoding="utf-8")
        staged = work / "preview.mp4"
        base = work / "base.mp4" if overlays else staged
        tracks = ["-map", "0:v:0", "-map", "0:a:0"]
        durations = {}
        for path in dict.fromkeys(music_paths):
            info = probe(ffprobe, path)
            audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
            if audio is None:
                raise ValueError(f"The music file {path.name} has no audio track.")
            durations[path] = float(audio.get("duration") or info["format"].get("duration") or 0)
        if music_paths:
            if "cues" in music:
                tracks = cue_options(entries, music_paths, total_frames / fps,
                                     [durations[path] for path in music_paths])
            else:
                path = music_paths[0]
                tracks = soundtrack_options(music, path, total_frames / fps, durations[path])
        subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "concat",
                        "-i", str(manifest), *tracks, "-map_metadata", "-1",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                        str(base)], check=True)
        if overlays:
            composite_overlays(ffmpeg, ffprobe, base, list(zip(overlays, overlay_paths)),
                               (width, height, fps), total_frames, staged)
        streams = probe(ffprobe, staged)["streams"]
        video, audio = streams
        if (video.get("codec_name") != "h264" or audio.get("codec_name") != "aac"
                or (video["width"], video["height"]) != (width, height)
                or audio.get("sample_rate") != "48000" or audio.get("channels") != 2
                or int(video.get("nb_frames", 0)) != total_frames
                or any(abs(float(s["duration"]) - total_frames / fps) > max(1/fps, 0.04)
                       for s in streams)):
            raise ValueError("The rendered streams, frame count, or duration differ from the cut plan.")
        os.replace(staged, output)
    print(f"{output}  ({total_frames} frames, {total_frames/fps:.2f}s)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        render(args.plan.resolve(strict=True), args.output.absolute())
    except (OSError, KeyError, ValueError, TypeError, ZeroDivisionError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Rendering failed. {exc}\n")
