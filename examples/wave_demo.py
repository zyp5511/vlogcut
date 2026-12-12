"""Generate two synchronized, illustrated camera takes and two demo cuts."""
import argparse
from array import array
import json
import math
import random
from pathlib import Path
import subprocess
import sys
import wave

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render import tool


FPS = 24
WIDE = (640, 360)
PORTRAIT = (360, 640)
TAKE_SECONDS = 9
DEMO_SECONDS = 11.5


def hillside(size, horizon):
    width, height = size
    image = Image.new("RGB", size, "#d8bdb0")
    draw = ImageDraw.Draw(image)
    draw.ellipse((width * 0.72 - 20, horizon - 123, width * 0.72 + 20, horizon - 83), fill="#fce0a6")
    draw.polygon([(0, horizon - 28), (width * 0.23, horizon - 91), (width * 0.62, horizon - 23),
                  (width, horizon - 78), (width, height), (0, height)], fill="#8f8d99")
    draw.polygon([(0, horizon + 16), (width * 0.32, horizon - 30), (width * 0.69, horizon + 4),
                  (width, horizon - 36), (width, height), (0, height)], fill="#546971")
    draw.polygon([(0, horizon + 78), (width * 0.55, horizon + 48), (width, horizon + 63),
                  (width, height), (0, height)], fill="#324f54")
    return image, draw


def person(draw, x, y, direction, coat, seconds, wave_at):
    phase = seconds - wave_at
    lift = max(0, min(1, phase / 0.36, (1.68 - phase) / 0.38))
    motion = math.sin(phase * 16) * lift
    skin = "#eab58d"
    draw.rounded_rectangle((x - 29, y + 20, x + 29, y + 107), radius=19, fill=coat)
    draw.line([(x - 21 * direction, y + 38), (x - 29 * direction, y + 77)], fill=coat, width=17)
    elbow = (x + direction * (28 + 18 * lift), y + 62 - 25 * lift)
    hand = (x + direction * (30 + 28 * lift + 9 * motion), y + 87 - 126 * lift)
    draw.line([(x + direction * 22, y + 39), elbow, hand], fill=coat, width=14, joint="curve")
    hx, hy = hand
    draw.ellipse((hx - 8, hy - 12, hx + 8, hy + 9), fill=skin)
    draw.ellipse((x - 25, y - 32, x + 25, y + 24), fill=skin)
    draw.pieslice((x - 28, y - 36, x + 27, y + 15), 180, 360, fill="#28313b")
    for eye in (x - 6 + 4 * direction, x + 9 + 4 * direction):
        draw.ellipse((eye - 2, y - 2, eye + 2, y + 2), fill="#28313b")
    draw.arc((x - 6, y + 4, x + 11, y + 14), 15, 165, fill="#814b4a", width=2)


