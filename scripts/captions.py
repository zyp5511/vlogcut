"""Draw timed, style-aware captions, location tags, dates, and dialogue subtitles."""
import math
from pathlib import Path

from finish import number
from styles import validate_hex

FONT_ROLES = {
    "sans": (
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ),
    "serif": (
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/google-noto-cjk/NotoSerifCJK-Regular.ttc",
        "C:/Windows/Fonts/simsun.ttc",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Baskerville.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
    ),
    "mono": (
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ),
}

CAPTION_STYLES = ("minimal", "subtitle", "pill", "stamp", "box")
CAPTION_ROLES = ("location", "dialogue", "date", "title")
POSITIONS = (
    "bottom-left", "bottom-center", "bottom-right",
    "top-left", "top-center", "top-right", "center",
)

ROLE_DEFAULTS = {
    "location": {"size": 0.032, "position": "bottom-left", "tracking": 0.03},
    "dialogue": {"size": 0.036, "position": "bottom-center", "tracking": 0.01},
    "date": {"size": 0.025, "position": "top-right", "tracking": 0.09},
    "title": {"size": 0.056, "position": "center", "tracking": 0.02},
}


def has_non_ascii(text):
    return any(ord(ch) > 127 for ch in text)


def hex_to_rgba(hex_color, alpha=255):
    code = validate_hex(hex_color, "caption color")[1:]
    return (int(code[0:2], 16), int(code[2:4], 16), int(code[4:6], 16), alpha)


def pick_font(font_path, font_role, text):
    if font_path is not None:
        return font_path
    role = font_role or "sans"
    if role not in FONT_ROLES:
        raise ValueError(f"caption font_role must be one of {', '.join(FONT_ROLES)}.")
    # Avoid tofu glyphs when monospace fonts lack CJK coverage.
    if role == "mono" and has_non_ascii(text):
        candidates = (*FONT_ROLES["serif"][:4], *FONT_ROLES["sans"])
    elif role == "serif" and has_non_ascii(text):
        candidates = (*FONT_ROLES["serif"][:4], *FONT_ROLES["sans"])
    else:
        candidates = (*FONT_ROLES[role], *FONT_ROLES["sans"])
    chosen = next((p for p in candidates if Path(p).is_file()), None)
    if chosen is None:
        raise ValueError("Set the top-level font in cut.json to a font file that supports the caption text.")
    return chosen


def measure_tracked(line, font, tracking_px):
    if not line:
        return 0.0
    if tracking_px <= 0:
        return font.getlength(line)
    return sum(font.getlength(ch) for ch in line) + tracking_px * max(0, len(line) - 1)


def wrap_lines(text, font, limit, tracking_px=0.0):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for char in paragraph:
            if line and measure_tracked(line + char, font, tracking_px) > limit:
                split = line.rfind(" ")
                if split > 0 and char != " " and char.isascii() and line[-1].isascii():
                    lines.append(line[:split].rstrip())
                    line = line[split + 1:]
                else:
                    lines.append(line.rstrip())
                    line = ""
            line = (line + char) if line else char.lstrip()
        lines.append(line.rstrip())
    return lines


def draw_tracked_lines(draw, lines, x, y, box_width, align, font, line_height, tracking_px, fill):
    cursor_y = y
    for line in lines:
        width = measure_tracked(line, font, tracking_px)
        if align == "center":
            cursor_x = x + (box_width - width) / 2
        elif align == "right":
            cursor_x = x + (box_width - width)
        else:
            cursor_x = x
        if tracking_px <= 0:
            draw.text((cursor_x, cursor_y), line, font=font, fill=fill)
        else:
            for ch in line:
                draw.text((cursor_x, cursor_y), ch, font=font, fill=fill)
                cursor_x += font.getlength(ch) + tracking_px
        cursor_y += line_height


def resolve_anchor(position, width, height, box_w, box_h, margin_x, margin_y):
    v_pos, *h_parts = position.split("-")
    h_pos = h_parts[0] if h_parts else "center"
    if h_pos == "left":
        x = margin_x
        align = "left"
    elif h_pos == "right":
        x = width - margin_x - box_w
        align = "right"
    else:
        x = (width - box_w) / 2
        align = "center"
    if v_pos == "top":
        y = margin_y
    elif v_pos == "center":
        y = (height - box_h) / 2
    else:
        y = height - margin_y - box_h
    return round(x), round(y), align


