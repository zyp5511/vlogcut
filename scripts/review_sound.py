#!/usr/bin/env python3
"""Local time-aligned evidence for agents with or without audio input."""
import argparse
import csv
import json
import math
import operator
import statistics
import subprocess
import sys
from array import array
from pathlib import Path

from captions import parse_srt
from check_cut import scan_audio
from render import probe, tool

HZ = 16000
HOPS = 200  # 5 ms. Use both channels, so out-of-phase stereo doesn't vanish.


def duration(info):
    s = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    value = float((s or {}).get('duration') or info['format']['duration'])
    if not math.isfinite(value) or value <= 0:
        raise ValueError('Expected a positive media duration.')
    return value


def powers(ffmpeg, path, low=False):
    """Stream stereo PCM into 5 ms mean-square windows. Retain no decoded media."""
    cmd = [ffmpeg, '-nostdin', '-loglevel', 'error', '-i', str(path), '-map', '0:a:0']
    if low:
        cmd += ['-af', 'highpass=f=32,lowpass=f=130']
    cmd += ['-ar', str(HZ), '-ac', '2', '-f', 's16le', '-']
    result = []
    block = HZ // HOPS * 4
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while True:
            raw = proc.stdout.read(block)
            if not raw:
                break
            samples = array('h', raw)
            if sys.byteorder != 'little':
                samples.byteswap()
            result.append(sum(map(operator.mul, samples, samples)) / (len(samples) * 32768**2))
        if proc.wait():
            raise ValueError(f'Cannot decode {path.name}.')
    return result


def db(power):
    return round(10 * math.log10(max(1e-12, power)), 2)


def level(values):
    return db(sum(values) / len(values)) if values else None


def check_anchor(at, bass, source):
    row = dict(at=at, source=source, peak_s=None, offset_ms=None)
    i = round(at * HOPS)
    a = max(0, math.ceil((at - .2) * HOPS - .5))
    area = bass[a:math.floor((at + .2) * HOPS - .5) + 1]
    if not area:
        return row
    top = max(area)
    base = statistics.median(bass[max(0, i - 100):i + 101])
    contrast = db(top) - db(base)
    row.update(peak_dbfs=db(top), contrast_db=round(contrast, 2))
    if db(top) >= -55 and contrast >= 6:
        k = a + area.index(top)
        t = (k + 0.5) / HOPS
        row.update(peak_s=round(t, 4), offset_ms=round(1000 * (t - at), 2))
    return row


def read_lines(path, length):
    if path.suffix.casefold() in ('.srt', '.vtt'):
        rows = parse_srt(path)
    else:
        rows = []
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if not line.strip():
                continue
            a, b, text = line.split('\t', 2)
            if a.strip().lower() == 'start' and b.strip().lower() == 'end':
                continue
            rows.append(dict(start=float(a), end=float(b), text=text.strip()))
    for row in rows:
        if not 0 <= row['start'] < row['end'] <= length + .5 or not row['text']:
            raise ValueError('Use transcript timestamps in seconds relative to this exact export.')
    return sorted(rows, key=lambda r: r['start'])


def wav(ffmpeg, src, dest, start, length):
    subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-n', '-ss', str(start),
                    '-i', str(src), '-t', str(length), '-map', '0:a:0', '-ac', '1',
                    '-ar', '16000', '-c:a', 'pcm_s16le', str(dest)], check=True)