def write_take(path, size, portrait=False):
    width, height = size
    y = 314 if portrait else 179
    x = 180 if portrait else 302
    ffmpeg = tool("ffmpeg")
    args = [ffmpeg, "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-", "-an",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        for frame in range(FPS * TAKE_SECONDS):
            image, draw = hillside(size, y + 54)
            person(draw, x, y, -1 if portrait else 1, "#92524f" if portrait else "#45707a",
                   frame / FPS, 4.20 if portrait else 1.45)
            encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise subprocess.CalledProcessError(encoder.returncode, args)


def write_score(path):
    rate = 24_000
    interval = 0.56
    notes = (261.63, 329.63, 392, 440, 392, 329.63, 293.66, 329.63)
    samples = array("h")
    for i in range(round(DEMO_SECONDS * rate)):
        seconds = i / rate
        step = int(seconds / interval)
        phase = seconds - step * interval
        envelope = min(1, phase / 0.025, (interval - phase) / 0.045) * math.exp(-5 * phase)
        angle = math.tau * notes[step % len(notes)] * phase
        samples.append(round(4500 * envelope * (math.sin(angle) + 0.25 * math.sin(2 * angle))))
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        audio.writeframes(samples.tobytes())


def write_reply_score(path):
    """A plucked call at the first wave, an answer at the second and a shared last chord."""
    rate = 24000
    mix = [0.0] * int(rate * DEMO_SECONDS)
    rng = random.Random(11)

    def pluck(at, midi, level, decay=4.0):
        start = round(at * rate)
        hz = 440 * 2 ** ((midi - 69) / 12)
        for i in range(min(len(mix) - start, round(rate * 6 / decay))):
            t = i / rate
            a = math.tau * hz * t
            env = min(1, t * 240) * math.exp(-decay * t)
            overtones = .44 * math.sin(a * 2.002) + .22 * math.sin(a * 3.006)
            mix[start+i] += level * env * (math.sin(a) + math.exp(-9*t) * overtones)

    def beat(n):
        return .075 + n * .34375

    # Alternate a thumbed bass and a light upstroke. Leave room for the final chord.
    for n, bass, chord in [(0, 43, (55, 59, 62)), (4, 40, (55, 59, 64)),
                           (8, 36, (55, 60, 64)), (12, 43, (55, 59, 62)),
                           (16, 45, (57, 60, 64)), (20, 38, (54, 57, 62))]:
        pluck(beat(n), bass, .46, 3.1)
        pluck(beat(n+2.65), bass+7, .21, 5)
        for k, note in enumerate(chord):
            pluck(beat(n)+k*.019, note, .14, 3.0)
            pluck(beat(n+1.99)+k*.013, note, .17, 9.0)
        for step in (0, 1.1, 2, 3.12):
            onset = round(rate * beat(n+step))
            for i in range(rate // 9):
                t = i / rate
                noise = rng.uniform(-1, 1) * (.11 if step == 2 else .035)
                kick = .43 * math.sin(math.tau * (57*t - .55*math.exp(-95*t))) if step == 0 else 0
                mix[onset+i] += min(1, t*500) * (noise*math.exp(-47*t) + kick*math.exp(-29*t))

    for step, note in [(2.2, 62), (3.2, 64), (4, 67), (5.1, 71), (6, 74), (7.65, 71),
                       (8, 69), (10, 67), (11.2, 64), (12, 71), (13.1, 74), (14, 79),
                       (15.65, 74), (16, 76), (18.1, 72), (19, 71), (20, 69),
                       (21.1, 67), (22, 66), (23.72, 62), (24, 69), (25.15, 66)]:
        pluck(beat(step), note, .32, 3.4)
    for k, note in enumerate((43, 50, 59, 62, 67, 74, 79)):
        pluck(9.0 + k*.038, note, .32 if k in (0, 4, 6) else .17, 1.75)

    delay = round(rate * .143)
    for i in range(delay, len(mix)):
        mix[i] += .13 * mix[i-delay]
    samples = array("h", (round(26000 * math.tanh(x)) for x in mix))
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        audio.writeframes(samples.tobytes())


def cut(at, follow_reply):
    portrait = {"source": "angle-b.mp4", "start": at, "duration": TAKE_SECONDS - at, "audio": "mute"}
    if follow_reply:
        portrait["framing"] = {"x": 0.5, "y": 0.5}
        portrait["note"] = "Cut to the returning wave while keeping the face and hand visible."
    return {
        "width": WIDE[0], "height": WIDE[1], "fps": FPS,
        "shots": [
            {"source": "angle-a.mp4", "duration": at, "audio": "mute"},
            portrait,
            {"source": "together.png", "duration": DEMO_SECONDS - TAKE_SECONDS, "audio": "mute"},
        ],
        "music": {"cues": [{"source": "reply.wav" if follow_reply else "score.wav", "at": 0, "start": 0,
                           "duration": DEMO_SECONDS, "gain_db": -4, "fade_out": 0.85}]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for demo sources and edit plans")
    output = parser.parse_args().output
    output.mkdir(parents=True)
    write_take(output / "angle-a.mp4", WIDE)
    write_take(output / "angle-b.mp4", PORTRAIT, portrait=True)
    image, draw = hillside(WIDE, 218)
    person(draw, 265, 174, 1, "#45707a", 8, 1.45)
    person(draw, 359, 178, -1, "#92524f", 8, 4.20)
    image.save(output / "together.png")
    write_score(output / "score.wav")
    write_reply_score(output / "reply.wav")
    for name, plan in (("before", cut(6.5, False)), ("after", cut(3.75, True))):
        (output / f"{name}.cut.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