def caption_overlay(caption, font_path, canvas, seconds, frames, destination,
                    defaults=None, inset_px=0):
    """Write a transparent full-canvas overlay and return (first_frame, end_frame, fade_seconds)."""
    if not isinstance(caption, dict) or not isinstance(caption.get("text"), str):
        raise ValueError("caption.text must be a string.")
    text = caption["text"].strip()
    if not text:
        raise ValueError("caption.text must not be empty.")
    merged = {**(defaults or {}), **caption}
    width, height, fps = canvas
    at = number(merged.get("at", 0), "caption.at")
    duration = number(merged.get("duration", seconds - at), "caption.duration")
    if at < 0 or duration <= 0 or at + duration > seconds + 1e-8:
        raise ValueError("The caption's display interval must fit within the shot.")
    first = math.ceil(at * fps - 1e-8)
    end = min(frames, math.ceil((at + duration) * fps - 1e-8))
    if first >= end:
        raise ValueError("The caption's display interval contains no video frames.")

    style = merged.get("style", "box")
    if style not in CAPTION_STYLES:
        raise ValueError(f"caption.style must be one of {', '.join(CAPTION_STYLES)}.")
    role = merged.get("role")
    if role is not None and role not in CAPTION_ROLES:
        raise ValueError(f"caption.role must be one of {', '.join(CAPTION_ROLES)}.")
    if role is None:
        if style == "subtitle":
            role = "dialogue"
        elif style == "stamp":
            role = "date"
        else:
            role = "location"
    role_cfg = ROLE_DEFAULTS[role]

    position = caption.get("position")
    if position is None:
        if style == "subtitle" or role == "dialogue":
            position = "bottom-center"
        elif caption.get("role") in ("date", "title"):
            position = role_cfg["position"]
        else:
            position = (defaults or {}).get("position") or role_cfg["position"]
    if position not in POSITIONS:
        raise ValueError(f"caption.position must be one of {', '.join(POSITIONS)}.")

    fade = number(merged.get("fade", 0.0 if style == "box" else 0.25), "caption.fade")
    if fade < 0:
        raise ValueError("caption.fade must be nonnegative.")
    fade = min(fade, ((end - first) / fps) / 2.5)

    opacity = number(merged.get("opacity", 1.0), "caption.opacity")
    if not (0.1 <= opacity <= 1.0):
        raise ValueError("caption.opacity must be between 0.1 and 1.0.")

    size_scale = number(merged.get("size", 1.0), "caption.size")
    if not (0.5 <= size_scale <= 2.5):
        raise ValueError("caption.size must be between 0.5 and 2.5.")

    tracking = number(merged.get("tracking", role_cfg["tracking"]), "caption.tracking")
    if not (0.0 <= tracking <= 0.35):
        raise ValueError("caption.tracking must be between 0 and 0.35.")

    subtext = merged.get("subtext")
    if subtext is not None:
        if not isinstance(subtext, str):
            raise ValueError("caption.subtext must be a string.")
        subtext = subtext.strip() or None

    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
    except ImportError as exc:
        raise ValueError("Rendering a caption requires Python Pillow.") from exc

    combined_text = f"{text} {subtext or ''}"
    chosen_font = pick_font(merged.get("font") or font_path, merged.get("font_role"), combined_text)
    short_side = min(width, height)
    base_ratio = 0.045 if style == "box" and caption.get("role") is None else role_cfg["size"]
    font_size = max(12, round(short_side * base_ratio * size_scale))
    font = ImageFont.truetype(str(chosen_font), size=font_size)
    tracking_px = 0.0 if style == "box" else round(font_size * tracking, 2)

    sub_font = None
    sub_tracking_px = 0.0
    if subtext:
        sub_size = max(11, round(font_size * 0.62))
        sub_font = ImageFont.truetype(str(chosen_font), size=sub_size)
        sub_tracking_px = round(sub_size * max(tracking, 0.07), 2)

    inner_w = max(2, width - 2 * inset_px)
    inner_h = max(2, height - 2 * inset_px)
    portrait = height > width
    if role == "dialogue":
        # On 9:16 portrait, clear Douyin/Xiaohongshu/Reels bottom UI overlays (20-24%).
        default_my = 0.23 if portrait else 0.08
    elif portrait and position.startswith("bottom"):
        default_my = 0.22
    elif portrait and position.startswith("top"):
        default_my = 0.13
    else:
        default_my = 0.068
    my_ratio = number(merged.get("margin_y", default_my), "caption.margin_y")
    if not (0.02 <= my_ratio <= 0.45):
        raise ValueError("caption.margin_y must be between 0.02 and 0.45.")
    margin_x = inset_px + round(inner_w * 0.055)
    margin_y = inset_px + round(inner_h * my_ratio)
    pad_x = max(6, round(font_size * (0.62 if style == "pill" else 0.38 if style == "box" else 0.0)))
    pad_y = max(4, round(font_size * (0.34 if style == "pill" else 0.35 if style == "box" else 0.0)))
    if style in ("minimal", "subtitle", "stamp"):
        pad_x, pad_y = 0, 0

    max_text_width = width - 2 * (margin_x + pad_x)
    if role == "dialogue":
        max_text_width = min(max_text_width, round(width * 0.82))
    lines = wrap_lines(text, font, max_text_width, tracking_px)
    sub_lines = wrap_lines(subtext, sub_font, max_text_width, sub_tracking_px) if subtext else []

    ascent, descent = font.getmetrics()
    line_height = round((ascent + descent) * (1.28 if style != "box" else 1.2))
    text_w = max((measure_tracked(line, font, tracking_px) for line in lines), default=0.0)
    text_h = line_height * len(lines)

    sub_h = 0
    sub_gap = 0
    sub_line_height = 0
    if sub_lines and sub_font is not None:
        s_asc, s_desc = sub_font.getmetrics()
        sub_line_height = round((s_asc + s_desc) * 1.25)
        sub_w = max((measure_tracked(line, sub_font, sub_tracking_px) for line in sub_lines), default=0.0)
        text_w = max(text_w, sub_w)
        sub_h = sub_line_height * len(sub_lines)
        sub_gap = max(2, round(font_size * 0.14))

    accent_bar = (style == "minimal" and role == "location" and sub_lines and not position.endswith("center"))
    bar_w = max(1, round(short_side * 0.0022)) if accent_bar else 0
    bar_gap = round(font_size * 0.42) if accent_bar else 0

    content_w = math.ceil(text_w) + bar_w + bar_gap
    content_h = text_h + (sub_h + sub_gap if sub_h else 0)
    box_w = content_w + 2 * pad_x
    box_h = content_h + 2 * pad_y
    if box_w > width - 2 * margin_x + 2 or box_h > height / 2.6:
        raise ValueError("The caption exceeds the safe area. Shorten it or split it across shots.")

    x, y, align = resolve_anchor(position, width, height, box_w, box_h, margin_x, margin_y)
    text_alpha = round(255 * opacity)
    text_color = hex_to_rgba(merged.get("color", "#ffffff"), text_alpha)
    accent_color = hex_to_rgba(merged.get("accent", "#e7d8c1"), round(235 * opacity))

    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    if style == "box":
        draw.rounded_rectangle(
            (x, y, x + box_w - 1, y + box_h - 1),
            radius=max(3, round(font_size * 0.35)),
            fill=(0, 0, 0, round(180 * opacity)),
        )
    elif style == "pill":
        pill_radius = min(box_h // 2, max(8, round(font_size * 0.55)))
        draw.rounded_rectangle(
            (x, y, x + box_w - 1, y + box_h - 1),
            radius=pill_radius,
            fill=(16, 16, 18, round(122 * opacity)),
            outline=(255, 255, 255, round(46 * opacity)),
            width=max(1, round(short_side * 0.0014)),
        )

    text_x = x + pad_x + (bar_w + bar_gap if accent_bar and align == "left" else 0)
    text_area_w = content_w - (bar_w + bar_gap)
    sub_y = y + pad_y
    main_y = sub_y + (sub_h + sub_gap if sub_h else 0)

    # Soft multi-pass drop shadow for unboxed styles keeps text legible without heavy boxes.
    if style in ("minimal", "subtitle", "stamp"):
        shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow)
        shadow_alpha = round((165 if style == "subtitle" else 135) * opacity)
        offset_y = max(1, round(font_size * 0.055))
        if sub_lines and sub_font is not None:
            draw_tracked_lines(sdraw, sub_lines, text_x, sub_y + offset_y, text_area_w, align,
                               sub_font, sub_line_height, sub_tracking_px, (0, 0, 0, shadow_alpha))
        draw_tracked_lines(sdraw, lines, text_x, main_y + offset_y, text_area_w, align,
                           font, line_height, tracking_px, (0, 0, 0, shadow_alpha))
        blur_radius = max(2.0, font_size * (0.14 if style == "subtitle" else 0.11))
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=blur_radius))
        image = Image.alpha_composite(image, shadow)
        draw = ImageDraw.Draw(image)

    if accent_bar:
        bar_x = x + pad_x if align == "left" else x + box_w - pad_x - bar_w
        bar_top = sub_y + round(font_size * 0.14)
        bar_bot = y + box_h - pad_y - round(font_size * 0.18)
        bar_fill = (*accent_color[:3], round(195 * opacity))
        if bar_bot > bar_top:
            draw.rounded_rectangle((bar_x, bar_top, bar_x + bar_w, bar_bot),
                                   radius=bar_w, fill=bar_fill)

    if sub_lines and sub_font is not None:
        draw_tracked_lines(draw, sub_lines, text_x, sub_y, text_area_w, align,
                           sub_font, sub_line_height, sub_tracking_px, accent_color)
    draw_tracked_lines(draw, lines, text_x, main_y, text_area_w, align,
                       font, line_height, tracking_px, text_color)

    image.save(destination)
    return first, end, fade


