"""Black-box checks of the sound review report with synthetic mono drum hits."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_sound.py"


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args], check=True)


class ReviewSoundTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tmp = Path(temp.name)
        self.video = tmp / "picture.mp4"
        self.movie = tmp / "movie.mp4"
        self.stem = tmp / "music.wav"
        self.out = tmp / "review"
        _ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=160x90:r=24:d=4",
                "-an", "-c:v", "libx264", self.video)
        _ffmpeg("-f", "lavfi", "-i",
                "aevalsrc='0.8*sin(2*PI*80*t)*(between(t,0.96,1.04)+between(t,2.96,3.04))':s=24000:d=4",
                "-ac", "1", "-c:a", "pcm_s16le", self.stem)
        # Delaying only the mix makes it possible to tell which track supplied a peak.
        _ffmpeg("-i", self.video, "-i", self.stem, "-af", "adelay=150", "-t", "4",
                "-c:v", "copy", "-c:a", "aac", "-ac", "1", self.movie)

    def _run(self, movie, *args):
        self.assertTrue(SCRIPT.is_file(), str(SCRIPT))
        return subprocess.run([sys.executable, SCRIPT, movie, "--out", self.out, *args],
                              text=True, capture_output=True, timeout=30)

    def _report(self, movie, *args):
        result = self._run(movie, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.out / "timeline.tsv").read_text().strip())
        report = json.loads((self.out / "report.json").read_text())
        intervals = [(row["start"], row["end"]) for row in report["timeline"]]
        self.assertEqual(intervals, [(0, 1), (1, 2), (2, 3), (3, 4)])
        return report

    def _check_peak(self, report, at, source, expected):
        anchor = next(row for row in report["anchors"] if row["at"] == at)
        self.assertEqual(anchor["source"], source)
        if expected is None:
            self.assertIsNone(anchor["peak_s"])
            self.assertIsNone(anchor["offset_ms"])
        else:
            self.assertAlmostEqual(anchor["peak_s"], expected, delta=0.065)
            self.assertAlmostEqual(anchor["offset_ms"], (expected - at) * 1000, delta=65)

    def test_aligned_stem_and_transcript(self):
        transcript = self.out.parent / "speech.tsv"
        transcript.write_text("0.35\t1.20\t出发了。\n2.45\t3.65\t好漂亮！\n", encoding="utf-8")
        report = self._report(self.movie, "--music-stem", self.stem, "--transcript", transcript,
                              "--anchor", "0.9", "--anchor", "2", "--anchor", "3.1")
        self.assertIs(report["has_audio"], True)
        lines = [(row["start"], row["end"], row["text"]) for row in report["transcript"]]
        self.assertEqual(lines, [(0.35, 1.2, "出发了。"), (2.45, 3.65, "好漂亮！")])
        self.assertLess(report["timeline"][1]["music_dbfs"], 0)
        self._check_peak(report, 0.9, "music_stem", 1)
        self._check_peak(report, 2, "music_stem", None)
        self._check_peak(report, 3.1, "music_stem", 3)

    def test_mix_only(self):
        report = self._report(self.movie, "--anchor", "1.1", "--anchor", "2")
        self.assertIs(report["has_audio"], True)
        self.assertEqual(report["transcript"], [])
        self.assertLess(report["timeline"][1]["mix_dbfs"], 0)
        for row in report["timeline"]:
            self.assertIsNone(row["music_dbfs"])
        self._check_peak(report, 1.1, "mix", 1.15)
        self._check_peak(report, 2, "mix", None)

    def test_no_audio_stream(self):
        report = self._report(self.video)
        self.assertIs(report["has_audio"], False)
        for row in report["timeline"]:
            self.assertIsNone(row["mix_dbfs"])
            self.assertIsNone(row["music_dbfs"])

    def test_rejects_mismatched_stem_duration(self):
        short = self.out.parent / "short.wav"
        _ffmpeg("-i", self.stem, "-t", "3.8", short)
        self.assertNotEqual(self._run(self.movie, "--music-stem", short).returncode, 0)

    def test_protects_existing_output(self):
        self.out.mkdir()
        existing = self.out / "report.json"
        existing.write_text("previous report")
        self.assertNotEqual(self._run(self.movie).returncode, 0)
        self.assertEqual(existing.read_text(), "previous report")

    def test_render_and_audition_export_the_aligned_post_duck_music(self):
        folder = self.out.parent
        plan = folder / 'plan.json'
        plan.write_text(json.dumps({
            'width': 160, 'height': 90, 'fps': 24, 'style': 'editorial',
            'shots': [{'source': self.movie.name, 'duration': 4, 'audio': 'keep'}],
            'music': {'cues': [{'role': 'music', 'source': self.stem.name, 'at': .5,
                                'start': 0, 'duration': 3.5, 'target_lufs': -22}]}
        }))
        for name, opts in [
            ('render', [plan, folder/'full.mp4']),
            ('audition_music', [self.movie, self.stem, '--plan', plan, '--window', '0', '4',
                                '--cue', '0.5', '4', '--sync', '1.5', '1',
                                '--out', folder/'preview.mp4'])
        ]:
            with self.subTest(name=name):
                stem = folder / (name+'.wav')
                cmd = [sys.executable, SCRIPT.with_name(name+'.py'), *opts, '--music-stem', stem]
                run = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.out = folder / (name+'-checks')
                report = self._report(self.movie, '--music-stem', stem, '--anchor', '1.5',
                                      '--anchor', '3.5', '--anchor', '1.15')
                self._check_peak(report, 1.5, 'music_stem', 1.5)
                self._check_peak(report, 3.5, 'music_stem', 3.5)
                self._check_peak(report, 1.15, 'music_stem', None)

    def test_timecoded_clip_and_imported_caption(self):
        srt = self.out.parent / 'caption.srt'
        srt.write_text('1\n00:00:00,700 --> 00:00:01,200\n看这边\n', encoding='utf-8')
        report = self._report(self.movie, '--transcript', srt, '--anchor', '1', '--clips')
        self.assertEqual(report['timeline'][0]['text'], '看这边')
        self.assertEqual(report['timeline'][1]['text'], '看这边')
        self.assertFalse(report['timeline'][2]['text'])
        self.assertTrue((self.out / report['clips'][0]['file']).is_file())
