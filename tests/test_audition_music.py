"""Exercise the music audition CLI and measure the audio in its exported preview."""
from array import array
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audition_music.py"


def _tone_onsets(path):
    pcm = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", path,
        "-ac", "1", "-ar", "8000", "-f", "s16le", "-",
    ])
    samples = array("h", pcm)
    if sys.byteorder == "big":
        samples.byteswap()
    # Measure 10 ms blocks. A relative threshold ignores AAC pre-echo and gain changes.
    peaks = [max(map(abs, samples[i:i + 80])) for i in range(0, len(samples), 80)]
    threshold = max(peaks, default=0) * 0.2
    return [i / 100 for i, peak in enumerate(peaks)
            if peak > threshold and (i == 0 or peaks[i - 1] <= threshold)]


class AuditionMusicTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tmp = Path(temp.name).resolve()
        self.rough = tmp / "rough.mp4"
        self.music = tmp / "song.wav"
        self.preview = tmp / "preview.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=24:d=6",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=6",
            "-c:v", "libx264", "-c:a", "aac", self.rough,
        ], check=True)
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
            "aevalsrc='0.3*sin(2*PI*660*t)*(between(t,1.5,1.6)+between(t,2.6,2.7))':s=24000:d=4",
            "-c:a", "pcm_s16le", self.music,
        ], check=True)

    def _audition(self, *sync):
        self.assertTrue(SCRIPT.is_file(), str(SCRIPT))
        return subprocess.run([
            sys.executable, SCRIPT, self.rough, self.music,
            "--window", "1", "5", "--cue", "2", "4.5", *sync, "--out", self.preview,
        ], capture_output=True, text=True, timeout=30)

    def test_first_sync_places_music_and_second_measures_drift(self):
        result = self._audition("--sync", "3", "1.5", "--sync", "4", "2.6")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        cue = report["cue"]
        self.assertEqual(cue["role"], "music")
        self.assertEqual(Path(cue["source"]).resolve(), self.music)
        self.assertEqual((cue["at"], cue["start"], cue["duration"]), (2, 0.5, 2.5))
        self.assertTrue(math.isfinite(cue["target_lufs"]))
        self.assertEqual(len(report["sync"]), 2)
        for point, expected in zip(report["sync"], (0, 100)):
            self.assertAlmostEqual(point["offset_ms"], expected, delta=0.01)

        duration = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=duration", "-of", "csv=p=0", self.preview,
        ])
        self.assertAlmostEqual(float(duration), 4, delta=0.05)
        # The second tone must remain 100 ms late, even after trimming the window.
        onsets = _tone_onsets(self.preview)
        self.assertEqual(len(onsets), 2, onsets)
        for onset, expected in zip(onsets, (2, 3.1)):
            self.assertAlmostEqual(onset, expected, delta=0.04)

    def test_tempo_closes_gap_without_retiming_picture(self):
        result = self._audition("--sync", "3", "1.5", "--sync", "4", "2.6", "--speed", "1.1")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["cue"]["start"], 0.4)
        self.assertEqual(report["cue"]["speed"], 1.1)
        self.assertEqual(report["sync"][1]["offset_ms"], 0)
        onsets = _tone_onsets(self.preview)
        self.assertEqual(len(onsets), 2)
        for onset, expected in zip(onsets, (2, 3)):
            self.assertAlmostEqual(onset, expected, delta=0.04)

    def test_tempo_cannot_exceed_source_span(self):
        result = self._audition("--sync", "3", "2.4", "--speed", "1.2")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.preview.exists())

    def test_picture_only_has_silence_outside_the_music(self):
        silent = self.rough.with_name("silent.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-i", self.rough, "-an",
                        "-c:v", "copy", silent], check=True)
        self.rough = silent
        result = self._audition("--sync", "3", "1.5")
        self.assertEqual(result.returncode, 0, result.stderr)
        onsets = _tone_onsets(self.preview)
        self.assertEqual(len(onsets), 2)
        self.assertAlmostEqual(onsets[0], 2, delta=0.04)

    def test_speed_with_multiband_ducking(self):
        plan = self.rough.with_name("plan.json")
        plan.write_text(json.dumps({"style": "editorial",
                                    "audio": {"auto_duck": True, "voice_carve_db": -3}}))
        result = self._audition("--sync", "3", "1.5", "--speed", "1.045", "--plan", plan)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertAlmostEqual(_tone_onsets(self.preview)[0], 2, delta=0.04)

    def test_rejects_negative_music_start(self):
        result = self._audition("--sync", "3", "0.5")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.preview.exists())

    def test_rejects_cue_past_end_of_music(self):
        result = self._audition("--sync", "3", "3")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.preview.exists())

    def test_preserves_existing_preview(self):
        self.preview.write_bytes(b"existing preview")
        result = self._audition("--sync", "3", "1.5")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.preview.read_bytes(), b"existing preview")


class MusicSearchTests(unittest.TestCase):
    def test_optional_variety_preserves_scores_and_fills_from_repeats(self):
        spec = importlib.util.spec_from_file_location('finder', SCRIPT.with_name('find_music.py'))
        finder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(finder)
        a, b, c, d = [
            dict(title=title, creator=artist, score=score)
            for title, artist, score in [('p', 'J Li', 9), ('q', 'j   LI ', 8),
                                          ('a', 'Duo', 7), ('s', 'Duo', 6)]
        ]
        tracks = [b, a, d, c]
        self.assertEqual(finder.shortlist(tracks, 2), [a, b])
        self.assertEqual(finder.shortlist(tracks, 3, True), [a, c, b])