CARD_THEMES = {
    "editorial": {"bg": "#141413", "color": "#f5f3ef", "accent": "#d8c5a8", "font_role": "sans", "align": "center"},
    "airy": {"bg": "#f4f1ea", "color": "#262420", "accent": "#8f8170", "font_role": "serif", "align": "center"},
    "film": {"bg": "#151412", "color": "#f4e6c8", "accent": "#cfa872", "font_role": "serif", "align": "center"},
    "kinetic": {"bg": "#101114", "color": "#ffffff", "accent": "#ffd79a", "font_role": "sans", "align": "center"},
}


def render_card_overlay(card, style_name, font_path, canvas, destination):
    """Render a transparent minimalist title/chapter card overlay and return (bg_hex, fade_seconds)."""
    if not isinstance(card, dict) or not isinstance(card.get("title"), str) or not card["title"].strip():
        raise ValueError("card.title must be a nonempty string.")
    theme = CARD_THEMES.get(style_name or "editorial", CARD_THEMES["editorial"])
    bg = validate_hex(card.get("bg", theme["bg"]), "card.bg")
    ink = hex_to_rgba(card.get("color", theme["color"]), 255)
    accent = hex_to_rgba(card.get("accent", theme["accent"]), 235)
    align = card.get("align", theme["align"])
    if align not in ("left", "center", "right"):
        raise ValueError("card.align must be left, center, or right.")
    fade = number(card.get("fade", 0.35), "card.fade")
    if fade < 0:
        raise ValueError("card.fade must be nonnegative.")

    title = card["title"].strip()
    subtitle = card.get("subtitle")
    subtitle = subtitle.strip() if isinstance(subtitle, str) and subtitle.strip() else None

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise ValueError("Rendering a title card requires Python Pillow.") from exc

    width, height, _ = canvas
    short = min(width, height)
    font_role = card.get("font_role", theme["font_role"])
    title_font_path = pick_font(card.get("font") or font_path, font_role, title)
    size_scale = number(card.get("size", 1.0), "card.size")
    title_size = max(16, round(short * 0.058 * size_scale))
    title_font = ImageFont.truetype(str(title_font_path), size=title_size)
    title_track = round(title_size * number(card.get("tracking", 0.04 if font_role == "serif" else 0.015), "card.tracking"), 2)

    sub_font = None
    sub_track = 0.0
    sub_lines = []
    sub_line_h = 0
    if subtitle:
        sub_role = "mono" if style_name == "film" and not has_non_ascii(subtitle) else font_role
        sub_font_path = pick_font(card.get("font") or font_path, sub_role, subtitle)
        sub_size = max(12, round(title_size * 0.44))
        sub_font = ImageFont.truetype(str(sub_font_path), size=sub_size)
        sub_track = round(sub_size * 0.14, 2)

    margin_x = round(width * 0.12)
    max_w = width - 2 * margin_x
    title_lines = wrap_lines(title, title_font, max_w, title_track)
    if subtitle and sub_font is not None:
        sub_lines = wrap_lines(subtitle, sub_font, max_w, sub_track)

    t_asc, t_desc = title_font.getmetrics()
    title_line_h = round((t_asc + t_desc) * 1.32)
    title_h = title_line_h * len(title_lines)
    sub_h = 0
    gap = 0
    if sub_lines and sub_font is not None:
        s_asc, s_desc = sub_font.getmetrics()
        sub_line_h = round((s_asc + s_desc) * 1.3)
        sub_h = sub_line_h * len(sub_lines)
        gap = max(8, round(title_size * 0.36))

    total_h = title_h + (sub_h + gap if sub_h else 0)
    top_y = round((height - total_h) / 2)

    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if sub_lines and sub_font is not None:
        draw_tracked_lines(draw, sub_lines, margin_x, top_y, max_w, align,
                           sub_font, sub_line_h, sub_track, accent)
        title_y = top_y + sub_h + gap
    else:
        title_y = top_y
    draw_tracked_lines(draw, title_lines, margin_x, title_y, max_w, align,
                       title_font, title_line_h, title_track, ink)
    image.save(destination)
    return bg, fade


