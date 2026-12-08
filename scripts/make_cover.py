#!/usr/bin/env python3
"""Generate a share-ready, style-aware cover thumbnail from a hero photo or video frame."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from captions import draw_tracked_lines, hex_to_rgba, pick_font, wrap_lines
from preview_styles import extract_preview_source, parse_canvas
from render import tool, video_filtergraph
from styles import resolve_style

COVER_PRESETS = {
    "xhs": (1080, 1440),
    "douyin": (1080, 1920),
    "reels": (1080, 1920),
    "youtube": (1920, 1080),
    "square": (1080, 1080),
}


def draw_cover_typography(image_path, output_path, title, subtext, style_name, caption_cfg,
                          placement="lower", align="left", font_path=None):
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
    except ImportError as exc:
        raise ValueError("Generating a cover image requires Python Pillow.") from exc

    base = Image.open(image_path).convert("RGBA")
    width, height = base.size
    short = min(width, height)

    # Subtle directional gradient scrim so cover text reads effortlessly without boxes.
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    if placement == "upper":
        band = round(height * 0.42)
        for y in range(band):
            alpha = round(145 * ((1.0 - y / max(1, band)) ** 1.7))
            sdraw.line([(0, y), (width, y)], fill=(10, 10, 12, alpha))
    elif placement == "lower":
        band = round(height * 0.44)
        start_y = height - band
        for i in range(band):
            alpha = round(160 * ((i / max(1, band)) ** 1.65))
            sdraw.line([(0, start_y + i), (width, start_y + i)], fill=(10, 10, 12, alpha))
    else:
        sdraw.rectangle((0, 0, width, height), fill=(10, 10, 12, 62))
    base = Image.alpha_composite(base, scrim)

    font_role = caption_cfg.get("font_role") or ("serif" if style_name in ("airy", "film") else "sans")
    ink_hex = caption_cfg.get("color", "#f4e6c8" if style_name == "film" else "#ffffff")
    accent_hex = caption_cfg.get("accent", "#e7d8c1")
    ink = hex_to_rgba(ink_hex, 255)
    accent = hex_to_rgba(accent_hex, 240)

    chosen_title_font = pick_font(font_path, font_role, title)
    title_size = max(24, round(short * (0.072 if style_name == "kinetic" else 0.064)))
    title_font = ImageFont.truetype(str(chosen_title_font), size=title_size)
    title_track = round(title_size * (0.05 if font_role == "serif" else 0.01), 2)

    sub_font = None
    sub_track = 0.0
    sub_lines = []
    sub_line_h = 0
    if subtext:
        sub_role = "mono" if style_name == "film" else ("sans" if font_role == "serif" else font_role)
        chosen_sub_font = pick_font(font_path, sub_role, subtext)
        sub_size = max(14, round(title_size * 0.36))
        sub_font = ImageFont.truetype(str(chosen_sub_font), size=sub_size)
        sub_track = round(sub_size * 0.16, 2)

    margin_x = round(width * 0.085)
    margin_y = round(height * (0.10 if placement == "upper" else 0.095))
    max_w = width - 2 * margin_x
    title_lines = wrap_lines(title.strip(), title_font, max_w, title_track)
    if subtext and sub_font is not None:
        sub_lines = wrap_lines(subtext.strip(), sub_font, max_w, sub_track)

    t_asc, t_desc = title_font.getmetrics()
    title_line_h = round((t_asc + t_desc) * 1.24)
    title_h = title_line_h * len(title_lines)
    sub_h, gap = 0, 0
    if sub_lines and sub_font is not None:
        s_asc, s_desc = sub_font.getmetrics()
        sub_line_h = round((s_asc + s_desc) * 1.28)
        sub_h = sub_line_h * len(sub_lines)
        gap = max(8, round(title_size * 0.28))

    total_h = title_h + (sub_h + gap if sub_h else 0)
    if placement == "upper":
        top_y = margin_y
    elif placement == "center":
        top_y = round((height - total_h) / 2)
    else:
        top_y = height - margin_y - total_h

    # Soft shadow pass for crisp readability
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sh_draw = ImageDraw.Draw(shadow)
    dy = max(2, round(title_size * 0.05))
    if sub_lines and sub_font is not None:
        draw_tracked_lines(sh_draw, sub_lines, margin_x, top_y + dy, max_w, align,
                           sub_font, sub_line_h, sub_track, (0, 0, 0, 145))
        title_y = top_y + sub_h + gap
    else:
        title_y = top_y
    draw_tracked_lines(sh_draw, title_lines, margin_x, title_y + dy, max_w, align,
                       title_font, title_line_h, title_track, (0, 0, 0, 165))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(3.0, title_size * 0.12)))
    base = Image.alpha_composite(base, shadow)

    draw = ImageDraw.Draw(base)
    if sub_lines and sub_font is not None:
        draw_tracked_lines(draw, sub_lines, margin_x, top_y, max_w, align,
                           sub_font, sub_line_h, sub_track, accent)
    draw_tracked_lines(draw, title_lines, margin_x, title_y, max_w, align,
                       title_font, title_line_h, title_track, ink)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() in {".jpg", ".jpeg"}:
        base.convert("RGB").save(output_path, "JPEG", quality=93, subsampling=0)
    else:
        base.convert("RGB").save(output_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="Hero photo, video clip, or exported MP4")
    parser.add_argument("--out", type=Path, required=True, help="Output cover path (.jpg or .png)")
    parser.add_argument("--title", required=True, help="Cover headline")
    parser.add_argument("--subtext", default="", help="Optional smaller kicker or date/place")
    parser.add_argument("--at", type=float, default=1.0, help="Timestamp in seconds for video input")
    parser.add_argument("--plan", type=Path, help="Optional cut.json to inherit style, grade, and font")
    parser.add_argument("--style", help="Built-in style preset (editorial, airy, film, kinetic)")
    parser.add_argument("--canvas", help="WIDTHxHEIGHT or preset (xhs, douyin, reels, youtube, square)")
    parser.add_argument("--focus", default="0.5,0.45", help="Crop focal point x,y in [0,1] (default: 0.5,0.45)")
    parser.add_argument("--placement", choices=("upper", "center", "lower"), default="lower")
    parser.add_argument("--align", choices=("left", "center", "right"))
    args = parser.parse_args()

    try:
        ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
        media = args.media.resolve(strict=True)
        plan_spec = {}
        font_path = None
        if args.plan is not None:
            pfile = args.plan.resolve(strict=True)
            plan_spec = json.loads(pfile.read_text(encoding="utf-8"))
            if plan_spec.get("font"):
                font_path = pfile.parent / plan_spec["font"]
        if args.style:
            plan_spec["style"] = args.style
        style_name = plan_spec.get("style") or "editorial"
        if "style" not in plan_spec and "grade" not in plan_spec:
            plan_spec["style"] = style_name
        defaults = resolve_style(plan_spec)

        fx, fy = (float(v.strip()) for v in args.focus.split(","))
        if not (0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0):
            raise ValueError("--focus must be x,y between 0 and 1.")

        with tempfile.TemporaryDirectory(prefix=".cover-") as tmp:
            work = Path(tmp)
            frame, sw, sh = extract_preview_source(ffmpeg, ffprobe, media, args.at, work)
            if args.canvas:
                key = args.canvas.strip().lower()
                canvas = COVER_PRESETS[key] if key in COVER_PRESETS else parse_canvas(key)
            else:
                canvas = (1080, 1440) if sh >= sw else (1920, 1080)
            graded = work / "graded.png"
            # Full-bleed graded cover image (use airy paper frame only if explicitly desired).
            framing = {"x": fx, "y": fy}
            graph = video_filtergraph("0:v:0", framing, "black", defaults["grade"], (*canvas, 24), 1)
            subprocess.run([
                ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-loop", "1", "-framerate", "24", "-i", str(frame),
                "-filter_complex", graph, "-map", "[base]", "-frames:v", "1", str(graded),
            ], check=True)
            align = args.align or ("center" if style_name == "airy" or args.placement == "center" else "left")
            draw_cover_typography(
                graded, args.out.absolute(), args.title, args.subtext,
                style_name, defaults["caption_style"],
                placement=args.placement, align=align, font_path=font_path,
            )
        print(args.out.absolute())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Cover generation failed. {exc}\n")


if __name__ == "__main__":
    main()
