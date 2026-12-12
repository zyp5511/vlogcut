#!/usr/bin/env python3
"""Try a music phrase against an unscored cut without changing the picture edit."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from finish import cue_options, number, stem_output
from render import probe, tool
from styles import resolve_style


def stream_length(info, kind):
    stream = next((s for s in info['streams'] if s['codec_type'] == kind), None)
    if not stream:
        raise ValueError(f'Missing {kind} stream.')
    value = stream.get('duration') or info.get('format', {}).get('duration')
    if not value or value == 'N/A':
        raise ValueError(f'Unknown {kind} duration.')
    return number(float(value), 'duration')


def placement(window, cue, sync, video_length, track_length, speed=1.0):
    """The first pair sets the source in-point. Other pairs never retime the edit."""
    left, right = window
    at, end = cue
    for t in [left, right, at, end, *(v for pair in sync for v in pair)]:
        number(t, 'time in seconds')
    if not 0 <= left <= at < end <= right <= video_length + 0.000001:
        raise ValueError('Fit the cue inside the preview window and the window inside the rough cut.')
    if not 0.25 <= number(speed, 'speed') <= 8.0:
        raise ValueError('Use a positive cue speed from 0.25 to 8.')
    picture, sound = sync[0]
    start = round(sound - (picture - at) * speed, 6)
    duration = round(end - at, 6)
    if start < 0 or start + duration * speed > track_length + 0.000001:
        raise ValueError('Insufficient music before or after this accent. Pick another phrase or shorten the cue.')
    marks = []
    for picture, sound in sync:
        if not (at <= picture < end and 0 <= sound < track_length):
            raise ValueError('Picture marks belong in the cue and sound marks in the source.')
        lands = at + (sound - start) / speed
        marks.append(dict(picture=picture, source=sound, lands_at=round(lands, 6),
                          offset_ms=round((lands - picture) * 1000, 3),
                          in_cue=start <= sound < start + duration * speed))
    return start, duration, marks


def audition(args):
    ffmpeg, ffprobe = tool('ffmpeg'), tool('ffprobe')
    rough, track = (p.resolve(strict=True) for p in (args.rough, args.music))
    if args.out.suffix.lower() != '.mp4' or args.out.exists() or args.out.is_symlink():
        raise ValueError('Choose a new .mp4 path for this audition.')
    movie = probe(ffprobe, rough)
    length = stream_length(movie, 'video')
    music_length = stream_length(probe(ffprobe, track), 'audio')
    start, duration, marks = placement(args.window, args.cue, args.sync, length, music_length, args.speed)
    left, right = args.window
    at = args.cue[0]
    span = round(right - left, 6)
    fades = [number(x, 'fade duration') for x in (args.fade_in, args.fade_out)]
    if min(fades) < 0 or sum(fades) > duration:
        raise ValueError('Choose nonnegative fades that fit inside the cue.')
    cue = dict(source=str(track), role='music', at=at, start=start, duration=duration,
               target_lufs=args.target_lufs, fade_in=args.fade_in, fade_out=args.fade_out,
               fade_curve='qsin')
    if args.speed != 1.0:
        cue['speed'] = args.speed
    local = dict(cue, at=round(at - left, 6))
    cfg = {'master_limiter': True, 'true_peak_db': -2, 'auto_duck': {'enabled': True}}
    if args.plan:
        plan = json.loads(args.plan.read_text(encoding='utf-8'))
        if not isinstance(plan, dict):
            raise ValueError('The cut plan must be an object.')
        cfg = resolve_style(plan)['audio']
    # Only the picture input is windowed. Music still uses full source time.
    has_audio = any(s['codec_type'] == 'audio' for s in movie['streams'])
    stem = stem_output(args.music_stem)
    options = cue_options([local], [track], span, [music_length], ffmpeg=ffmpeg,
                          audio_cfg=cfg, has_location_audio=has_audio, split_music=bool(stem))
    picture = ['-ss', str(left), '-t', str(span), '-i', str(rough)]
    if not has_audio:
        # Supply the mixer's base track at input 0, the cue at 1 and picture at 2.
        base = ['-f', 'lavfi', '-t', str(span), '-i', 'anullsrc=r=48000:cl=stereo']
        pos = options.index('-filter_complex')
        options[options.index('0:v:0')] = '2:v:0'
        options = [*options[:pos], *picture, *options[pos:]]
        picture = base
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        preview = Path(tmp) / 'preview.mp4'
        subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-n', *picture, *options,
                        '-t', str(span), '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
                        '-movflags', '+faststart', str(preview), *stem], check=True)
        # Publish only a complete render, without overwriting an existing audition.
        with args.out.open('xb') as out, preview.open('rb') as src:
            shutil.copyfileobj(src, out)
    return {'preview': str(args.out.resolve()), 'window': args.window, 'cue': cue, 'sync': marks}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rough', type=Path, help='Unscored rough cut with location sound')
    p.add_argument('music', type=Path, help='Local music file')
    for name in ('window', 'cue'):
        p.add_argument('--' + name, type=float, nargs=2, required=True, metavar=('FROM', 'TO'),
                       help='Absolute start and end seconds on the rough cut')
    p.add_argument('--sync', nargs=2, type=float, action='append', required=True,
                   metavar=('PICTURE', 'SOUND'), help='Timeline and source seconds. First pair aligns, repeats check drift.')
    p.add_argument('--target-lufs', type=float, default=-22)
    p.add_argument('--speed', type=float, default=1.0, help='Pitch-preserving music tempo multiplier, e.g. 1.02')
    p.add_argument('--fade-in', type=float, default=0.18)
    p.add_argument('--fade-out', type=float, default=0.4)
    p.add_argument('--plan', type=Path, help='Optional cut.json for the audio mixing settings only')
    p.add_argument('--music-stem', type=Path, help='New music-only review WAV aligned to the preview')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    try:
        print(json.dumps(audition(args), ensure_ascii=False, indent=2, allow_nan=False))
    except subprocess.CalledProcessError as exc:
        p.error(f"{exc.cmd[0]} exited with code {exc.returncode}")
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == '__main__':
    main()