def parse_srt(path):
    """Parse an SRT subtitle file into timeline-timed cue dicts."""
    import re
    text = Path(path).read_text(encoding="utf-8-sig")
    pattern = re.compile(
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
    )
    cues = []
    for block in re.split(r"\r?\n\r?\n+", text.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        match_idx = next((i for i, ln in enumerate(lines) if pattern.search(ln)), None)
        if match_idx is None:
            continue
        m = pattern.search(lines[match_idx])
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(g) for g in m.groups())
        start = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        end = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        body = "\n".join(lines[match_idx + 1:]).strip()
        if body and end > start:
            cues.append({"start": start, "end": end, "text": body})
    return cues


INSERT_LAYOUTS = ("polaroid", "card", "clean")
INSERT_POSITIONS = ("center", "left", "right", "upper")


def render_insert_overlay(insert, source_path, style_name, font_path, canvas, seconds, frames, destination):
    """Render a floating documentary/editorial context insert card onto a transparent canvas."""
    if not isinstance(insert, dict) or not isinstance(insert.get("source"), str):
        raise ValueError("insert must be an object with a 'source' image path.")
    width, height, fps = canvas
    at = number(insert.get("at", 0.0), "insert.at")
    duration = number(insert.get("duration", seconds - at), "insert.duration")
    if at < 0 or duration <= 0 or at + duration > seconds + 1e-8:
        raise ValueError("The insert's display interval must fit within the shot.")
    first = math.ceil(at * fps - 1e-8)
    end = min(frames, math.ceil((at + duration) * fps - 1e-8))
    if first >= end:
        raise ValueError("The insert's display interval contains no video frames.")

    default_layout = {
        "airy": "polaroid",
        "film": "polaroid",
        "kinetic": "clean",
    }.get(style_name or "editorial", "card")
    layout = insert.get("layout", default_layout)
    if layout not in INSERT_LAYOUTS:
        raise ValueError(f"insert.layout must be one of {', '.join(INSERT_LAYOUTS)}.")

    position = insert.get("position", "center")
    if position not in INSERT_POSITIONS:
        raise ValueError(f"insert.position must be one of {', '.join(INSERT_POSITIONS)}.")

    default_scale = 0.48 if position in ("left", "right") else 0.62
    scale = number(insert.get("scale", default_scale), "insert.scale")
    if not (0.22 <= scale <= 0.86):
        raise ValueError("insert.scale must be between 0.22 and 0.86.")

    default_dim = 0.20 if position in ("left", "right") else 0.38
    dim_bg = number(insert.get("dim_bg", default_dim), "insert.dim_bg")
    if not (0.0 <= dim_bg <= 0.8):
        raise ValueError("insert.dim_bg must be between 0 and 0.8.")

    default_tilt = -1.2 if (layout == "polaroid" and style_name == "film") else 0.0
    tilt = number(insert.get("tilt", default_tilt), "insert.tilt")
    if not (-6.0 <= tilt <= 6.0):
        raise ValueError("insert.tilt must be between -6 and 6 degrees.")

    fade = number(insert.get("fade", 0.28), "insert.fade")
    if fade < 0:
        raise ValueError("insert.fade must be nonnegative.")
    fade = min(fade, ((end - first) / fps) / 2.5)

    label = insert.get("label")
    label = label.strip() if isinstance(label, str) and label.strip() else None
    credit = insert.get("credit")
    credit = credit.strip() if isinstance(credit, str) and credit.strip() else None

    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
    except ImportError as exc:
        raise ValueError("Rendering a context insert requires Python Pillow.") from exc

    with Image.open(source_path) as raw_im:
        photo = ImageOps.exif_transpose(raw_im).convert("RGBA")

    short = min(width, height)
    max_img_w = max(48, round(width * scale))
    max_img_h = max(48, round(height * (scale * 0.84 if layout == "polaroid" else scale * 0.88)))
    pw, ph = photo.size
    ratio = min(max_img_w / pw, max_img_h / ph)
    img_w = max(24, round(pw * ratio))
    img_h = max(24, round(ph * ratio))
    photo = photo.resize((img_w, img_h), Image.Resampling.LANCZOS)

    # Typography setup for label & credit
    font_role = insert.get("font_role") or ("serif" if style_name in ("airy", "film") else "sans")
    label_size = max(12, round(short * 0.029))
    credit_size = max(10, round(short * 0.020))
    label_font = ImageFont.truetype(str(pick_font(font_path, font_role, label or "A")), size=label_size) if label else None
    credit_role = "mono" if (credit and not has_non_ascii(credit)) else font_role
    credit_font = ImageFont.truetype(str(pick_font(font_path, credit_role, credit or "A")), size=credit_size) if credit else None

    # Build the self-contained floating card image
    if layout == "polaroid":
        border = max(8, round(short * 0.026))
        mount_hex = insert.get("bg", "#f5f2eb")
        mount_rgba = hex_to_rgba(mount_hex, 255)
        ink_rgba = hex_to_rgba(insert.get("color", "#23211e"), 255)
        cred_rgba = hex_to_rgba(insert.get("credit_color", "#776f63"), 235)
        text_pad_top = max(8, round(border * 0.72))
        text_pad_bot = max(10, round(border * 0.95))
        text_max_w = max(40, img_w)
        label_lines = wrap_lines(label, label_font, text_max_w) if label and label_font else []
        credit_lines = wrap_lines(credit, credit_font, text_max_w) if credit and credit_font else []
        lh = round(sum(label_font.getmetrics()) * 1.25) if label_font else 0
        ch = round(sum(credit_font.getmetrics()) * 1.25) if credit_font else 0
        text_h = len(label_lines) * lh + len(credit_lines) * ch + (max(3, round(credit_size * 0.3)) if (label_lines and credit_lines) else 0)
        bottom_band = (text_pad_top + text_h + text_pad_bot) if text_h else max(border * 2, round(short * 0.075))
        card_w = img_w + 2 * border
        card_h = border + img_h + bottom_band
        card = Image.new("RGBA", (card_w, card_h), mount_rgba)
        card.paste(photo, (border, border), photo)
        cdraw = ImageDraw.Draw(card)
        cdraw.rectangle((border, border, border + img_w - 1, border + img_h - 1), outline=(0, 0, 0, 26), width=1)
        ty = border + img_h + text_pad_top
        if label_lines and label_font:
            draw_tracked_lines(cdraw, label_lines, border, ty, text_max_w, "left", label_font, lh, 0.5, ink_rgba)
            ty += len(label_lines) * lh + max(3, round(credit_size * 0.3))
        if credit_lines and credit_font:
            draw_tracked_lines(cdraw, credit_lines, border, ty, text_max_w, "left", credit_font, ch, 0.4, cred_rgba)

    elif layout == "card":
        light_mount = (style_name == "airy")
        border = max(6, round(short * 0.018))
        mount_hex = insert.get("bg", "#f6f4ef" if light_mount else "#18181a")
        mount_rgba = hex_to_rgba(mount_hex, 252)
        ink_rgba = hex_to_rgba(insert.get("color", "#23211e" if light_mount else "#f4f2ee"), 255)
        cred_rgba = hex_to_rgba(insert.get("credit_color", "#776f63" if light_mount else "#a9a398"), 230)
        text_max_w = max(40, img_w)
        label_lines = wrap_lines(label, label_font, text_max_w) if label and label_font else []
        credit_lines = wrap_lines(credit, credit_font, text_max_w) if credit and credit_font else []
        lh = round(sum(label_font.getmetrics()) * 1.24) if label_font else 0
        ch = round(sum(credit_font.getmetrics()) * 1.22) if credit_font else 0
        text_h = len(label_lines) * lh + len(credit_lines) * ch + (max(2, round(credit_size * 0.25)) if (label_lines and credit_lines) else 0)
        text_pad = max(6, round(border * 0.85))
        bottom_band = (text_pad + text_h + border) if text_h else border
        card_w = img_w + 2 * border
        card_h = border + img_h + bottom_band
        card = Image.new("RGBA", (card_w, card_h), mount_rgba)
        card.paste(photo, (border, border), photo)
        cdraw = ImageDraw.Draw(card)
        edge_col = (0, 0, 0, 32) if light_mount else (255, 255, 255, 34)
        cdraw.rectangle((0, 0, card_w - 1, card_h - 1), outline=edge_col, width=1)
        ty = border + img_h + text_pad
        if label_lines and label_font:
            draw_tracked_lines(cdraw, label_lines, border, ty, text_max_w, "left", label_font, lh, 0.4, ink_rgba)
            ty += len(label_lines) * lh + max(2, round(credit_size * 0.25))
        if credit_lines and credit_font:
            draw_tracked_lines(cdraw, credit_lines, border, ty, text_max_w, "left", credit_font, ch, 0.3, cred_rgba)

    else:  # layout == "clean"
        radius = max(8, round(short * 0.022))
        mask = Image.new("L", (img_w, img_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, img_w - 1, img_h - 1), radius=radius, fill=255)
        rounded_photo = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
        rounded_photo.paste(photo, (0, 0), mask)
        ImageDraw.Draw(rounded_photo).rounded_rectangle(
            (0, 0, img_w - 1, img_h - 1), radius=radius, outline=(255, 255, 255, 58), width=1,
        )
        text_max_w = max(40, img_w)
        label_lines = wrap_lines(label, label_font, text_max_w) if label and label_font else []
        credit_lines = wrap_lines(credit, credit_font, text_max_w) if credit and credit_font else []
        lh = round(sum(label_font.getmetrics()) * 1.24) if label_font else 0
        ch = round(sum(credit_font.getmetrics()) * 1.22) if credit_font else 0
        text_h = len(label_lines) * lh + len(credit_lines) * ch + (max(2, round(credit_size * 0.25)) if (label_lines and credit_lines) else 0)
        gap_below = max(8, round(short * 0.018)) if text_h else 0
        card_w = img_w
        card_h = img_h + gap_below + text_h
        card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
        card.paste(rounded_photo, (0, 0), rounded_photo)
        if text_h:
            cdraw = ImageDraw.Draw(card)
            ty = img_h + gap_below
            if label_lines and label_font:
                draw_tracked_lines(cdraw, label_lines, 0, ty, text_max_w, "left", label_font, lh, 0.3, (255, 255, 255, 250))
                ty += len(label_lines) * lh + max(2, round(credit_size * 0.25))
            if credit_lines and credit_font:
                draw_tracked_lines(cdraw, credit_lines, 0, ty, text_max_w, "left", credit_font, ch, 0.3, (220, 218, 212, 220))

    if abs(tilt) > 1e-3:
        card = card.rotate(tilt, resample=Image.Resampling.BICUBIC, expand=True)

    cw, ch_total = card.size
    margin_x = round(width * 0.065)
    margin_y = round(height * (0.13 if height > width else 0.085))
    if position == "left":
        cx = margin_x
        cy = round((height - ch_total) * 0.46)
    elif position == "right":
        cx = width - margin_x - cw
        cy = round((height - ch_total) * 0.46)
    elif position == "upper":
        cx = round((width - cw) / 2)
        cy = margin_y
    else:  # center — optically lifted slightly to stay clear of bottom subtitles
        cx = round((width - cw) / 2)
        cy = round((height - ch_total) * 0.45)
    cx = max(4, min(width - cw - 4, cx))
    cy = max(4, min(height - ch_total - 4, cy))

    # Full-canvas composite: subtle dimming scrim + soft elevation shadow + floating card
    bg_alpha = round(255 * dim_bg)
    canvas_img = Image.new("RGBA", (width, height), (10, 10, 12, bg_alpha))
    shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    alpha_mask = card.split()[3]
    shadow_solid = Image.new("RGBA", card.size, (0, 0, 0, 155))
    shadow_offset_y = max(4, round(short * 0.015))
    shadow_layer.paste(shadow_solid, (cx, min(height - 1, cy + shadow_offset_y)), alpha_mask)
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(6.0, short * 0.024)))
    canvas_img = Image.alpha_composite(canvas_img, shadow_layer)
    canvas_img.paste(card, (cx, cy), card)
    canvas_img.save(destination)
    return first, end, fade


