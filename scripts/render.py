#!/usr/bin/env python3
"""Render a personal-vlog JSON cut list to an MP4 using local FFmpeg tools."""
import argparse
from fractions import Fraction
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from captions import caption_overlay, parse_srt, render_card_overlay, render_insert_overlay
from finish import (
    apply_master_leveling, compose_parts, cue_options, infer_cue_role,
    number, soundtrack_options, stem_output, transition_overlaps,
)
from styles import (
    denoise_filter_expr, grade_filters, normalize_denoise,
    resolve_matte, resolve_style,
)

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


def is_hdr_video(video):
    return (
        video.get("color_transfer") in {"smpte2084", "arib-std-b67"}
        or video.get("codec_tag_string") in {"dvh1", "dvhe"}
        or any("DOVI" in s.get("side_data_type", "") for s in video.get("side_data_list", []))
    )


def atempo_chain(speed):
    """Build chained FFmpeg atempo filters for speeds in [0.25, 8.0]."""
    factors = []
    rem = float(speed)
    while rem < 0.5:
        factors.append(0.5)
        rem /= 0.5
    while rem > 2.0:
        factors.append(2.0)
        rem /= 2.0
    if abs(rem - 1.0) > 1e-4:
        factors.append(rem)
    return [f"atempo={f:.6f}" for f in factors]


def _crop_chain(framing, target_w, target_h, fps, frames):
    if not isinstance(framing, dict):
        raise ValueError("framing must be an object with x, y, and optional to/zoom.")
    x0 = number(framing.get("x", 0.5), "framing.x")
    y0 = number(framing.get("y", 0.5), "framing.y")
    to = framing.get("to")
    if to is not None:
        if not isinstance(to, list) or len(to) != 2:
            raise ValueError("framing.to must be a [x, y] pair between 0 and 1.")
        x1, y1 = (number(v, "framing.to") for v in to)
    else:
        x1, y1 = x0, y0
    zoom = framing.get("zoom", [1, 1])
    if not isinstance(zoom, list) or len(zoom) != 2:
        raise ValueError("framing.zoom must contain the opening and closing scales.")
    first, last = (number(z, "framing.zoom") for z in zoom)
    if not (0 <= x0 <= 1 and 0 <= y0 <= 1 and 0 <= x1 <= 1 and 0 <= y1 <= 1
            and 1 <= first <= 10 and 1 <= last <= 10):
        raise ValueError("framing coordinates must be in [0, 1], and zoom in [1, 10].")

    panning = abs(x1 - x0) > 1e-4 or abs(y1 - y0) > 1e-4
    zooming = abs(first - 1.0) > 1e-4 or abs(last - 1.0) > 1e-4
    oversample = panning or zooming
    w, h = (2 * target_w, 2 * target_h) if oversample else (target_w, target_h)

    scale = (f"scale=w='ceil(max({w},{h}*dar)/2)*2':"
             f"h='ceil(max({h},{w}/dar)/2)*2':flags=lanczos:out_range=tv,setsar=1")
    denom = max(frames - 1, 1)
    if panning:
        prog_n = f"clip(n/{denom},0,1)"
        ease_n = f"({prog_n})*({prog_n})*(3-2*({prog_n}))"
        fx_n = f"({x0:.6f}+({x1 - x0:.6f})*{ease_n})"
        fy_n = f"({y0:.6f}+({y1 - y0:.6f})*{ease_n})"
        crop = f"crop={w}:{h}:x='(iw-ow)*{fx_n}':y='(ih-oh)*{fy_n}'"
    else:
        crop = f"crop={w}:{h}:(iw-ow)*{x0:.6f}:(ih-oh)*{y0:.6f}"

    fit = f"{scale},{crop}"
    if zooming:
        prog_on = f"clip(on/{denom},0,1)"
        ease_on = f"({prog_on})*({prog_on})*(3-2*({prog_on}))"
        fx_on = f"({x0:.6f}+({x1 - x0:.6f})*{ease_on})" if panning else f"{x0:.6f}"
        fy_on = f"({y0:.6f}+({y1 - y0:.6f})*{ease_on})" if panning else f"{y0:.6f}"
        fit += (f",zoompan=z='{first:.6f}+({last - first:.6f})*{ease_on}':"
                f"x='(iw-iw/zoom)*{fx_on}':y='(ih-ih/zoom)*{fy_on}':"
                f"d=1:s={target_w}x{target_h}:fps={fps}")
    elif panning:
        fit += f",scale={target_w}:{target_h}:flags=lanczos"
    return fit


def has_ffmpeg_filter(ffmpeg, name):
    out = subprocess.run([ffmpeg, "-hide_banner", "-filters"], check=True,
                         capture_output=True, text=True).stdout
    return f" {name} " in out


DESHAKE = ["deshake=rx=16:ry=16:edge=mirror:blocksize=8", "crop=iw/1.04:ih/1.04"]


def stabilize_filters(ffmpeg, source, shot, decode_start, length, work):
    """Build video stabilization filters (vidstab two-pass if installed, else deshake)."""
    spec = shot.get("stabilize")
    if not spec:
        return []
    if spec is not True and not isinstance(spec, dict):
        raise ValueError("shot.stabilize must be true or an object.")
    cfg = {} if spec is True else spec
    smoothing = int(cfg.get("smoothing", 10))
    if has_ffmpeg_filter(ffmpeg, "vidstabdetect") and has_ffmpeg_filter(ffmpeg, "vidstabtransform"):
        trf = work / f"stab-{source.stem}.trf"
        in_args = [] if decode_start is not None else ["-ss", str(shot.get("start", 0))]
        pre = f"trim=start={decode_start:.9f},setpts=PTS-STARTPTS," if decode_start is not None else ""
        subprocess.run([
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            *in_args, "-i", str(source), "-t", length,
            "-vf", f"{pre}vidstabdetect=shakiness=5:accuracy=10:result='{trf}'",
            "-f", "null", "-",
        ], check=True)
        return [f"vidstabtransform=input='{trf}':smoothing={smoothing}:optzoom=1:interpol=bicubic"]
    return DESHAKE


