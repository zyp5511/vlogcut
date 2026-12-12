"""End-to-end regression suite for vlogcut rendering, styling, review, preparation, and export."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from styles import STYLE_PRESETS, grade_filters, resolve_matte, resolve_style


class VlogcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="vlogcut-test-")
        cls.work = Path(cls._tmp.name)
        cls.demo = cls.work / "demo"
        subprocess.run([sys.executable, str(ROOT / "examples/wave_demo.py"), str(cls.demo)], check=True)
        # Create a clip with audio track for speed/audio edge fade tests.
        cls.audio_clip = cls.demo / "angle-a-audio.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-i", str(cls.demo / "angle-a.mp4"), "-i", str(cls.demo / "score.wav"),
            "-shortest", "-c:v", "copy", "-c:a", "aac", str(cls.audio_clip),
        ], check=True)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _run_script(self, name, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / name), *map(str, args)],
            check=True, capture_output=True, text=True,
        )

    def test_styles_validation_and_composition(self):
        for name in STYLE_PRESETS:
            resolved = resolve_style({"style": name})
            self.assertIn("matte", resolved)
            self.assertIn("grade", resolved)
            self.assertIn("caption_style", resolved)
            resolve_matte(resolved["matte"])
            self.assertIsInstance(grade_filters(resolved["grade"]), list)
        custom = resolve_style({
            "style": "airy",
            "grade": {"preset": "film", "grain": 0, "brightness": 0.04},
            "matte": {"type": "frame", "color": "#ece8e0", "margin": 0.06},
        })
        self.assertEqual(resolve_matte(custom["matte"])["color"], "#ece8e0")
        self.assertTrue(any(f.startswith("eq=") for f in grade_filters(custom["grade"])))
        with self.assertRaises(ValueError):
            resolve_style({"style": "nonexistent"})

    def test_backward_compat_demo_and_check_cut(self):
        for name in ("before", "after"):
            mp4 = self.work / f"{name}.mp4"
            self._run_script("render.py", self.demo / f"{name}.cut.json", mp4)
            self.assertTrue(mp4.is_file())
            self._run_script("check_cut.py", self.demo / f"{name}.cut.json", mp4,
                             "--out", self.work / f"check-{name}")

    def test_review_single_take_through_last_frame(self):
        plan = {"width": 320, "height": 180, "fps": 24,
                "shots": [{"source": "angle-a-audio.mp4", "duration": 1.0}]}
        pfile = self.demo / "single.cut.json"
        pfile.write_text(json.dumps(plan), encoding="utf-8")
        movie = self.work / "single.mp4"
        review = self.work / "check-single"
        self._run_script("render.py", pfile, movie)
        self._run_script("check_cut.py", pfile, movie, "--out", review)
        report = json.loads((review / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(report["cuts"], [])
        frames = report["ending_frames"]
        self.assertEqual([frames[key]["frame_index"] for key in ("start", "middle", "last")],
                         [0, 11, 23])
        for frame in frames.values():
            self.assertTrue((review / frame["image"]).is_file())
        self.assertAlmostEqual(frames["last"]["seconds"], 23 / 24, places=4)

    def test_speed_pan_collage_and_custom_taste_render(self):
        plan = {
            "width": 640, "height": 360, "fps": 24,
            "aesthetic": {"name": "Test Custom Look", "notes": "Pan + slow-mo + diptych"},
            "style": "airy",
            "shots": [
                {
                    "source": "angle-a-audio.mp4", "start": 0.5, "duration": 2.0, "speed": 0.5,
                    "audio": "keep",
                    "framing": {"x": 0.15, "y": 0.5, "to": [0.85, 0.5], "zoom": [1.0, 1.08], "inset": True},
                    "caption": {"text": "慢动作摇镜", "subtext": "0.5X PAN", "role": "location", "at": 0.15, "duration": 1.6},
                },
                {
                    "source": "angle-a-audio.mp4", "start": 0.0, "duration": 1.5, "speed": 2.0,
                    "audio": "keep",
                    "transition_in": {"type": "dip_warm", "duration": 0.375},
                    "caption": {"text": "二倍速推进", "role": "dialogue", "style": "subtitle", "at": 0.2, "duration": 1.0},
                },
                {
                    "collage": {
                        "sources": [
                            {"source": "angle-a.mp4", "start": 1.0, "framing": {"x": 0.5, "y": 0.5}},
                            {"source": "together.png", "framing": {"x": 0.5, "y": 0.5, "zoom": [1.0, 1.05]}},
                        ],
                        "layout": "side-by-side",
                        "gap": 0.025,
                    },
                    "duration": 2.0,
                    "transition_in": {"type": "dissolve", "duration": 0.375},
                    "caption": {"text": "2026.12.08", "role": "date", "style": "stamp", "at": 0.2, "duration": 1.5},
                },
            ],
            "music": {"cues": [{"source": "score.wav", "at": 0, "start": 0, "duration": 4.75, "gain_db": -8}]},
        }
        pfile = self.demo / "rich.cut.json"
        mp4 = self.work / "rich.mp4"
        pfile.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        self._run_script("render.py", pfile, mp4)
        self._run_script("check_cut.py", pfile, mp4, "--out", self.work / "check-rich")
        report = json.loads((self.work / "check-rich/index.json").read_text(encoding="utf-8"))
        closing = report["ending_frames"]
        last_cut = report["cuts"][-1]
        self.assertEqual(closing["start"], last_cut["frames"]["after"])
        self.assertGreater(closing["middle"]["seconds"], closing["start"]["seconds"])
        self.assertEqual(closing["last"]["frame_index"], report["frames"] - 1)
        self.assertEqual(closing["last"]["frame_index"] - closing["start"]["frame_index"] + 1,
                         2 * plan["fps"] - last_cut["overlap_frames"])

        # Export to FCPXML and validate structure
        fcpxml = self.work / "rich.fcpxml"
        self._run_script("export_fcpxml.py", pfile, fcpxml)
        tree = ET.parse(fcpxml)
        root = tree.getroot()
        self.assertEqual(root.tag, "fcpxml")
        self.assertEqual(root.attrib.get("version"), "1.10")
        clips = root.findall(".//spine/asset-clip")
        self.assertEqual(len(clips), 3)
        self.assertTrue(len(root.findall(".//timeMap")) >= 2)
        self.assertTrue(len(root.findall(".//marker")) >= 3)

    def test_preview_styles_lookbook(self):
        custom = self.work / "custom_look.json"
        custom.write_text(json.dumps({
            "aesthetic": {"name": "Nordic Slate"},
            "matte": {"type": "frame", "color": "#1c2228", "margin": 0.05},
            "grade": {"contrast": 1.06, "saturation": 0.85, "warmth": -0.05, "vignette": 0.22},
            "caption_style": {"style": "minimal", "font_role": "serif", "position": "top-left", "color": "#f1f4f6"},
        }), encoding="utf-8")
        out = self.work / "lookbook.png"
        self._run_script("preview_styles.py", self.demo / "angle-a.mp4",
                         "--at", "1.0", "--custom", custom,
                         "--title", "圣克鲁兹", "--subtext", "FRIDAY · DUSK", "--out", out)
        self.assertTrue(out.is_file())
        self.assertGreater(out.stat().st_size, 5000)

    def test_prepare_hdr_and_review_metadata(self):
        hdr_src = self.work / "raw_hdr"
        hdr_src.mkdir()
        hdr_clip = hdr_src / "clip_hlg.mov"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=s=320x180:d=1.2:r=60",
            "-pix_fmt", "yuv420p10le", "-c:v", "libx265",
            "-x265-params", "colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc",
            "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc",
            "-tag:v", "hvc1", str(hdr_clip),
        ], check=True)
        # 1. review.py should detect HDR, 60fps, landscape, and exposure stats cleanly
        rev_out = self.work / "review_hdr"
        self._run_script("review.py", hdr_src, "--out", rev_out)
        rows = json.loads((rev_out / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["is_hdr"])
        self.assertEqual(rows[0]["orientation"], "landscape")
        self.assertAlmostEqual(rows[0]["fps"], 60.0, delta=1.0)
        self.assertIn("luma_mean", rows[0])
        self.assertIn(rows[0]["exposure"], ("dark", "normal", "bright"))

        # 2. prepare.py should tone-map the HDR clip into a renderable SDR copy
        prep_out = self.work / "prepared"
        self._run_script("prepare.py", hdr_src, "--out", prep_out)
        manifest = json.loads((prep_out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 1)
        self.assertTrue(manifest[0]["action"].startswith("hdr-to-sdr"))
        sdr_clip = prep_out / manifest[0]["working"]
        self.assertTrue(sdr_clip.is_file())
        # Verify render.py accepts the tone-mapped SDR clip without error
        plan_file = prep_out / "sdr_test.cut.json"
        plan_file.write_text(json.dumps({
            "width": 320, "height": 180, "fps": 30,
            "shots": [{"source": sdr_clip.name, "duration": 1.0, "audio": "mute"}],
        }), encoding="utf-8")
        self._run_script("render.py", plan_file, self.work / "sdr_out.mp4")

    @unittest.skipUnless(sys.platform == "darwin", "review_faces.swift requires macOS Vision")
    def test_review_faces_swift_compiles_and_runs(self):
        out = self.work / "faces_out"
        subprocess.run(["swift", str(SCRIPTS / "review_faces.swift"), str(out), str(self.demo / "together.png")],
                       check=True, capture_output=True, text=True)
        data = json.loads((out / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["width"], 640)

    def test_card_stabilize_srt_subtitles_and_safe_zone(self):
        srt = self.demo / "dialogue.srt"
        srt.write_text(
            "1\n00:00:01,500 --> 00:00:03,800\n跨镜头对白字幕不会在切点闪烁\n\n"
            "2\n00:00:04,000 --> 00:00:05,200\n夕阳刚好落下\n",
            encoding="utf-8",
        )
        plan = {
            "width": 360, "height": 640, "fps": 24,
            "style": "airy",
            "subtitles": "dialogue.srt",
            "shots": [
                {"card": {"title": "Day 2 · 镰仓", "subtitle": "SUNDAY MORNING"}, "duration": 1.6},
                {"source": "angle-b.mp4", "start": 0.5, "duration": 2.0, "audio": "mute",
                 "stabilize": True, "transition_in": {"type": "dip_warm", "duration": 0.375},
                 "caption": {"text": "海边栈道", "role": "location", "position": "top-left", "at": 0.2, "duration": 1.4}},
                {"source": "angle-a.mp4", "start": 1.0, "duration": 2.2, "audio": "mute"},
            ],
        }
        pfile = self.demo / "portrait_full.cut.json"
        mp4 = self.work / "portrait_full.mp4"
        pfile.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        self._run_script("render.py", pfile, mp4)
        self.assertTrue(mp4.is_file())

        chk = self.work / "check-portrait-safe"
        self._run_script("check_cut.py", pfile, mp4, "--out", chk, "--safe-zone", "douyin")
        report = json.loads((chk / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(report["safe_zone"], "douyin")

        # FCPXML should also handle card shots cleanly
        fcpxml = self.work / "portrait_full.fcpxml"
        self._run_script("export_fcpxml.py", pfile, fcpxml)
        root = ET.parse(fcpxml).getroot()
        self.assertEqual(len(root.findall(".//spine/gap")), 1)

    def test_make_cover_and_match_exposure(self):
        cover = self.work / "cover.jpg"
        self._run_script(
            "make_cover.py", self.demo / "together.png",
            "--style", "editorial", "--canvas", "xhs",
            "--title", "圣克鲁兹的傍晚", "--subtext", "SANTA CRUZ · DUSK",
            "--out", cover,
        )
        self.assertTrue(cover.is_file())
        self.assertGreater(cover.stat().st_size, 10000)

        # Create a dark variant clip and verify match_exposure detects & compensates brightness
        dark_clip = self.demo / "dark_clip.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(self.demo / "angle-a.mp4"),
            "-t", "1.5", "-vf", "eq=brightness=-0.35", "-c:v", "libx264", "-an", str(dark_clip),
        ], check=True)
        mplan = self.demo / "match.cut.json"
        mplan.write_text(json.dumps({
            "width": 640, "height": 360, "fps": 24, "style": "editorial",
            "shots": [
                {"source": "angle-a.mp4", "duration": 1.2, "audio": "mute"},
                {"source": "dark_clip.mp4", "duration": 1.2, "audio": "mute"},
            ],
        }, indent=2), encoding="utf-8")
        matched_out = self.work / "matched.cut.json"
        res = self._run_script("match_exposure.py", mplan, "--reference", "1", "--write", matched_out)
        data = json.loads(res.stdout)
        self.assertEqual(data["reference_shot"], 1)
        self.assertGreater(data["shots"][1]["delta"].get("brightness", 0), 0.02)
        self.assertTrue(matched_out.is_file())

    def test_context_insert_render_fcpxml_and_commons_parser(self):
        from fetch_context import parse_commons_pages
        mock_payload = {
            "query": {
                "pages": {
                    "101": {
                        "index": 1,
                        "title": "File:Santa_Cruz_Wharf_1924.jpg",
                        "imageinfo": [{
                            "mime": "image/jpeg",
                            "width": 1600, "height": 1000,
                            "url": "https://upload.wikimedia.org/example.jpg",
                            "thumburl": "https://upload.wikimedia.org/thumb.jpg",
                            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Santa_Cruz_Wharf_1924.jpg",
                            "extmetadata": {
                                "LicenseShortName": {"value": "Public domain"},
                                "Artist": {"value": "<span>Historic Archive</span>"},
                                "DateTimeOriginal": {"value": "1924-06-12"},
                                "ImageDescription": {"value": "<b>Santa Cruz Wharf</b> in 1924"},
                            },
                        }],
                    },
                    "102": {
                        "index": 2,
                        "title": "File:Tiny_icon.svg",
                        "imageinfo": [{"mime": "image/svg+xml", "width": 120, "height": 120}],
                    },
                }
            }
        }
        parsed = parse_commons_pages(mock_payload)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["license"], "Public domain")
        self.assertIn("1924", parsed[0]["suggested_credit"])
        self.assertIn("Wikimedia Commons", parsed[0]["suggested_credit"])

        plan = {
            "width": 640, "height": 360, "fps": 24,
            "style": "film",
            "shots": [
                {
                    "source": "angle-a.mp4", "start": 0.0, "duration": 2.4, "audio": "mute",
                    "insert": {
                        "source": "together.png", "at": 0.3, "duration": 1.8,
                        "label": "Santa Cruz Wharf, 1924",
                        "credit": "Public Domain · Wikimedia Commons",
                        "layout": "polaroid", "position": "center", "tilt": -1.5,
                    },
                },
                {
                    "source": "angle-a.mp4", "start": 2.0, "duration": 2.0, "audio": "mute",
                    "insert": {
                        "source": "together.png", "at": 0.2, "duration": 1.5,
                        "label": "海岸路线图", "credit": "OpenStreetMap",
                        "layout": "card", "position": "right",
                    },
                },
                {
                    "source": "angle-a.mp4", "start": 4.0, "duration": 2.0, "audio": "mute",
                    "insert": {
                        "source": "together.png", "at": 0.2, "duration": 1.5,
                        "label": "Film reference", "layout": "clean", "position": "left",
                    },
                },
            ],
        }
        pfile = self.demo / "inserts.cut.json"
        mp4 = self.work / "inserts.mp4"
        pfile.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        self._run_script("render.py", pfile, mp4)
        self.assertTrue(mp4.is_file())
        self._run_script("check_cut.py", pfile, mp4, "--out", self.work / "check-inserts")

        fcpxml = self.work / "inserts.fcpxml"
        self._run_script("export_fcpxml.py", pfile, fcpxml)
        root = ET.parse(fcpxml).getroot()
        lane_clips = [el for el in root.findall(".//asset-clip") if el.attrib.get("lane") == "1"]
        self.assertEqual(len(lane_clips), 3)

    def test_prepare_sdr_symlinks_idempotent_and_portrait_safe_captions(self):
        # 1. prepare.py must expose already-SDR files inside --out so review.py never misses them
        raw_dir = self.work / "raw_mix"
        raw_dir.mkdir()
        (raw_dir / "sdr_a.mp4").write_bytes((self.demo / "angle-a.mp4").read_bytes())
        (raw_dir / "still_b.png").write_bytes((self.demo / "together.png").read_bytes())
        prep_out = self.work / "working_mix"
        self._run_script("prepare.py", raw_dir, "--out", prep_out)
        # Re-running prepare.py should be idempotent (no -2 duplicates)
        self._run_script("prepare.py", raw_dir, "--out", prep_out)
        manifest = json.loads((prep_out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 2)
        for row in manifest:
            self.assertTrue((prep_out / row["working"]).exists())
            self.assertNotIn("-2", row["working"])
        rev_dir = self.work / "review_mix"
        self._run_script("review.py", prep_out, "--out", rev_dir)
        rev_rows = json.loads((rev_dir / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rev_rows), 2)

        # 2. Portrait captions/subtitles must clear Douyin/XHS/Reels top (12%) & bottom (22%) UI zones
        from PIL import Image
        from captions import caption_overlay

        def _nonempty_y_bounds(png_path):
            alpha = Image.open(png_path).convert("RGBA").split()[3]
            bbox = alpha.getbbox()
            self.assertIsNotNone(bbox)
            return bbox[1], bbox[3]

        w, h = 540, 960
        sub_png = self.work / "portrait_sub.png"
        caption_overlay({"text": "这全是沙袋", "role": "dialogue", "style": "subtitle"}, None, (w, h, 24), 2.0, 48, sub_png)
        _, y_bot = _nonempty_y_bounds(sub_png)
        self.assertLessEqual(y_bot, round(h * 0.78))

        loc_png = self.work / "portrait_loc.png"
        caption_overlay({"text": "Pacifica Pier", "role": "location", "style": "minimal", "position": "bottom-left"},
                        None, (w, h, 24), 2.0, 48, loc_png)
        _, loc_bot = _nonempty_y_bounds(loc_png)
        self.assertLessEqual(loc_bot, round(h * 0.79))

        date_png = self.work / "portrait_date.png"
        caption_overlay({"text": "DAY 1", "role": "date", "style": "stamp", "position": "top-right"},
                        None, (w, h, 24), 2.0, 48, date_png)
        date_top, _ = _nonempty_y_bounds(date_png)
        self.assertGreaterEqual(date_top, round(h * 0.115))

        # 3. match_exposure.py --shots scopes matching and warns on wide day/night spans
        bright = self.work / "bright.png"
        dark = self.work / "dark.png"
        Image.new("RGB", (320, 180), (235, 232, 225)).save(bright)
        Image.new("RGB", (320, 180), (35, 38, 46)).save(dark)
        eplan = self.work / "day_night.cut.json"
        eplan.write_text(json.dumps({
            "width": 320, "height": 180, "fps": 24, "style": "editorial",
            "shots": [
                {"source": "bright.png", "duration": 1.0, "audio": "mute"},
                {"source": "dark.png", "duration": 1.0, "audio": "mute"},
                {"source": "bright.png", "duration": 1.0, "audio": "mute"},
            ],
        }), encoding="utf-8")
        full_rep = json.loads(self._run_script("match_exposure.py", eplan).stdout)
        self.assertTrue(full_rep["warnings"])
        scoped_rep = json.loads(self._run_script("match_exposure.py", eplan, "--shots", "1,3").stdout)
        self.assertEqual([s["shot"] for s in scoped_rep["shots"]], [1, 3])
        self.assertEqual(scoped_rep["warnings"], [])


    def test_check_cut_vlog_craft_diagnostics(self):
        """scan_vlog_craft flags silent/frozen/letterboxed photo slideshows and passes real vlogs."""
        from check_cut import scan_vlog_craft

        slideshow_plan = {
            "width": 1080, "height": 1920, "fps": 30, "style": "editorial",
            "shots": [
                {
                    "source": f"img_{i:02d}.jpg",
                    "duration": 15.0,
                    "audio": "mute",
                    **({"caption": {"text": f"Stop {i}", "role": "location"}} if i < 6 else {}),
                }
                for i in range(10)
            ],
        }
        silent_audio = {"has_audio": True, "loudness": {"integrated_lufs": None}, "near_silence": [{"duration": 150.0}], "warnings": []}
        bad = scan_vlog_craft(slideshow_plan, silent_audio, 150.0)
        self.assertEqual(bad["still_shots"], 10)
        self.assertEqual(bad["static_still_shots"], 10)
        self.assertEqual(len(bad["warnings"]), 4)
        self.assertTrue(any("silent" in w.lower() for w in bad["warnings"]))
        self.assertTrue(any("frozen" in w.lower() for w in bad["warnings"]))
        self.assertTrue(any("letterboxed" in w.lower() for w in bad["warnings"]))
        self.assertTrue(any("captions" in w.lower() for w in bad["warnings"]))

        # A multi-minute photo-only vlog with music, motion framing, and sparse tags passes cleanly.
        photo_vlog = {
            "width": 1080, "height": 1920, "fps": 30, "style": "editorial",
            "music": {"source": "bgm.mp3", "role": "music", "target_lufs": -20},
            "shots": [
                {"source": f"photo_{i:02d}.jpg", "duration": 15.0, "audio": "mute",
                 "framing": {"x": 0.5, "y": 0.5, "zoom": [1.0, 1.06]},
                 **({"caption": {"text": "Santa Monica", "role": "location"}} if i == 0 else {})}
                for i in range(10)
            ],
        }
        good_audio = {"has_audio": True, "loudness": {"integrated_lufs": -15.4}, "near_silence": [], "warnings": []}
        good = scan_vlog_craft(photo_vlog, good_audio, 150.0)
        self.assertEqual(good["warnings"], [])
        self.assertEqual(good["static_still_shots"], 0)

if __name__ == "__main__":
    unittest.main()
