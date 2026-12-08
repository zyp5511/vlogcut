"""Draw a timed location or credit caption for one shot."""
import math
from pathlib import Path

from finish import number


SYSTEM_FONTS = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyh.ttc",
)


def wrap_lines(text, font, limit):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for char in paragraph:
            if line and font.getlength(line + char) > limit:
                # Prefer a word boundary when the word fits. CJK can break between characters.
                split = line.rfind(" ")
                if split > 0 and char != " " and char.isascii() and line[-1].isascii():
                    lines.append(line[:split].rstrip())
                    line = line[split + 1:]
                else:
                    lines.append(line.rstrip())
                    line = ""
            line = (line + char) if line else char.lstrip()
        lines.append(line.rstrip())
    return "\n".join(lines)


def caption_overlay(caption, font_path, canvas, seconds, frames, destination):
    """Write a transparent full-canvas overlay and return the visible frame range."""
    if not isinstance(caption, dict) or not isinstance(caption.get("text"), str):
        raise ValueError("caption.text must be a string.")
    text = caption["text"].strip()
    if not text:
        raise ValueError("caption.text must not be empty.")
    width, height, fps = canvas
    at = number(caption.get("at", 0), "caption.at")
    duration = number(caption.get("duration", seconds - at), "caption.duration")
    if at < 0 or duration <= 0 or at + duration > seconds + 1e-8:
        raise ValueError("The caption's display interval must fit within the shot.")
    first = math.ceil(at * fps - 1e-8)
    end = min(frames, math.ceil((at + duration) * fps - 1e-8))
    if first >= end:
        raise ValueError("The caption's display interval contains no video frames.")

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise ValueError("Rendering a caption requires Python Pillow.") from exc
    if font_path is None:
        font_path = next((p for p in SYSTEM_FONTS if Path(p).is_file()), None)
    if font_path is None:
        raise ValueError("Set the top-level font in cut.json to a font file that supports the caption text.")
    size = max(12, round(min(width, height) * 0.045))
    font = ImageFont.truetype(str(font_path), size=size)
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    margin_x, margin_y = round(width * 0.055), round(height * 0.075)
    padding, spacing = max(3, round(size * 0.35)), max(2, round(size * 0.2))
    max_width = width - 2 * (margin_x + padding)
    text = wrap_lines(text, font, max_width)
    left, top, right, bottom = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing)
    box_width, box_height = right - left + 2 * padding, bottom - top + 2 * padding
    if box_width > width - 2 * margin_x or box_height > height / 3:
        raise ValueError("The caption exceeds the safe area. Shorten it or split it across shots.")
    x, y = margin_x, height - margin_y - box_height
    draw.rounded_rectangle((x, y, x + box_width - 1, y + box_height - 1),
                           radius=padding, fill=(0, 0, 0, 180))
    draw.multiline_text((x + padding - left, y + padding - top), text, font=font,
                        spacing=spacing, fill="white")
    image.save(destination)
    return first, end