def video_filtergraph(video_in, framing, matte_spec, grade_spec, canvas, frames,
                      decode_start=None, speed=1.0, stab_chain=None):
    """Build a filter_complex graph that outputs [base] at the delivery canvas and frame count."""
    width, height, fps = canvas
    matte = resolve_matte(matte_spec)
    grade_chain = grade_filters(grade_spec)
    grade_suffix = ("," + ",".join(grade_chain)) if grade_chain else ""

    pre = []
    if decode_start is not None:
        pre.append(f"trim=start={decode_start:.9f}")
    if abs(speed - 1.0) > 1e-4:
        pre.append(f"setpts=(PTS-STARTPTS)/{speed:.6f}")
    elif decode_start is not None:
        pre.append("setpts=PTS-STARTPTS")
    pre.append(f"fps={fps}")
    if stab_chain:
        pre.extend(stab_chain)
    pre_str = ",".join(pre)
    tail = f"format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},setpts=PTS-STARTPTS"

    if framing is not None:
        inset = bool(framing.get("inset", False))
        if inset and matte["type"] == "frame" and matte["margin"] > 0:
            pad_px = max(0, round(min(width, height) * matte["margin"] / 2) * 2)
            tw, th = max(2, width - 2 * pad_px), max(2, height - 2 * pad_px)
            color_hex = "0x" + matte["color"][1:]
            crop = _crop_chain(framing, tw, th, fps, frames)
            pad = f",pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={color_hex}"
        else:
            crop = _crop_chain(framing, width, height, fps, frames)
            pad = ""
        return f"[{video_in}]{pre_str},{crop}{grade_suffix}{pad},{tail}[base]"

    if matte["type"] == "blur":
        radius, dim, sat = matte["radius"], matte["dim"], matte["saturation"]
        return (
            f"[{video_in}]{pre_str},split=2[v_bg_in][v_fg_in];"
            f"[v_bg_in]scale=w='ceil(max({width},{height}*dar)/2)*2':"
            f"h='ceil(max({height},{width}/dar)/2)*2':flags=lanczos:out_range=tv,"
            f"setsar=1,crop={width}:{height}:(iw-ow)/2:(ih-oh)/2,"
            f"gblur=sigma={radius:.2f}:steps=2,eq=brightness={dim:.3f}:saturation={sat:.3f}[v_bg];"
            f"[v_fg_in]scale=w='max(2,trunc(min({width},{height}*dar)/2)*2)':"
            f"h='max(2,trunc(min({height},{width}/dar)/2)*2)':flags=lanczos:out_range=tv,"
            f"setsar=1{grade_suffix}[v_fg];"
            f"[v_bg][v_fg]overlay=(W-w)/2:(H-h)/2,{tail}[base]"
        )

    pad_px = max(0, round(min(width, height) * matte["margin"] / 2) * 2)
    inner_w, inner_h = max(2, width - 2 * pad_px), max(2, height - 2 * pad_px)
    color_hex = "0x" + matte["color"][1:]
    fit = (f"scale=w='max(2,trunc(min({inner_w},{inner_h}*dar)/2)*2)':"
           f"h='max(2,trunc(min({inner_h},{inner_w}/dar)/2)*2)':flags=lanczos:out_range=tv,"
           f"setsar=1{grade_suffix},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={color_hex}")
    return f"[{video_in}]{pre_str},{fit},{tail}[base]"


