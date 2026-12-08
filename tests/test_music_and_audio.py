"""End-to-end tests for music analysis, bus mixing, sidechain ducking, looping, and audio QA."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def _write_wav(path, samples_float, sr=24000):
    arr = array("h", (max(-32767, min(32767, round(s * 32767))) for s in samples_float))
    if sys.byteorder == "big":
        arr.byteswap()
    with wave.open(str(path), "wb") as wf:
        wf.setparams((1, 2, sr, 0, "NONE", "not compressed"))
        wf.writeframes(arr.tobytes())


def _make_song(path, sr=24000, duration=24.0):
    n = int(sr * duration)
    beat_p = 0.5  # 120 BPM
    buf = [0.0] * n
    for i in range(n):
        t = i / sr
        phase = t % beat_p
        beat = int(t / beat_p) % 4
        if t < 4.0:
            amp = 0.08
        elif t < 10.0:
            amp = 0.22
        elif t < 18.0:
            amp = 0.45
        else:
            amp = 0.35 * max(0.0, (duration - 0.5 - t) / max(duration - 18.5, 1.0)) ** 1.6
        kick = (1.3 if beat == 0 else 0.7) * math.exp(-phase * 28.0) * math.sin(
            2 * math.pi * (55 + 90 * math.exp(-phase * 35)) * phase
        )
        chord = 0.35 * math.sin(2 * math.pi * 220 * t) + 0.25 * math.sin(2 * math.pi * 330 * t)
        lead = 0.4 * math.sin(2 * math.pi * 1100 * t) if 10.0 <= t < 18.0 else 0.0
        buf[i] = max(-0.95, min(0.95, amp * (0.6 * kick + chord + lead)))
    _write_wav(path, buf, sr=sr)
    return buf


def _make_speech_clip(tmp, name, speech_amp, speech_window, duration=6.0, sr=24000):
    wav = tmp / f"{name}.wav"
    s0, s1 = speech_window
    buf = []
    for i in range(int(sr * duration)):
        t = i / sr
        rumble = 0.06 * math.sin(2 * math.pi * 38 * t)
        sp = 0.0
        if s0 <= t <= s1:
            mod = 0.5 + 0.5 * math.sin(2 * math.pi * 5 * t)
            sp = speech_amp * mod * (0.6 * math.sin(2 * math.pi * 450 * t) + 0.4 * math.sin(2 * math.pi * 1150 * t))
        buf.append(rumble + sp)
    _write_wav(wav, buf, sr=sr)
    mp4 = tmp / f"{name}.mp4"
    subprocess.run([
        "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=0x335577:s=320x180:r=24:d={duration}",
        "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", str(mp4),
    ], check=True)
    return mp4


class MusicAndAudioTests(unittest.TestCase):
    def test_track_analysis_and_tail_splice_render(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            song_path = tmp / "song.wav"
            _make_song(song_path)
            _make_speech_clip(tmp, "c1", 0.55, (1.2, 3.8))
            _make_speech_clip(tmp, "c2", 0.14, (1.5, 4.2))

            track = json.loads(_run([
                sys.executable, str(SCRIPTS / "analyze_music.py"), "track",
                str(song_path), "--target-duration", "12.0", "--hook-at", "6.0", "--target-lufs", "-22",
            ]))
            self.assertIsNotNone(track["bpm_estimate"])
            self.assertLessEqual(abs(track["bpm_estimate"] - 120.0), 4.0)
            self.assertTrue(track["ending"]["has_natural_decay"])
            self.assertIn("tail_splice", track["target_plan"])
            self.assertIn("highlight", track)
            self.assertIn("hook_aligned", track["target_plan"])
            # Hook starts near the 10-18s chorus/peak section, so back-timing for 6.0s aligns cleanly.
            hook_plan = track["target_plan"]["hook_aligned"]
            self.assertAlmostEqual(
                hook_plan["at"] + (track["highlight"]["hook_start"] - hook_plan["start"]),
                6.0, delta=0.05,
            )

            rough_json = tmp / "rough.cut.json"
            rough_json.write_text(json.dumps({
                "width": 320, "height": 180, "fps": 24,
                "shots": [
                    {"source": "c1.mp4", "duration": 6.0, "audio": "keep"},
                    {"source": "c2.mp4", "duration": 6.0, "audio": "keep"},
                ],
            }))
            plan_speech = json.loads(_run([
                sys.executable, str(SCRIPTS / "analyze_music.py"), "speech", str(rough_json),
            ]))
            self.assertGreater(plan_speech["loudness_spread_lu"], 6.0)

            cues = track["target_plan"]["tail_splice"]["cues"]
            for cue in cues:
                cue["source"] = "song.wav"
            pol_json = tmp / "polished.cut.json"
            pol_json.write_text(json.dumps({
                "width": 320, "height": 180, "fps": 24,
                "style": "editorial",
                "music": {"cues": cues},
                "shots": [
                    {"source": "c1.mp4", "duration": 6.0, "audio": "keep",
                     "gain_db": plan_speech["shots"][0]["suggested_gain_db"]},
                    {"source": "c2.mp4", "duration": 6.0, "audio": "keep",
                     "gain_db": plan_speech["shots"][1]["suggested_gain_db"]},
                ],
            }))
            pol_mp4 = tmp / "polished.mp4"
            _run([sys.executable, str(SCRIPTS / "render.py"), str(pol_json), str(pol_mp4)])
            _run([sys.executable, str(SCRIPTS / "check_cut.py"), str(pol_json), str(pol_mp4), "--out", str(tmp / "rev")])
            report = json.loads((tmp / "rev/index.json").read_text())
            self.assertFalse(report["audio"]["clipping_risk"])
            self.assertLessEqual(abs(report["audio"]["loudness"]["integrated_lufs"] - (-15.0)), 1.5)
            self.assertLessEqual(report["audio"]["loudness"]["true_peak_dbfs"], -0.5)

    def test_seamless_loop_and_sidechain_ducking(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            sr = 24000
            drone = [0.25 * math.sin(2 * math.pi * 150 * i / sr) for i in range(sr * 4)]
            drone_path = tmp / "drone.wav"
            _write_wav(drone_path, drone, sr=sr)
            _make_speech_clip(tmp, "sp", 0.5, (2.0, 4.0))

            plan_json = tmp / "duck_loop.cut.json"
            plan_json.write_text(json.dumps({
                "width": 320, "height": 180, "fps": 24,
                "audio": {
                    "location_highpass_hz": 200,
                    "voice_carve_db": 0,
                    "auto_duck": {
                        "enabled": True, "depth_db": -9.0, "threshold_db": -28.0,
                        "attack_ms": 30, "release_ms": 400,
                    },
                    "master_limiter": True,
                },
                "music": {"cues": [{
                    "source": "drone.wav", "role": "music", "at": 0.0, "start": 0.0,
                    "duration": 6.0, "loop": True, "loop_crossfade": 0.5, "gain_db": 0,
                }]},
                "shots": [{"source": "sp.mp4", "duration": 6.0, "audio": "keep"}],
            }))
            out_mp4 = tmp / "duck_loop.mp4"
            _run([sys.executable, str(SCRIPTS / "render.py"), str(plan_json), str(out_mp4)])

            def band_db(t0, t1):
                raw = subprocess.check_output([
                    "ffmpeg", "-nostdin", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0),
                    "-i", str(out_mp4), "-af", "lowpass=f=200,aformat=channel_layouts=mono",
                    "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "8000", "-",
                ])
                s = array("h")
                s.frombytes(raw)
                if sys.byteorder == "big":
                    s.byteswap()
                rms = math.sqrt(sum((v / 32768.0) ** 2 for v in s) / max(len(s), 1))
                return 20.0 * math.log10(max(rms, 1e-6))

            before_db = band_db(0.5, 1.5)
            during_db = band_db(2.5, 3.5)
            after_db = band_db(4.8, 5.8)
            self.assertLessEqual(during_db - before_db, -5.0)
            self.assertLessEqual(abs(after_db - before_db), 1.5)

    def test_multiband_vocal_pocket_ducking_and_no_music_master(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            sr = 24000
            # Two-tone music: 120 Hz bass + 1600 Hz mid vocal-clash zone.
            music = [
                0.20 * math.sin(2 * math.pi * 120 * i / sr)
                + 0.20 * math.sin(2 * math.pi * 1600 * i / sr)
                for i in range(sr * 6)
            ]
            music_path = tmp / "twotone.wav"
            _write_wav(music_path, music, sr=sr)
            # Speech at 600 Hz (triggers 200-3500 Hz sidechain without overlapping 1600 Hz measurement band).
            sp_wav = tmp / "sp600.wav"
            sp_buf = [
                (0.45 * math.sin(2 * math.pi * 600 * i / sr) if 2.0 <= (i / sr) <= 4.0 else 0.0)
                for i in range(sr * 6)
            ]
            _write_wav(sp_wav, sp_buf, sr=sr)
            sp_mp4 = tmp / "sp600.mp4"
            subprocess.run([
                "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=0x223344:s=320x180:r=24:d=6",
                "-i", str(sp_wav), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(sp_mp4),
            ], check=True)

            plan_json = tmp / "mb.cut.json"
            plan_json.write_text(json.dumps({
                "width": 320, "height": 180, "fps": 24,
                "audio": {
                    "location_highpass_hz": 0,
                    "voice_carve_db": -5.0,
                    "auto_duck": {
                        "enabled": True, "depth_db": -7.0, "threshold_db": -28.0,
                        "attack_ms": 25, "release_ms": 350,
                    },
                    "master_limiter": True,
                },
                "music": {"cues": [{
                    "source": "twotone.wav", "role": "music", "at": 0.0, "start": 0.0,
                    "duration": 6.0, "gain_db": 0,
                }]},
                "shots": [{"source": "sp600.mp4", "duration": 6.0, "audio": "keep"}],
            }))
            scored_mp4 = tmp / "scored.mp4"
            _run([sys.executable, str(SCRIPTS / "render.py"), str(plan_json), str(scored_mp4)])

            def filtered_db(mp4, af, t0, t1):
                raw = subprocess.check_output([
                    "ffmpeg", "-nostdin", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0),
                    "-i", str(mp4), "-af", f"{af},aformat=channel_layouts=mono",
                    "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "8000", "-",
                ])
                s = array("h")
                s.frombytes(raw)
                if sys.byteorder == "big":
                    s.byteswap()
                rms = math.sqrt(sum((v / 32768.0) ** 2 for v in s) / max(len(s), 1))
                return 20.0 * math.log10(max(rms, 1e-6))

            bass_before = filtered_db(scored_mp4, "lowpass=f=220", 0.5, 1.5)
            bass_during = filtered_db(scored_mp4, "lowpass=f=220", 2.5, 3.5)
            mid_before = filtered_db(scored_mp4, "bandpass=f=1600:t=q:w=4", 0.5, 1.5)
            mid_during = filtered_db(scored_mp4, "bandpass=f=1600:t=q:w=4", 2.5, 3.5)
            mid_after = filtered_db(scored_mp4, "bandpass=f=1600:t=q:w=4", 4.8, 5.8)

            bass_drop = bass_during - bass_before
            mid_drop = mid_during - mid_before
            # Vocal mid-band must duck significantly deeper than the bass warmth band, then recover cleanly.
            self.assertLess(mid_drop, bass_drop - 2.0)
            self.assertLessEqual(abs(mid_after - mid_before), 1.5)

            # Verify --no-music strips the music cue while keeping speech audible.
            platform_mp4 = tmp / "platform.mp4"
            _run([sys.executable, str(SCRIPTS / "render.py"), str(plan_json), str(platform_mp4), "--no-music"])
            no_music_bass = filtered_db(platform_mp4, "lowpass=f=220", 0.5, 1.5)
            no_music_speech = filtered_db(platform_mp4, "bandpass=f=600:t=q:w=3", 2.5, 3.5)
            self.assertLess(no_music_bass, -55.0)
            self.assertGreater(no_music_speech, -20.0)

    def test_find_music_vibe_aliases_and_filtering(self):
        sys.path.insert(0, str(SCRIPTS))
        import find_music
        self.assertEqual(find_music._resolve_vibe("治愈", None), "airy")
        self.assertEqual(find_music._resolve_vibe("胶片", None), "film")
        self.assertEqual(find_music._resolve_vibe("环境音", None), "ambience")

        preset = find_music.VIBE_PRESETS["airy"]
        good = {
            "title": "Morning Piano", "duration": 150000, "license": "by",
            "url": "https://example.com/a.mp3",
            "tags": [{"name": "instrumental"}, {"name": "peaceful"}, {"name": "piano"}],
            "genres": ["ambient"],
        }
        bad_holiday = {
            "title": "Merry Christmas Jingle", "duration": 120000, "license": "cc0",
            "url": "https://example.com/b.mp3",
            "tags": [{"name": "instrumental"}], "genres": [],
        }
        bad_ukulele = {
            "title": "Happy Corporate Ukulele", "duration": 120000, "license": "cc0",
            "url": "https://example.com/c.mp3",
            "tags": [{"name": "instrumental"}], "genres": [],
        }
        self.assertGreater(find_music._score_candidate(good, preset, "", False), 8.0)
        self.assertIsNone(find_music._score_candidate(bad_holiday, preset, "", False))
        self.assertIsNone(find_music._score_candidate(bad_ukulele, preset, "", False))

    def test_declarative_jl_cut_denoise_and_room_tone_tail(self):
        import random
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            sr = 24000
            # Create a 6s source clip with audible tone throughout + light hiss so we can verify
            # J-cut pre-lap, L-cut post-lap, room_tone_tail, and afftdn denoise.
            rng = random.Random(42)
            wav = tmp / "talk.wav"
            buf = [
                0.28 * math.sin(2 * math.pi * 520 * i / sr) + 0.015 * rng.uniform(-1.0, 1.0)
                for i in range(sr * 6)
            ]
            _write_wav(wav, buf, sr=sr)
            talk_mp4 = tmp / "talk.mp4"
            subprocess.run([
                "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=0x2a4d69:s=320x180:r=24:d=6",
                "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(talk_mp4),
            ], check=True)
            still = tmp / "photo.jpg"
            Image.new("RGB", (320, 180), (210, 195, 175)).save(still, quality=92)

            # Shot 1: still (2.0s)
            # Shot 2: talk.mp4 [start=1.5, dur=2.0], J-cut audio_in=-0.8 (audio starts at 1.2s),
            #         L-cut audio_out=0.9 (audio carries to 4.9s over Shot 3 still!)
            # Shot 3: still (2.0s)
            # Shot 4: talk.mp4 [start=1.0, dur=1.5], no explicit audio_out, followed by Shot 5 card
            #         -> room_tone_tail=0.9 carries soft tail into Shot 5 card (7.5s..8.4s).
            plan_json = tmp / "jl.cut.json"
            plan_json.write_text(json.dumps({
                "width": 320, "height": 180, "fps": 24,
                "audio": {
                    "location_highpass_hz": 85,
                    "location_denoise": "light",
                    "room_tone_tail": 0.9,
                    "master_limiter": True,
                },
                "shots": [
                    {"source": "photo.jpg", "duration": 2.0, "audio": "mute"},
                    {"source": "talk.mp4", "start": 1.5, "duration": 2.0, "audio": "keep",
                     "audio_in": -0.8, "audio_out": 0.9},
                    {"source": "photo.jpg", "duration": 2.0, "audio": "mute"},
                    {"source": "talk.mp4", "start": 1.0, "duration": 1.5, "audio": "keep"},
                    {"card": {"title": "Fin"}, "duration": 1.5},
                ],
            }))
            out_mp4 = tmp / "jl.mp4"
            _run([sys.executable, str(SCRIPTS / "render.py"), str(plan_json), str(out_mp4)])

            def window_db(t0, t1):
                raw = subprocess.check_output([
                    "ffmpeg", "-nostdin", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0),
                    "-i", str(out_mp4), "-af", "aformat=channel_layouts=mono",
                    "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "8000", "-",
                ])
                s = array("h")
                s.frombytes(raw)
                if sys.byteorder == "big":
                    s.byteswap()
                rms = math.sqrt(sum((v / 32768.0) ** 2 for v in s) / max(len(s), 1))
                return 20.0 * math.log10(max(rms, 1e-6))

            # Early Shot 1 (0.1..0.9s) is silent; J-cut region (1.3..1.9s) is audible!
            self.assertLess(window_db(0.1, 0.9), -55.0)
            self.assertGreater(window_db(1.3, 1.9), -24.0)
            # L-cut region over Shot 3 still (4.1..4.7s) is audible, then quiet (5.2..5.8s).
            self.assertGreater(window_db(4.1, 4.7), -24.0)
            self.assertLess(window_db(5.2, 5.8), -55.0)
            # room_tone_tail carries soft audio into Shot 5 card (7.6..8.1s), then fades out (8.6..8.9s).
            self.assertGreater(window_db(7.6, 8.1), -38.0)
            self.assertLess(window_db(8.6, 8.9), -55.0)

    def test_cross_module_integration_pipeline(self):
        import xml.etree.ElementTree as ET
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            song_path = tmp / "song.wav"
            _make_song(song_path, duration=14.0)
            sfx_path = tmp / "chime.wav"
            _write_wav(sfx_path, [0.22 * math.sin(2 * math.pi * 880 * i / 24000) for i in range(24000)], sr=24000)
            _make_speech_clip(tmp, "scene", 0.45, (0.5, 4.8), duration=6.0)
            insert_img = tmp / "archival.jpg"
            Image.new("RGB", (400, 300), (180, 165, 140)).save(insert_img, quality=92)
            srt_path = tmp / "dialogue.srt"
            srt_path.write_text(
                "1\n00:00:01,500 --> 00:00:04,500\nCross-cut subtitle line\n",
                encoding="utf-8",
            )

            plan_json = tmp / "integrated.cut.json"
            plan_json.write_text(json.dumps({
                "width": 320, "height": 180, "fps": 24,
                "style": "editorial",
                "subtitles": "dialogue.srt",
                "music": {"cues": [
                    {"source": "song.wav", "role": "music", "at": 0.0, "start": 2.0,
                     "duration": 6.5, "target_lufs": -22, "fade_out": 0.6},
                    {"source": "chime.wav", "role": "sfx", "at": 1.2, "start": 0.0,
                     "duration": 0.6, "gain_db": -6},
                ]},
                "shots": [
                    {"card": {"title": "Chapter 1", "subtitle": "SANTA CRUZ"}, "duration": 1.5},
                    {"source": "scene.mp4", "start": 1.0, "duration": 3.0, "speed": 1.25,
                     "audio": "keep", "audio_in": -0.5, "audio_out": 0.6,
                     "insert": {"source": "archival.jpg", "label": "1924 Wharf", "credit": "Public Domain",
                                "at": 0.4, "duration": 1.8}},
                    {"card": {"title": "End"}, "duration": 2.0},
                ],
            }))

            # 1. analyze_music.py speech must handle card + speed cleanly without crashing.
            speech_report = json.loads(_run([
                sys.executable, str(SCRIPTS / "analyze_music.py"), "speech", str(plan_json),
            ]))
            self.assertEqual(len(speech_report["shots"]), 3)
            self.assertTrue(speech_report["shots"][0]["source"].startswith("card("))
            self.assertIsNotNone(speech_report["shots"][1].get("source_lufs"))

            # 2. export_fcpxml.py must handle card + insert + subtitles + role mapping + J/L-cut cleanly.
            fcpxml_out = tmp / "integrated.fcpxml"
            _run([sys.executable, str(SCRIPTS / "export_fcpxml.py"), str(plan_json), str(fcpxml_out)])
            root = ET.parse(fcpxml_out).getroot()
            roles = {el.attrib.get("audioRole") for el in root.findall(".//asset-clip") if "audioRole" in el.attrib}
            self.assertIn("music", roles)
            self.assertIn("effects", roles)
            self.assertIn("dialogue", roles)
            marker_vals = [el.attrib.get("value", "") for el in root.findall(".//marker")]
            self.assertTrue(any("[SUB] Cross-cut subtitle line" in v for v in marker_vals))

            # 3. Full render, --no-music platform master, and check_cut.py all succeed.
            full_mp4 = tmp / "full.mp4"
            nomusic_mp4 = tmp / "platform.mp4"
            _run([sys.executable, str(SCRIPTS / "render.py"), str(plan_json), str(full_mp4)])
            _run([sys.executable, str(SCRIPTS / "render.py"), str(plan_json), str(nomusic_mp4), "--no-music"])
            _run([sys.executable, str(SCRIPTS / "check_cut.py"), str(plan_json), str(full_mp4), "--out", str(tmp / "rev")])
            report = json.loads((tmp / "rev/index.json").read_text())
            self.assertFalse(report["audio"]["clipping_risk"])


if __name__ == "__main__":
    unittest.main()
