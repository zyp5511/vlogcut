#!/usr/bin/env python3
"""Export a vlogcut cut.json plan to FCPXML 1.10 for Final Cut Pro, DaVinci Resolve, or CapCut."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from urllib.parse import quote
import xml.etree.ElementTree as ET

from finish import infer_cue_role, number, transition_overlaps
from render import STILLS, load_subtitles, probe, tool

FCP_AUDIO_ROLES = {
    "music": "music",
    "dialogue": "dialogue",
    "narration": "dialogue",
    "sfx": "effects",
}


def rational_time(frames, fps):
    """Format an exact frame count as an FCPXML rational time string."""
    frac = Fraction(frames, 1) / Fraction(str(fps))
    if frac.numerator == 0:
        return "0s"
    return f"{frac.numerator}/{frac.denominator}s"


def seconds_time(seconds, fps):
    return rational_time(round(seconds * fps), fps)


def file_uri(path):
    return "file://" + quote(str(path.resolve()))


def collect_assets(plan, plan_dir, ffprobe):
    paths = []
    for shot in plan["shots"]:
        if "card" in shot:
            continue
        elif "collage" in shot:
            for item in shot["collage"].get("sources", []):
                rel = item if isinstance(item, str) else item["source"]
                paths.append((plan_dir / rel).resolve(strict=True))
        else:
            paths.append((plan_dir / shot["source"]).resolve(strict=True))
            if "insert" in shot and isinstance(shot["insert"], dict) and "source" in shot["insert"]:
                paths.append((plan_dir / shot["insert"]["source"]).resolve(strict=True))
    music = plan.get("music")
    if isinstance(music, dict):
        entries = music["cues"] if "cues" in music else [music]
        for cue in entries:
            if isinstance(cue, dict) and "source" in cue:
                paths.append((plan_dir / cue["source"]).resolve(strict=True))

    assets = {}
    for idx, path in enumerate(dict.fromkeys(paths), 2):
        is_still = path.suffix.lower() in STILLS
        info = probe(ffprobe, path)
        streams = info.get("streams", [])
        has_video = any(s["codec_type"] == "video" for s in streams)
        has_audio = any(s["codec_type"] == "audio" for s in streams)
        dur = 0.0 if is_still else float(info.get("format", {}).get("duration") or 0.0)
        assets[path] = {
            "id": f"r{idx}",
            "path": path,
            "name": path.stem,
            "is_still": is_still,
            "has_video": has_video,
            "has_audio": has_audio,
            "duration": dur,
        }
    return assets


def export_fcpxml(plan_file, output_file):
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    width, height = int(plan["width"]), int(plan["height"])
    fps = number(plan["fps"], "fps")
    shots = plan["shots"]
    if not shots:
        raise ValueError("cut.json contains no shots.")
    ffprobe = tool("ffprobe")
    plan_dir = plan_file.parent
    assets = collect_assets(plan, plan_dir, ffprobe)

    frame_counts = [round(number(s["duration"], "duration") * fps) for s in shots]
    overlaps = transition_overlaps(shots, frame_counts, fps)
    total_frames = sum(frame_counts) - sum(overlaps)
    frame_dur = Fraction(1, 1) / Fraction(str(fps))

    root = ET.Element("fcpxml", version="1.10")
    resources = ET.SubElement(root, "resources")
    ET.SubElement(
        resources, "format",
        id="r1",
        name=f"FFVideoFormat{width}x{height}p{int(fps) if float(fps).is_integer() else fps}",
        frameDuration=f"{frame_dur.numerator}/{frame_dur.denominator}s",
        width=str(width),
        height=str(height),
    )
    for asset in assets.values():
        attrs = {
            "id": asset["id"],
            "name": asset["name"],
            "start": "0s",
            "duration": "0s" if asset["is_still"] else seconds_time(asset["duration"], fps),
            "hasVideo": "1" if asset["has_video"] else "0",
            "hasAudio": "1" if asset["has_audio"] else "0",
        }
        if asset["has_video"]:
            attrs["format"] = "r1"
        el = ET.SubElement(resources, "asset", **attrs)
        ET.SubElement(el, "media-rep", kind="original-media", src=file_uri(asset["path"]))

    library = ET.SubElement(root, "library")
    event = ET.SubElement(library, "event", name=plan_dir.name or "vlogcut")
    project = ET.SubElement(event, "project", name=plan_file.stem)
    sequence = ET.SubElement(
        project, "sequence",
        format="r1",
        duration=rational_time(total_frames, fps),
        tcStart="0s",
        tcFormat="NDF",
    )
    spine = ET.SubElement(sequence, "spine")

    cursor_frames = 0
    first_clip_el = None
    first_clip_start = 0.0
    timeline_clips = []
    jl_cues = []
    total_sec = total_frames / fps
    for i, shot in enumerate(shots):
        overlap = overlaps[i]
        if overlap:
            tr_offset = cursor_frames - overlap
            tr_type = shot["transition_in"]["type"]
            ET.SubElement(
                spine, "transition",
                name=f"vlogcut-{tr_type}",
                offset=rational_time(tr_offset, fps),
                duration=rational_time(overlap, fps),
            )
            cursor_frames -= overlap

        length_frames = frame_counts[i]
        clip_start_sec = 0.0
        tl_start_sec = cursor_frames / fps
        tl_end_sec = (cursor_frames + length_frames) / fps
        if "card" in shot:
            clip = ET.SubElement(
                spine, "gap",
                name=shot["card"].get("title", f"card-{i+1}"),
                offset=rational_time(cursor_frames, fps),
                start="0s",
                duration=rational_time(length_frames, fps),
            )
            title_label = shot["card"].get("title", "")
            if shot["card"].get("subtitle"):
                title_label = f"{shot['card']['subtitle']} | {title_label}"
            ET.SubElement(clip, "marker", start="0s", duration=rational_time(length_frames, fps), value=title_label)
            if shot.get("note"):
                ET.SubElement(clip, "note").text = str(shot["note"])
        elif "collage" in shot:
            items = shot["collage"]["sources"]
            primary_item = items[0] if isinstance(items[0], dict) else {"source": items[0]}
            primary_path = (plan_dir / primary_item["source"]).resolve(strict=True)
            asset = assets[primary_path]
            clip = ET.SubElement(
                spine, "asset-clip",
                ref=asset["id"],
                name=f"collage-{i+1}",
                offset=rational_time(cursor_frames, fps),
                start=seconds_time(float(primary_item.get("start", 0)), fps),
                duration=rational_time(length_frames, fps),
            )
            for lane, extra in enumerate(items[1:], 1):
                extra_item = extra if isinstance(extra, dict) else {"source": extra}
                extra_path = (plan_dir / extra_item["source"]).resolve(strict=True)
                extra_asset = assets[extra_path]
                ET.SubElement(
                    clip, "asset-clip",
                    ref=extra_asset["id"],
                    lane=str(lane),
                    name=extra_asset["name"],
                    offset="0s",
                    start=seconds_time(float(extra_item.get("start", 0)), fps),
                    duration=rational_time(length_frames, fps),
                )
            note_text = f"Collage ({shot['collage'].get('layout', 'auto')})"
            if shot.get("note"):
                note_text += f": {shot['note']}"
            ET.SubElement(clip, "note").text = note_text
        else:
            src_path = (plan_dir / shot["source"]).resolve(strict=True)
            asset = assets[src_path]
            start_sec = float(shot.get("start", 0))
            clip_start_sec = start_sec
            speed = float(shot.get("speed", 1.0))
            clip_attrs = {
                "ref": asset["id"],
                "name": asset["name"],
                "offset": rational_time(cursor_frames, fps),
                "start": seconds_time(start_sec, fps),
                "duration": rational_time(length_frames, fps),
            }
            if shot.get("audio") == "mute" or not asset["has_audio"]:
                clip_attrs["audioRole"] = "none"
            clip = ET.SubElement(spine, "asset-clip", **clip_attrs)
            if abs(speed - 1.0) > 1e-4:
                tmap = ET.SubElement(clip, "timeMap")
                ET.SubElement(tmap, "timept", time="0s", value=seconds_time(start_sec, fps), interp="linear")
                ET.SubElement(
                    tmap, "timept",
                    time=rational_time(length_frames, fps),
                    value=seconds_time(start_sec + (length_frames / fps) * speed, fps),
                    interp="linear",
                )
            if shot.get("note"):
                ET.SubElement(clip, "note").text = str(shot["note"])
            if "insert" in shot and isinstance(shot["insert"], dict) and "source" in shot["insert"]:
                ins = shot["insert"]
                ins_path = (plan_dir / ins["source"]).resolve(strict=True)
                ins_asset = assets[ins_path]
                i_at = float(ins.get("at", 0.0))
                i_dur = float(ins.get("duration", shot["duration"] - i_at))
                ins_el = ET.SubElement(
                    clip, "asset-clip",
                    ref=ins_asset["id"],
                    lane="1",
                    name=ins.get("label") or ins_asset["name"],
                    offset=seconds_time(start_sec + i_at, fps),
                    start="0s",
                    duration=seconds_time(i_dur, fps),
                )
                if ins.get("credit"):
                    ET.SubElement(ins_el, "note").text = f"Context insert ({ins.get('layout', 'auto')}): {ins['credit']}"

            if shot.get("audio", "keep") != "mute" and asset["has_audio"]:
                a_in = float(shot.get("audio_in", 0.0) or 0.0)
                if a_in < 0:
                    lead = min(abs(a_in), tl_start_sec, start_sec / speed)
                    if lead >= 0.02:
                        jl_cues.append({
                            "asset": asset,
                            "name": f"{asset['name']}-jcut",
                            "at": tl_start_sec - lead,
                            "start": start_sec - lead * speed,
                            "duration": lead,
                            "role": "dialogue",
                        })
                a_out = float(shot.get("audio_out", 0.0) or 0.0)
                if a_out > 0:
                    src_tail_start = start_sec + (length_frames / fps) * speed
                    rem_src = max(0.0, (asset["duration"] - src_tail_start) / speed) if asset["duration"] else a_out
                    tail = min(a_out, rem_src, max(0.0, total_sec - tl_end_sec))
                    if tail >= 0.02:
                        jl_cues.append({
                            "asset": asset,
                            "name": f"{asset['name']}-lcut",
                            "at": tl_end_sec,
                            "start": src_tail_start,
                            "duration": tail,
                            "role": "dialogue",
                        })

        if "caption" in shot:
            cap = shot["caption"]
            c_at = float(cap.get("at", 0))
            c_dur = float(cap.get("duration", shot["duration"] - c_at))
            label = cap["text"]
            if cap.get("subtext"):
                label = f"{cap['subtext']} | {label}"
            ET.SubElement(
                clip, "marker",
                start=seconds_time(clip_start_sec + c_at, fps),
                duration=seconds_time(c_dur, fps),
                value=label,
            )

        if first_clip_el is None:
            first_clip_el = clip
            first_clip_start = clip_start_sec
        timeline_clips.append((tl_start_sec, tl_end_sec, clip_start_sec, clip))
        cursor_frames += length_frames

    # Export top-level subtitles (inline or SRT) as markers on their owning timeline clips.
    sub_cues, _ = load_subtitles(plan.get("subtitles"), plan_dir, total_sec)
    for sub in sub_cues:
        sub_at = float(sub["start"])
        sub_dur = max(1.0 / fps, float(sub["end"]) - sub_at)
        owner = next(
            (item for item in timeline_clips if item[0] - 1e-4 <= sub_at < item[1] + 1e-4),
            timeline_clips[-1] if timeline_clips else None,
        )
        if owner is not None:
            o_tl_start, _, o_clip_start, o_clip = owner
            ET.SubElement(
                o_clip, "marker",
                start=seconds_time(o_clip_start + max(0.0, sub_at - o_tl_start), fps),
                duration=seconds_time(sub_dur, fps),
                value=f"[SUB] {sub['text']}",
            )

    # Attach music, narration, SFX, and declarative J/L-cut audio cues on negative lanes.
    lane_idx = 1
    music = plan.get("music")
    if isinstance(music, dict) and first_clip_el is not None:
        entries = music["cues"] if "cues" in music else [music]
        for cue in entries:
            if not isinstance(cue, dict) or "source" not in cue:
                continue
            m_path = (plan_dir / cue["source"]).resolve(strict=True)
            m_asset = assets[m_path]
            c_at = float(cue.get("at", 0))
            c_start = float(cue.get("start", 0))
            c_dur = float(cue.get("duration", total_sec - c_at))
            cue_role = infer_cue_role(cue, m_path)
            ET.SubElement(
                first_clip_el, "asset-clip",
                ref=m_asset["id"],
                lane=str(-lane_idx),
                name=m_asset["name"],
                offset=seconds_time(first_clip_start + c_at, fps),
                start=seconds_time(c_start, fps),
                duration=seconds_time(c_dur, fps),
                audioRole=FCP_AUDIO_ROLES.get(cue_role, "music"),
            )
            lane_idx += 1

    if first_clip_el is not None:
        for jc in jl_cues:
            ET.SubElement(
                first_clip_el, "asset-clip",
                ref=jc["asset"]["id"],
                lane=str(-lane_idx),
                name=jc["name"],
                offset=seconds_time(first_clip_start + jc["at"], fps),
                start=seconds_time(jc["start"], fps),
                duration=seconds_time(jc["duration"], fps),
                audioRole="dialogue",
            )
            lane_idx += 1

    ET.indent(root, space="  ")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    xml_bytes = b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(root, encoding="utf-8") + b"\n"
    output_file.write_bytes(xml_bytes)
    return output_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Input cut.json plan")
    parser.add_argument("output", type=Path, help="Output .fcpxml path")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".fcpxml":
            raise ValueError("Output file must end with .fcpxml.")
        out = export_fcpxml(args.plan.resolve(strict=True), args.output.absolute())
        print(out)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.exit(1, f"FCPXML export failed. {exc}\n")


if __name__ == "__main__":
    main()