def draw_sheets(ffmpeg, movie, out, length, mix, music, low, anchors, lines, video):
    """One column per two seconds, all lanes on the same time scale."""
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont

    def font(size):
        try:
            return ImageFont.truetype('DejaVuSans.ttf', size)
        except OSError:
            try:
                return ImageFont.load_default(size=size)
            except TypeError:
                return ImageFont.load_default()

    pages = []
    for idx, left in enumerate(range(0, math.ceil(length), 20), 1):
        right = min(length, left + 20)
        width = 124
        x0 = 142
        def x(t):
            return x0 + round((t - left) * width / 2)

        img = Image.new('RGB', (1400, 540), '#101a24')
        d = ImageDraw.Draw(img)
        d.text((18, 13), f'{left:03d} - {right:06.2f} s    /    {movie.stem[:56]}', font=font(20), fill='#f0f4fb')
        d.text((18, 62), 'Picture', font=font(16), fill='#d5e2f3')
        d.text((18, 85), 'seconds', font=font(13), fill='#95a6bd')
        for i in range(left, math.ceil(right), 2):
            mid = min(i+1, (i+right)/2)
            if video:
                data = subprocess.check_output([ffmpeg, '-nostdin', '-v', 'error', '-ss', str(mid),
                    '-i', str(movie), '-map', '0:v:0', '-frames:v', '1', '-vf',
                    'scale=120:150:force_original_aspect_ratio=decrease', '-f', 'image2pipe', '-c:v', 'png', '-'])
                if data:
                    im = Image.open(BytesIO(data))
                    img.paste(im, (x(i)+(width-im.width)//2, 50+(150-im.height)//2))
            d.text((x(i)+4, 205), f'{mid:.1f}', font=font(14), fill='#d5e2f3')
            d.line((x(i),226,x(i),489), fill='#304154')
        series = [('Mix',mix,'#69e0ce'), ('Music stem',music,'#f1b761'),
                  ('Bass / '+('stem' if music else 'mix'),low,'#a9adff')]
        for j,(label,values,color) in enumerate(series):
            top = 230 + j*74
            d.text((18,top+6),label,font=font(15),fill=color)
            d.text((18,top+28),'-60 to 0 dBFS',font=font(12),fill='#98a9bf')
            if not values:
                d.text((x0+12,top+20),'No separate signal supplied',font=font(15),fill='#acb6c1')
                continue
            for px in range(x(right)-x0):
                a = left*HOPS + round(px*2*HOPS/width)
                b = left*HOPS + round((px+1)*2*HOPS/width)
                peak = max(values[a:b], default=0)
                height = round(max(0, min(60,60+db(peak))))
                if height:
                    d.line((x0+px,top+60-height,x0+px,top+60),fill=color)
        d.text((18,461),'Text ranges',font=font(15),fill='#d6dcec')
        for line in lines:
            a,b=max(left,line['start']),min(right,line['end'])
            if b>a:
                d.rectangle((x(a),462,x(b),480),fill='#53657b',outline='#101a24')
        for t in anchors:
            if left <= t < right:
                d.line((x(t),224,x(t),488),width=2,fill='#ff826e')
                d.polygon([(x(t)-6,224),(x(t)+6,224),(x(t),231)],fill='#ff826e')
        d.text((18,506),'Coral = picture event    /    Bars show peak 5 ms RMS. See timeline.tsv for words. Bass can include wind or crowd noise.',font=font(14),fill='#bccbdd')
        name = f'sound-{idx:03}.png'
        img.save(out/name)
        pages.append(name)
    return pages


def review(args):
    ffmpeg, ffprobe = tool('ffmpeg'), tool('ffprobe')
    movie, out = args.movie.resolve(strict=True), args.out
    if out.exists() or out.is_symlink():
        raise ValueError('Choose a new review directory.')
    info = probe(ffprobe, movie)
    length = duration(info)
    audible = any(s['codec_type'] == 'audio' for s in info['streams'])
    if any(not 0 <= t < length for t in args.anchor):
        raise ValueError('Anchor times must be inside the exported clip.')
    if args.music_stem:
        stem_info = probe(ffprobe, args.music_stem)
        if abs(duration(stem_info) - length) > .1:
            raise ValueError('Use an aligned music stem covering the movie from time zero.')
    lines = read_lines(args.transcript, length) if args.transcript else []
    out.mkdir(parents=True)
    notes = ['Signal measurements only. No listening, speech verification or taste judgement is implied.']
    if not audible:
        notes.append('No audio stream in the supplied media.')
    if args.asr_audio or args.mac_locale:
        if audible:
            wav(ffmpeg, movie, out/'speech.wav', 0, length)
            if args.mac_locale:
                try:
                    with (out/'speech.tsv').open('w', encoding='utf-8') as dest:
                        subprocess.run(['swift', str(Path(__file__).with_name('local_speech.swift')),
                                        str(out/'speech.wav'), args.mac_locale], stdout=dest, check=True)
                    lines = read_lines(out/'speech.tsv', length)
                except (OSError, subprocess.CalledProcessError, ValueError) as exc:
                    notes.append(f'Automatic transcription unavailable. {exc}')
    if not lines:
        notes.append('No transcript available. Speech and speaker identity are unknown.')
    else:
        notes.append('Treat text and phrase boundaries as unverified leads. Check the original before quoting.')
    audio = scan_audio(ffmpeg, ffprobe, movie)
    mix = powers(ffmpeg, movie) if audible else []
    music = powers(ffmpeg, args.music_stem) if args.music_stem else []
    source = 'music_stem' if args.music_stem else 'mix'
    low = powers(ffmpeg, args.music_stem or movie, True) if music or audible else []
    if not music:
        notes.append('No music stem. The mix includes other sounds. Music strength cannot be isolated.')
    anchors = [check_anchor(t, low, source) for t in args.anchor]
    notes.append('Low-frequency peaks within 200 ms are candidates, not identified beats. A positive offset is late.')
    rows = []
    for s in range(math.ceil(round(length, 5))):
        end = round(min(s + 1, length), 5)
        span = slice(s*HOPS, (s+1)*HOPS)
        text = ' / '.join(r['text'] for r in lines if r['start'] < end and r['end'] > s)
        rows.append(dict(start=s, end=end, mix_dbfs=level(mix[span]),
                         music_dbfs=level(music[span]), low_dbfs=level(low[span]), text=text))
    with (out/'timeline.tsv').open('w', encoding='utf-8', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=list(rows[0]), delimiter='\t')
        writer.writeheader()
        writer.writerows(rows)
    clips = []
    if args.clips and audible:
        starts = ([max(0, t - 4) for t in args.anchor] if args.anchor else
                  range(0, max(1, math.ceil(length - 1)), 9))
        for i, start in enumerate(starts):
            stop = min(length, start + 10)
            name = f'listen-{i+1:02}.wav'
            wav(ffmpeg, movie, out/name, start, stop-start)
            clips.append(dict(start=start, end=stop, file=name))
    sheets = []
    if args.sheets:
        try:
            sheets = draw_sheets(ffmpeg, movie, out, length, mix, music, low, args.anchor, lines,
                                 any(s['codec_type'] == 'video' for s in info['streams']))
        except (ImportError, OSError, subprocess.CalledProcessError) as exc:
            notes.append(f'Picture sheets unavailable. {exc}')
    report = dict(media=str(movie), duration=length, has_audio=audible, audio=audio,
                  music_stem=str(args.music_stem) if args.music_stem else None,
                  low_source=source, transcript=lines, transcript_source=str(args.transcript)
                  if args.transcript else ('local_asr' if args.mac_locale and lines else None),
                  notes=notes, anchors=anchors, timeline=rows, clips=clips, sheets=sheets)
    (out/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                              allow_nan=False)+'\n', encoding='utf-8')
    print(out/'report.json')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('movie', type=Path)
    p.add_argument('--out', type=Path, required=True, help='New review directory')
    p.add_argument('--music-stem', type=Path, help='Full-length aligned music-only audio, including gaps')
    p.add_argument('--anchor', action='append', type=float, default=[], help='Picture event in local seconds, repeatable')
    p.add_argument('--sheets', action='store_true', help='Draw filmstrips and signal plots with Pillow')
    p.add_argument('--clips', action='store_true', help='Save WAVs near marks, or the entire movie in overlapping 10 s chunks')
    p.add_argument('--asr-audio', action='store_true', help='Save mono 16 kHz speech.wav for external local ASR')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--transcript', type=Path, help='Local SRT or start seconds TAB end seconds TAB text')
    group.add_argument('--mac-locale', help='Optional macOS 26+ on-device recognition using an installed locale')
    try:
        review(p.parse_args())
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, IndexError) as exc:
        p.error(str(exc))


if __name__ == '__main__':
    main()