def _validate_media_input(ffprobe, source, start, required_duration):
    if source.suffix.lower() in {".heic", ".heif"}:
        raise ValueError(f"Export {source.name} from HEIC/HEIF to SDR JPEG first (see scripts/prepare.py).")
    metadata = probe(ffprobe, source)
    streams = metadata["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if video is None:
        raise ValueError(f"No picture stream found in {source.name}.")
    if is_hdr_video(video):
        raise ValueError(f"Export a tone-mapped SDR copy of {source.name} first (see scripts/prepare.py).")
    is_still = source.suffix.lower() in STILLS
    decode_start = None
    if is_still:
        if start != 0:
            raise ValueError(f"Set start to 0 for the still image {source.name}.")
        input_args = ["-loop", "1"]
    else:
        available = video.get("duration") or metadata["format"].get("duration")
        if not available or start + required_duration > float(available) + 0.005:
            raise ValueError(f"The range in {source.name} exceeds its available duration of {available}s.")
        if video["codec_name"] == "hevc":
            origin = float(metadata["format"].get("start_time", 0))
            video_start = float(video.get("start_time", origin)) - origin
            decode_start = start + video_start
            input_args = []
        else:
            input_args = ["-ss", str(start)]
    return streams, video, is_still, input_args, decode_start


def encode_collage(ffmpeg, ffprobe, plan_dir, shot, canvas, destination, font_path, style_defaults):
    """Render a 2- or 3-panel diptych/triptych collage shot inside the active matte."""
    width, height, fps = canvas
    collage = shot["collage"]
    if not isinstance(collage, dict) or not isinstance(collage.get("sources"), list):
        raise ValueError("collage must be an object with a sources array.")
    items = collage["sources"]
    if len(items) not in (2, 3):
        raise ValueError("collage.sources must contain 2 or 3 items.")
    layout = collage.get("layout")
    if layout is None:
        layout = "stacked" if height > width else "side-by-side"
    if layout not in ("side-by-side", "stacked"):
        raise ValueError("collage.layout must be side-by-side or stacked.")
    duration = number(shot["duration"], "duration")
    if duration <= 0:
        raise ValueError("collage shot duration must be positive.")
    frames = round(duration * fps)
    if frames < 1:
        raise ValueError("collage shot is shorter than one frame.")
    length = f"{frames / fps:.9f}"

    matte = resolve_matte(shot.get("matte", style_defaults["matte"]))
    bg_hex = matte["color"] if matte["type"] in ("solid", "frame") else "#141413"
    margin_ratio = matte["margin"] if matte["type"] == "frame" and matte["margin"] > 0 else 0.045
    gap_ratio = number(collage.get("gap", 0.022), "collage.gap")
    if not (0.0 <= gap_ratio <= 0.12):
        raise ValueError("collage.gap must be between 0 and 0.12.")

    short = min(width, height)
    pad_px = max(0, round(short * margin_ratio / 2) * 2)
    gap_px = max(0, round(short * gap_ratio / 2) * 2)
    inner_w = max(4, width - 2 * pad_px)
    inner_h = max(4, height - 2 * pad_px)
    n = len(items)
    if layout == "side-by-side":
        cell_w = max(2, ((inner_w - gap_px * (n - 1)) // n // 2) * 2)
        cell_h = max(2, (inner_h // 2) * 2)
        total_w = cell_w * n + gap_px * (n - 1)
        ox, oy = (width - total_w) // 2, (height - cell_h) // 2
        positions = [(ox + i * (cell_w + gap_px), oy) for i in range(n)]
    else:
        cell_w = max(2, (inner_w // 2) * 2)
        cell_h = max(2, ((inner_h - gap_px * (n - 1)) // n // 2) * 2)
        total_h = cell_h * n + gap_px * (n - 1)
        ox, oy = (width - cell_w) // 2, (height - total_h) // 2
        positions = [(ox, oy + i * (cell_h + gap_px)) for i in range(n)]

    args = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"color=c=0x{bg_hex[1:]}:s={width}x{height}:r={fps}:d={length}",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    graph_parts = []
    prev = "0:v:0"
    default_grade = shot.get("grade", style_defaults["grade"])

    for idx, item in enumerate(items):
        if isinstance(item, str):
            item = {"source": item}
        if not isinstance(item, dict) or not isinstance(item.get("source"), str):
            raise ValueError("Each collage source must be a path string or object with 'source'.")
        src_path = (plan_dir / item["source"]).resolve(strict=True)
        p_start = number(item.get("start", 0), "collage.start")
        _, video, is_still, in_args, dec_start = _validate_media_input(ffprobe, src_path, p_start, duration)
        if is_still:
            in_args = [*in_args, "-framerate", str(fps)]
        args += [*in_args, "-i", str(src_path)]
        in_idx = idx + 2
        framing = item.get("framing") or {"x": 0.5, "y": 0.5}
        crop = _crop_chain(framing, cell_w, cell_h, fps, frames)
        gchain = grade_filters(item.get("grade", default_grade))
        gsuf = ("," + ",".join(gchain)) if gchain else ""
        pre = f"trim=start={dec_start:.9f},setpts=PTS-STARTPTS," if dec_start is not None else ""
        graph_parts.append(f"[{in_idx}:{video['index']}]{pre}fps={fps},{crop}{gsuf}[cell{idx}]")
        px, py = positions[idx]
        nxt = f"comp{idx}"
        graph_parts.append(f"[{prev}][cell{idx}]overlay={px}:{py}:shortest=1[{nxt}]")
        prev = nxt

    tail = f"format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},setpts=PTS-STARTPTS"
    graph_parts.append(f"[{prev}]{tail}[base]")
    video_map = "[base]"

    if "caption" in shot:
        overlay = destination.with_suffix(".png")
        first, end, fade = caption_overlay(
            shot["caption"], font_path, canvas, duration, frames, overlay,
            defaults=style_defaults.get("caption_style"), inset_px=pad_px,
        )
        cap_idx = 2 + n
        visible = f"gte(round(t*{fps}),{first})*lt(round(t*{fps}),{end})"
        if fade > 0:
            t_start, t_end = first / fps, end / fps
            t_out = max(t_start, t_end - fade)
            args += ["-loop", "1", "-framerate", str(fps), "-t", length, "-i", str(overlay)]
            graph_parts.append(
                f"[{cap_idx}:v:0]format=rgba,"
                f"fade=t=in:st={t_start:.6f}:d={fade:.6f}:alpha=1,"
                f"fade=t=out:st={t_out:.6f}:d={fade:.6f}:alpha=1[cap]"
            )
            graph_parts.append(f"[base][cap]overlay=enable='{visible}':shortest=1[captioned]")
        else:
            args += ["-i", str(overlay)]
            graph_parts.append(f"[base][{cap_idx}:v:0]overlay=enable='{visible}'[captioned]")
        video_map = "[captioned]"

    args += ["-filter_complex", ";".join(graph_parts), "-map", video_map, "-map", "1:a:0",
             "-map_metadata", "-1", "-t", length, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(destination)]
    subprocess.run(args, check=True)
    return frames


def encode_card(ffmpeg, shot, canvas, destination, font_path, style_name):
    """Render a minimalist typography chapter/ending card with smooth text fade."""
    width, height, fps = canvas
    duration = number(shot["duration"], "duration")
    if duration <= 0:
        raise ValueError("card shot duration must be positive.")
    frames = round(duration * fps)
    if frames < 1:
        raise ValueError("card shot is shorter than one frame.")
    length = f"{frames / fps:.9f}"
    overlay = destination.with_suffix(".png")
    bg_hex, fade = render_card_overlay(shot["card"], style_name, font_path, canvas, overlay)
    fade = min(fade, (frames / fps) / 2.5)
    args = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=0x{bg_hex[1:]}:s={width}x{height}:r={fps}:d={length}",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-loop", "1", "-framerate", str(fps), "-t", length, "-i", str(overlay),
    ]
    if fade > 0:
        t_out = max(0.0, frames / fps - fade)
        graph = (
            f"[2:v:0]format=rgba,fade=t=in:st=0:d={fade:.6f}:alpha=1,"
            f"fade=t=out:st={t_out:.6f}:d={fade:.6f}:alpha=1[txt];"
            f"[0:v:0][txt]overlay=0:0:shortest=1,format=yuv420p,"
            f"trim=end_frame={frames},setpts=PTS-STARTPTS[base]"
        )
    else:
        graph = (
            f"[0:v:0][2:v:0]overlay=0:0:shortest=1,format=yuv420p,"
            f"trim=end_frame={frames},setpts=PTS-STARTPTS[base]"
        )
    args += ["-filter_complex", graph, "-map", "[base]", "-map", "1:a:0",
             "-map_metadata", "-1", "-t", length, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(destination)]
    subprocess.run(args, check=True)
    return frames


def encode_shot(ffmpeg, ffprobe, source, shot, canvas, destination, font_path=None,
                style_defaults=None, edge_fades=(0.0, 0.0), edge_fade_curves=("qsin", "qsin"),
                plan_dir=None, style_name=None):
    width, height, fps = canvas
    defaults = style_defaults or {
        "matte": "black",
        "grade": "none",
        "caption_style": {"style": "box", "position": "bottom-left", "fade": 0.0},
    }
    start = number(shot.get("start", 0), "start")
    duration = number(shot["duration"], "duration")
    speed = number(shot.get("speed", 1.0), "speed")
    if start < 0 or duration <= 0:
        raise ValueError(f"Use a nonnegative start and a positive duration for {source.name}.")
    if not (0.25 <= speed <= 8.0):
        raise ValueError("shot.speed must be between 0.25 and 8.0.")
    if shot.get("audio", "keep") not in ("keep", "mute"):
        raise ValueError("audio must be keep or mute.")
    gain = number(shot.get("gain_db", 0), "gain_db")
    frames = round(duration * fps)
    if frames < 1:
        raise ValueError(f"The shot from {source.name} is shorter than one frame.")
    length = f"{frames / fps:.9f}"

    streams, video, is_still, input_args, decode_start = _validate_media_input(
        ffprobe, source, start, duration * speed
    )
    if is_still:
        if abs(speed - 1.0) > 1e-4:
            raise ValueError(f"Do not set speed on still image {source.name}.")
        input_args = [*input_args, "-framerate", str(fps)]

    args = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
            *input_args, "-i", str(source)]
    audio_map = "0:a:0"
    if shot.get("audio") == "mute" or not any(s["codec_type"] == "audio" for s in streams):
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        audio_map = "1:a:0"

    af_parts = [f"aresample=48000:async=1:first_pts=0", f"volume={gain}dB"]
    if decode_start is not None and audio_map == "0:a:0":
        af_parts += ["apad", f"atrim=start={decode_start:.9f}", "asetpts=PTS-STARTPTS"]
    if audio_map == "0:a:0" and abs(speed - 1.0) > 1e-4:
        af_parts += atempo_chain(speed)
    af_parts.append("apad")

    audio_cfg = defaults.get("audio") or {}
    hp_hz = shot.get("highpass_hz", audio_cfg.get("location_highpass_hz", 0.0))
    if hp_hz is not None:
        hp_hz = number(hp_hz, "highpass_hz")
        if hp_hz != 0 and not (20.0 <= hp_hz <= 250.0):
            raise ValueError("highpass_hz must be 0 or between 20 and 250 Hz.")
    else:
        hp_hz = 0.0
    dn_mode = normalize_denoise(
        shot.get("denoise", audio_cfg.get("location_denoise", False)),
        "shot.denoise",
    )
    dn_expr = denoise_filter_expr(dn_mode)

    fade_in_edge, fade_out_edge = edge_fades
    fade_in_curve, fade_out_curve = edge_fade_curves
    if audio_map == "0:a:0":
        if hp_hz > 0:
            af_parts.append(f"highpass=f={hp_hz:.1f}")
        if dn_expr and has_ffmpeg_filter(ffmpeg, "afftdn"):
            af_parts.append(dn_expr)
        shot_len = frames / fps
        if fade_in_edge > 0:
            d = min(fade_in_edge, shot_len / 4)
            af_parts.append(f"afade=t=in:d={d:.6f}:curve={fade_in_curve}")
        if fade_out_edge > 0:
            d = min(fade_out_edge, shot_len / 4)
            af_parts.append(f"afade=t=out:st={max(0.0, shot_len - d):.6f}:d={d:.6f}:curve={fade_out_curve}")
    af = ",".join(af_parts)

    matte_spec = shot.get("matte", defaults["matte"])
    grade_spec = shot.get("grade", defaults["grade"])
    resolved_matte = resolve_matte(matte_spec)
    framing = shot.get("framing")
    inset_px = 0
    if resolved_matte["type"] == "frame" and resolved_matte["margin"] > 0:
        if framing is None or bool(framing.get("inset", False)):
            inset_px = max(0, round(min(width, height) * resolved_matte["margin"] / 2) * 2)
    stab_chain = []
    if shot.get("stabilize"):
        if is_still:
            raise ValueError(f"Do not set stabilize on still image {source.name}.")
        stab_chain = stabilize_filters(ffmpeg, source, shot, decode_start, length, destination.parent)
    graph = video_filtergraph(
        f"0:{video['index']}", framing, matte_spec, grade_spec,
        canvas, frames, decode_start, speed=speed, stab_chain=stab_chain,
    )
    video_map = "[base]"
    next_input = 1 if audio_map == "0:a:0" else 2
    if "insert" in shot:
        ins = shot["insert"]
        ins_base = plan_dir if plan_dir is not None else source.parent
        ins_src = (ins_base / ins["source"]).resolve(strict=True)
        ins_png = destination.with_name(destination.stem + "-insert.png")
        i_first, i_end, i_fade = render_insert_overlay(
            ins, ins_src, style_name, font_path, canvas, duration, frames, ins_png,
        )
        i_visible = f"gte(round(t*{fps}),{i_first})*lt(round(t*{fps}),{i_end})"
        if i_fade > 0:
            it_start, it_end = i_first / fps, i_end / fps
            it_out = max(it_start, it_end - i_fade)
            args += ["-loop", "1", "-framerate", str(fps), "-t", length, "-i", str(ins_png)]
            graph += (
                f";[{next_input}:v:0]format=rgba,"
                f"fade=t=in:st={it_start:.6f}:d={i_fade:.6f}:alpha=1,"
                f"fade=t=out:st={it_out:.6f}:d={i_fade:.6f}:alpha=1[ins];"
                f"{video_map}[ins]overlay=enable='{i_visible}':shortest=1[inserted]"
            )
        else:
            args += ["-i", str(ins_png)]
            graph += f";{video_map}[{next_input}:v:0]overlay=enable='{i_visible}'[inserted]"
        video_map = "[inserted]"
        next_input += 1
    if "caption" in shot:
        overlay = destination.with_suffix(".png")
        first, end, fade = caption_overlay(
            shot["caption"], font_path, canvas, duration, frames, overlay,
            defaults=defaults.get("caption_style"), inset_px=inset_px,
        )
        visible = f"gte(round(t*{fps}),{first})*lt(round(t*{fps}),{end})"
        if fade > 0:
            t_start, t_end = first / fps, end / fps
            t_out = max(t_start, t_end - fade)
            args += ["-loop", "1", "-framerate", str(fps), "-t", length, "-i", str(overlay)]
            graph += (
                f";[{next_input}:v:0]format=rgba,"
                f"fade=t=in:st={t_start:.6f}:d={fade:.6f}:alpha=1,"
                f"fade=t=out:st={t_out:.6f}:d={fade:.6f}:alpha=1[cap];"
                f"{video_map}[cap]overlay=enable='{visible}':shortest=1[captioned]"
            )
        else:
            args += ["-i", str(overlay)]
            graph += f";{video_map}[{next_input}:v:0]overlay=enable='{visible}'[captioned]"
        video_map = "[captioned]"

    args += ["-filter_complex", graph, "-map", video_map, "-map", audio_map,
             "-map_metadata", "-1", "-af", af,
             "-t", length, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(destination)]
    if not stab_chain or not stab_chain[0].startswith("vidstabtransform="):
        subprocess.run(args, check=True)
        return frames

    # Some FFmpeg builds write a motion file that their second pass cannot parse.
    # Retry only that failure, once, keeping the timing, captions and audio graph.
    result = subprocess.run(args, stderr=subprocess.PIPE)
    if result.returncode:
        if (b"Cannot parse localmotion" not in result.stderr
                and b"error while preprocessing transforms" not in result.stderr):
            sys.stderr.write(result.stderr.decode(errors="replace"))
            result.check_returncode()
        print("Unreadable vidstab data. Retrying this shot with deshake.", file=sys.stderr)
        destination.unlink(missing_ok=True)
        args[args.index("-filter_complex") + 1] = graph.replace(stab_chain[0], ",".join(DESHAKE), 1)
        subprocess.run(args, check=True)
    return frames


def load_subtitles(spec, plan_dir, total_seconds):
    """Normalize top-level plan['subtitles'] (SRT path, list of cues, or config dict)."""
    if spec is None:
        return [], {}
    sub_defaults = {"style": "subtitle", "role": "dialogue", "position": "bottom-center", "fade": 0.16}
    if isinstance(spec, str):
        raw_cues = parse_srt((plan_dir / spec).resolve(strict=True))
    elif isinstance(spec, list):
        raw_cues = spec
    elif isinstance(spec, dict):
        for k, v in spec.items():
            if k not in ("source", "cues"):
                sub_defaults[k] = v
        if "source" in spec:
            raw_cues = parse_srt((plan_dir / spec["source"]).resolve(strict=True))
        elif isinstance(spec.get("cues"), list):
            raw_cues = spec["cues"]
        else:
            raise ValueError("subtitles object must contain 'source' (.srt) or 'cues' array.")
    else:
        raise ValueError("subtitles must be an .srt path, an array of cue objects, or a config object.")

    cues = []
    for cue in raw_cues:
        if not isinstance(cue, dict) or not isinstance(cue.get("text"), str) or not cue["text"].strip():
            raise ValueError("Each subtitle cue must be an object with nonempty 'text'.")
        start = number(cue.get("start", cue.get("at", 0)), "subtitle.start")
        if "end" in cue:
            end = number(cue["end"], "subtitle.end")
        elif "duration" in cue:
            end = start + number(cue["duration"], "subtitle.duration")
        else:
            raise ValueError("Each subtitle cue must specify 'end' or 'duration'.")
        start = max(0.0, start)
        end = min(total_seconds, end)
        if end > start + 0.02:
            cues.append({**cue, "start": start, "end": end})
    return cues, sub_defaults


def composite_subtitles(ffmpeg, movie, cues, sub_defaults, font_path, canvas, total_frames, work, output):
    """Composite timeline-spanning subtitle cues in fast bounded-window batches."""
    width, height, fps = canvas
    current = movie
    batch_size = 20
    for b_idx in range(0, len(cues), batch_size):
        batch = cues[b_idx:b_idx + batch_size]
        is_last = (b_idx + batch_size >= len(cues))
        dest = output if is_last else work / f"sub-batch-{b_idx}.mp4"
        args = [ffmpeg, "-nostdin", "-loglevel", "error", "-filter_complex_threads", "1", "-i", str(current)]
        graph = ["[0:v:0]setpts=PTS-STARTPTS[base0]"]
        for i, cue in enumerate(batch, 1):
            dur = cue["end"] - cue["start"]
            png = work / f"sub-{b_idx + i:04d}.png"
            cap = {k: v for k, v in cue.items() if k not in ("start", "end")}
            cap["at"] = 0.0
            cap["duration"] = dur
            _, _, fade = caption_overlay(
                cap, font_path, canvas, dur, max(1, round(dur * fps)), png,
                defaults=sub_defaults,
            )
            args += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.6f}", "-i", str(png)]
            start_s = cue["start"]
            end_s = cue["end"]
            fade = min(fade, dur / 2.5)
            if fade > 0:
                t_out = max(0.0, dur - fade)
                sub_chain = (
                    f"[{i}:v:0]format=rgba,fade=t=in:st=0:d={fade:.6f}:alpha=1,"
                    f"fade=t=out:st={t_out:.6f}:d={fade:.6f}:alpha=1,"
                    f"setpts=PTS+{start_s:.6f}/TB[sub{i}]"
                )
            else:
                sub_chain = f"[{i}:v:0]format=rgba,setpts=PTS+{start_s:.6f}/TB[sub{i}]"
            graph.append(sub_chain)
            graph.append(
                f"[base{i-1}][sub{i}]overlay=enable='between(t,{start_s:.6f},{end_s:.6f})':eof_action=pass[base{i}]"
            )
        subprocess.run([
            *args, "-filter_complex", ";".join(graph), "-map", f"[base{len(batch)}]",
            "-map", "0:a:0", "-map_metadata", "-1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-preset", "veryfast", "-crf", "17", "-c:a", "copy", "-movflags", "+faststart",
            str(dest),
        ], check=True)
        current = dest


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


def build_declarative_audio_cues(shots, shot_sources, shot_audio_info, frame_counts,
                                 overlaps, fps, audio_cfg, has_afftdn):
    """Synthesize J-cut (audio_in), L-cut (audio_out), and room_tone_tail cues."""
    seam = 0.012
    total_frames = sum(frame_counts) - sum(overlaps)
    total_sec = total_frames / fps
    room_tone_tail = number(audio_cfg.get("room_tone_tail", 0.0) or 0.0, "audio.room_tone_tail")

    tl_ranges = []
    cursor = 0
    for frames, ov in zip(frame_counts, overlaps):
        start_f = cursor - ov
        end_f = start_f + frames
        tl_ranges.append((start_f / fps, end_f / fps))
        cursor = end_f

    cues = []
    paths = []
    seam_in = [0.0] * len(shots)
    seam_out = [0.0] * len(shots)

    for i, (shot, src, ainfo, (tl_start, tl_end)) in enumerate(
        zip(shots, shot_sources, shot_audio_info, tl_ranges)
    ):
        a_in = shot.get("audio_in")
        a_out = shot.get("audio_out")
        if a_in is not None:
            a_in = number(a_in, "shot.audio_in")
            if not (-10.0 <= a_in <= 0.0):
                raise ValueError("shot.audio_in must be between -10.0 and 0.0 seconds (negative for J-cut).")
        else:
            a_in = 0.0
        if a_out is not None:
            a_out = number(a_out, "shot.audio_out")
            if not (0.0 <= a_out <= 10.0):
                raise ValueError("shot.audio_out must be between 0.0 and 10.0 seconds (positive for L-cut).")
        else:
            a_out = 0.0

        is_audible = bool(ainfo["audible"])
        if (a_in < 0 or a_out > 0) and not is_audible:
            raise ValueError(f"Shot {i + 1} sets audio_in/audio_out but has no kept audio track.")
        if not is_audible or src is None:
            continue

        start = number(shot.get("start", 0.0), "start")
        speed = number(shot.get("speed", 1.0), "speed")
        shot_dur = tl_end - tl_start
        gain_db = number(shot.get("gain_db", 0.0), "gain_db")
        hp_hz = shot.get("highpass_hz", audio_cfg.get("location_highpass_hz", 0.0)) or 0.0
        dn_mode = normalize_denoise(
            shot.get("denoise", audio_cfg.get("location_denoise", False)),
            "shot.denoise",
        )
        dn_use = dn_mode if has_afftdn else False
        src_dur = ainfo["audio_duration"]

        # Declarative J-cut (pre-lap before picture cut).
        if a_in < 0:
            lead = min(abs(a_in), tl_start, start / speed)
            if lead >= 0.02:
                s = min(seam, shot_dur / 4.0, lead / 2.0)
                cues.append({
                    "source": shot["source"],
                    "role": "dialogue",
                    "at": tl_start - lead,
                    "start": start - lead * speed,
                    "duration": lead + s,
                    "gain_db": gain_db,
                    "fade_in": min(0.18, lead * 0.35),
                    "fade_out": s,
                    "fade_in_curve": "qsin",
                    "fade_out_curve": "tri",
                    "highpass_hz": hp_hz,
                    "denoise": dn_use,
                    "speed": speed,
                })
                paths.append(src)
                seam_in[i] = s

        # Declarative L-cut (post-lap after picture cut) or automatic room_tone_tail into silent shot.
        src_end_pos = start + shot_dur * speed
        rem_src = max(0.0, (src_dur - src_end_pos) / speed) if src_dur > 0 else 0.0
        rem_tl = max(0.0, total_sec - tl_end)
        if a_out > 0:
            tail = min(a_out, rem_src, rem_tl)
            if tail >= 0.02:
                s = min(seam, shot_dur / 4.0, tail / 2.0)
                cues.append({
                    "source": shot["source"],
                    "role": "dialogue",
                    "at": tl_end - s,
                    "start": max(0.0, src_end_pos - s * speed),
                    "duration": s + tail,
                    "gain_db": gain_db,
                    "fade_in": s,
                    "fade_out": min(0.28, tail * 0.45),
                    "fade_in_curve": "tri",
                    "fade_out_curve": "qsin",
                    "highpass_hz": hp_hz,
                    "denoise": dn_use,
                    "speed": speed,
                })
                paths.append(src)
                seam_out[i] = s
        elif room_tone_tail > 0 and i + 1 < len(shots) and not shot_audio_info[i + 1]["audible"]:
            next_dur = tl_ranges[i + 1][1] - tl_ranges[i + 1][0]
            tail = min(room_tone_tail, rem_src, next_dur, rem_tl)
            if tail >= 0.08:
                s = min(seam, shot_dur / 4.0, tail / 2.0)
                cues.append({
                    "source": shot["source"],
                    "role": "sfx",
                    "at": tl_end - s,
                    "start": max(0.0, src_end_pos - s * speed),
                    "duration": s + tail,
                    "gain_db": gain_db - 3.5,
                    "fade_in": s,
                    "fade_out": tail,
                    "fade_in_curve": "tri",
                    "fade_out_curve": "qsin",
                    "highpass_hz": hp_hz,
                    "denoise": dn_use,
                    "speed": speed,
                })
                paths.append(src)
                seam_out[i] = s

    return cues, paths, seam_in, seam_out


def render(plan_file, output, no_music=False, music_stem=None):
    if music_stem is not None and no_music:
        raise ValueError("--music-stem requires a scored render.")
    stem = stem_output(music_stem)
    if output.suffix.lower() != ".mp4" or output.is_symlink():
        raise ValueError("The output must be a regular .mp4 path.")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    width, height = plan["width"], plan["height"]
    if any(type(value) is not int or value < 2 or value % 2 for value in (width, height)):
        raise ValueError("width and height must be positive even integers.")
    fps = number(plan["fps"], "fps")
    if fps <= 0 or not isinstance(plan["shots"], list) or not plan["shots"]:
        raise ValueError("Use a positive fps and a nonempty shots array.")
    style_defaults = resolve_style(plan)
    edge_fade = number(style_defaults["audio_edge_fade"], "audio_edge_fade")
    if not (0.0 <= edge_fade <= 0.1):
        raise ValueError("audio_edge_fade must be between 0 and 0.1 seconds.")
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    input_paths = [plan_file]
    shot_sources = []
    for shot in plan["shots"]:
        if "card" in shot:
            shot_sources.append(None)
        elif "collage" in shot:
            shot_sources.append(None)
            for item in shot["collage"].get("sources", []):
                rel = item if isinstance(item, str) else item["source"]
                input_paths.append((plan_file.parent / rel).resolve(strict=True))
        else:
            p = (plan_file.parent / shot["source"]).resolve(strict=True)
            shot_sources.append(p)
            input_paths.append(p)
            if "insert" in shot and isinstance(shot["insert"], dict) and "source" in shot["insert"]:
                input_paths.append((plan_file.parent / shot["insert"]["source"]).resolve(strict=True))
    music = plan.get("music")
    entries = [] if music is None else [music]
    if music is not None and "cues" in music:
        if "source" in music or not isinstance(music["cues"], list):
            raise ValueError("Use an array for music.cues and omit music.source when using it.")
        if "levels" in music:
            raise ValueError("With music.cues, set levels on the relevant cue and time the windows from its start.")
        entries = music["cues"]
    if no_music and music is not None:
        filtered = []
        for item in entries:
            p = (plan_file.parent / item["source"]).resolve(strict=True)
            if infer_cue_role(item, p) != "music":
                filtered.append(item)
        entries = filtered
    music_paths = [(plan_file.parent / item["source"]).resolve(strict=True) for item in entries]
    overlays = plan.get("overlays", [])
    if not isinstance(overlays, list) or any(not isinstance(item, dict) for item in overlays):
        raise ValueError("overlays must be an array of objects.")
    overlay_paths = [(plan_file.parent / item["source"]).resolve(strict=True) for item in overlays]
    for path in [*input_paths, *music_paths, *overlay_paths]:
        if output.exists() and output.samefile(path):
            raise ValueError(f"The output path conflicts with the input {path}.")

    audio_cfg = style_defaults.get("audio") or {}
    shots = plan["shots"]
    planned_frames = [round(number(s["duration"], "duration") * fps) for s in shots]
    if min(planned_frames) < 1:
        raise ValueError("Each shot must contain at least one frame.")
    planned_overlaps = transition_overlaps(shots, planned_frames, fps)
    shot_audio_info = []
    for shot, src in zip(shots, shot_sources):
        if "card" in shot or "collage" in shot or src is None or shot.get("audio", "keep") == "mute" or src.suffix.lower() in STILLS:
            shot_audio_info.append({"audible": False, "audio_duration": 0.0})
        else:
            info = probe(ffprobe, src)
            astream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
            if astream is None:
                shot_audio_info.append({"audible": False, "audio_duration": 0.0})
            else:
                adur = float(astream.get("duration") or info["format"].get("duration") or 0.0)
                shot_audio_info.append({"audible": True, "audio_duration": adur})
    has_afftdn = has_ffmpeg_filter(ffmpeg, "afftdn")
    decl_cues, decl_paths, seam_in, seam_out = build_declarative_audio_cues(
        shots, shot_sources, shot_audio_info, planned_frames, planned_overlaps, fps, audio_cfg, has_afftdn,
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    font_path = plan_file.parent / plan["font"] if plan.get("font") else None
    with tempfile.TemporaryDirectory(prefix=".vlog-", dir=output.parent) as tmp:
        work = Path(tmp)
        parts = []
        frame_counts = []
        for i, (shot, source) in enumerate(zip(shots, shot_sources)):
            part = work / f"shot-{i:05}.mov"
            if "card" in shot:
                frame_counts.append(encode_card(
                    ffmpeg, shot, (width, height, fps), part, font_path, plan.get("style"),
                ))
            elif "collage" in shot:
                frame_counts.append(encode_collage(
                    ffmpeg, ffprobe, plan_file.parent, shot, (width, height, fps),
                    part, font_path, style_defaults,
                ))
            else:
                in_edge = seam_in[i] if seam_in[i] > 0 else (0.0 if shot.get("transition_in") is not None else edge_fade)
                out_edge = seam_out[i] if seam_out[i] > 0 else (
                    0.0 if (i + 1 < len(shots) and shots[i + 1].get("transition_in") is not None) else edge_fade
                )
                in_curve = "tri" if seam_in[i] > 0 else "qsin"
                out_curve = "tri" if seam_out[i] > 0 else "qsin"
                frame_counts.append(encode_shot(
                    ffmpeg, ffprobe, source, shot, (width, height, fps), part,
                    font_path=font_path, style_defaults=style_defaults,
                    edge_fades=(in_edge, out_edge),
                    edge_fade_curves=(in_curve, out_curve),
                    plan_dir=plan_file.parent, style_name=plan.get("style"),
                ))
            parts.append(part)
        parts, total_frames = compose_parts(ffmpeg, work, parts, frame_counts, shots, fps)
        total_seconds = total_frames / fps
        sub_cues, sub_defaults = load_subtitles(plan.get("subtitles"), plan_file.parent, total_seconds)
        if plan.get("style") and "font_role" not in sub_defaults:
            sub_defaults["font_role"] = style_defaults["caption_style"].get("font_role", "sans")
        files = [f"file '{part.name}'" for part in parts]
        manifest = work / "parts.ffconcat"
        manifest.write_text("\n".join(files) + "\n", encoding="utf-8")
        staged = work / "preview.mp4"
        base = work / "base.mp4" if (overlays or sub_cues) else staged
        has_location_audio = any(info["audible"] for info in shot_audio_info)
        tracks = ["-map", "0:v:0", "-map", "0:a:0"]
        all_paths = [*music_paths, *decl_paths]
        durations = {}
        for path in dict.fromkeys(all_paths):
            info = probe(ffprobe, path)
            audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
            if audio is None:
                raise ValueError(f"The music file {path.name} has no audio track.")
            durations[path] = float(audio.get("duration") or info["format"].get("duration") or 0)
        has_music_role = False
        if music_paths or decl_paths:
            if not decl_paths and music is not None and "cues" not in music:
                path = music_paths[0]
                has_music_role = infer_cue_role(entries[0], path) == "music"
                tracks = soundtrack_options(
                    entries[0], path, total_seconds, durations[path],
                    ffmpeg=ffmpeg, audio_cfg=audio_cfg,
                    has_location_audio=has_location_audio, split_music=bool(stem),
                )
            else:
                merged_entries = []
                if music_paths:
                    if music is not None and "cues" not in music:
                        single = dict(entries[0])
                        single.setdefault("at", 0.0)
                        single.setdefault("duration", total_seconds)
                        merged_entries.append(single)
                    else:
                        merged_entries.extend(entries)
                merged_entries.extend(decl_cues)
                merged_paths = [*music_paths, *decl_paths]
                has_music_role = any(
                    infer_cue_role(c, p) == "music" for c, p in zip(merged_entries, merged_paths)
                )
                tracks = cue_options(
                    merged_entries, merged_paths, total_seconds,
                    [durations[path] for path in merged_paths],
                    ffmpeg=ffmpeg, audio_cfg=audio_cfg,
                    has_location_audio=has_location_audio, split_music=bool(stem),
                )
        elif audio_cfg.get("master_limiter"):
            peak_db = float(audio_cfg.get("true_peak_db", -1.0))
            limit = max(0.25, min(0.99, 10.0 ** (peak_db / 20.0)))
            tracks = [
                "-af", f"alimiter=limit={limit:.6f}:attack=5:release=50:level=disabled",
                "-map", "0:v:0", "-map", "0:a:0",
            ]
        if stem and not has_music_role:
            raise ValueError("--music-stem requires a music cue.")
        pre_master = work / "pre_master.mp4" if audio_cfg.get("master_lufs") is not None else base
        subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "concat",
                        "-i", str(manifest), *tracks, "-map_metadata", "-1",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                        str(pre_master), *stem], check=True)
        if pre_master != base:
            if not apply_master_leveling(ffmpeg, pre_master, base, audio_cfg, has_music=has_music_role):
                os.replace(pre_master, base)
        current_movie = base
        if overlays:
            ov_out = work / "overlaid.mp4" if sub_cues else staged
            composite_overlays(ffmpeg, ffprobe, current_movie, list(zip(overlays, overlay_paths)),
                               (width, height, fps), total_frames, ov_out)
            current_movie = ov_out
        if sub_cues:
            composite_subtitles(ffmpeg, current_movie, sub_cues, sub_defaults, font_path,
                                (width, height, fps), total_frames, work, staged)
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
    parser.add_argument(
        "--no-music", action="store_true",
        help="Omit music cues (keeping dialogue, narration, and SFX) to export a platform-ready master for Douyin/Xiaohongshu/Reels",
    )
    parser.add_argument("--music-stem", type=Path, help="New aligned music-only review WAV before final mastering")
    args = parser.parse_args()
    try:
        render(args.plan.resolve(strict=True), args.output.absolute(), no_music=args.no_music, music_stem=args.music_stem)
    except (OSError, KeyError, ValueError, TypeError, ZeroDivisionError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Rendering failed. {exc}\n")
