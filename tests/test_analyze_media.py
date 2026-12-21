"""用临时合成的图片和视频验证本地素材分析。"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import analyze_media as am  # noqa: E402


class AnalyzeMediaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def measure(self, image, name="sample.png"):
        path = self.root / name
        image.save(path)
        return am.analyze_image(path)

    def test_exposure(self):
        black = self.measure(Image.new("RGB", (480, 320), "black"))
        white = self.measure(Image.new("RGB", (480, 320), "white"))
        self.assertLess(black["brightness"], 1)
        self.assertEqual(black["dark_ratio"], 1)
        self.assertIn("dark", am.score_metrics(black, "IMAGE")[1])
        self.assertEqual(white["bright_ratio"], 1)
        self.assertIn("overexposed", am.score_metrics(white, "IMAGE")[1])

    def test_sharpness(self):
        rng = np.random.default_rng(42)
        image = Image.fromarray(rng.integers(0, 256, (240, 320), dtype=np.uint8))
        sharp = self.measure(image)
        blurred = self.measure(image.filter(ImageFilter.GaussianBlur(4)))
        self.assertGreater(sharp["sharpness"], 10 * blurred["sharpness"])
        score, flags = am.score_metrics(blurred, "IMAGE")
        self.assertIn("blurry", flags)
        self.assertLess(score, am.score_metrics(sharp, "IMAGE")[0])

    def test_dhash(self):
        ramp = np.tile(np.arange(256, dtype=np.uint8), (128, 1))
        noise = np.random.default_rng(7).integers(-3, 4, ramp.shape)
        noisy = np.clip(ramp + noise, 0, 255).astype(np.uint8)
        original = self.measure(Image.fromarray(ramp))["dhash"]
        copy = self.measure(Image.fromarray(ramp), "copy.png")["dhash"]
        near = self.measure(Image.fromarray(noisy))["dhash"]
        other = self.measure(Image.fromarray(255 - ramp))["dhash"]
        self.assertEqual(original, "f" * 16)
        self.assertEqual(original, copy)
        self.assertLessEqual((int(original, 16) ^ int(near, 16)).bit_count(), 6)
        self.assertGreater((int(original, 16) ^ int(other, 16)).bit_count(), 6)

    def test_colorfulness(self):
        gray = self.measure(Image.new("L", (240, 120), 128))
        stripes = Image.new("RGB", (240, 120), "red")
        for x in range(0, 240, 40):
            stripes.paste("blue", (x, 0, x + 20, 120))
        self.assertAlmostEqual(gray["colorfulness"], 0)
        self.assertGreater(self.measure(stripes)["colorfulness"], 100)

    def test_duplicates(self):
        items = [{"dhash": "0" * 16} for _ in range(3)] + [{"dhash": "f" * 16}]
        am.assign_duplicates(items)
        first, second, third, other = items
        self.assertIsNone(first["dup_group"])
        self.assertEqual(first["flags"], [])
        self.assertIsInstance(second["dup_group"], int)
        self.assertEqual(second["dup_group"], third["dup_group"])
        self.assertEqual(second["flags"], ["duplicate"])
        self.assertEqual(third["flags"], ["duplicate"])
        self.assertIsNot(second["flags"], third["flags"])
        self.assertIsNone(other["dup_group"])
        self.assertEqual(other["flags"], [])

    def test_only_representatives_match(self):
        # 第二项距代表 6 位，第三项距第二项仅 1 位，但距代表 7 位。
        items = [{"dhash": f"{n:016x}"} for n in (0, 63, 127)]
        am.assign_duplicates(items)
        self.assertIn("duplicate", items[1]["flags"])
        self.assertIsNone(items[2]["dup_group"])

    def test_score_and_flags(self):
        metrics = dict(sharpness=300, brightness=140, colorfulness=60, bright_ratio=0.55)
        score, flags = am.score_metrics(metrics, "IMAGE")
        self.assertEqual((score, flags), (0.9, []))
        penalized, flags = am.score_metrics(dict(metrics, bright_ratio=0.56), "IMAGE")
        self.assertEqual(flags, ["overexposed"])
        self.assertAlmostEqual(score - penalized, 0.12)
        for motion, expected, flags in [
            (None, 0.75, []), (0, 0.63, ["static"]), (0.025, 0.825, []),
            (0.05, 0.9, []), (0.35, 0.9, []), (0.675, 0.705, ["shaky"]), (1, 0.63, ["shaky"]),
        ]:
            with self.subTest(motion=motion):
                result = am.score_metrics(dict(metrics, motion=motion), "VIDEO")
                self.assertEqual(result, (expected, flags))
                self.assertTrue(0 <= result[0] <= 1)
        black = self.measure(Image.new("L", (4, 4)))
        self.assertEqual(am.score_metrics(black, "IMAGE")[0], 0.02)

    def test_analysis_by_moment(self):
        Image.new("RGB", (64, 64), "black").save(self.root / "黑.png")

        def entry(fid, path="黑.png"):
            return {"id": fid, "media_type": "IMAGE", "metadata": None, "path": path}

        manifest = {"date": "2026-01-15", "moments": [
            {"index": 7, "files": [entry("missing", "none.png"), entry("a"), entry("b")]},
            {"index": 12, "files": [entry("c"), entry("d")]},
        ]}
        result = am.build_analysis(manifest, self.root, workers=2)
        files = result["files"]
        self.assertIn("error", files["missing"])
        self.assertEqual(files["a"]["ref"], "m07-02")
        self.assertEqual(files["c"]["ref"], "m12-01")
        self.assertIsNone(files["a"]["motion"])
        self.assertIsNone(files["c"]["dup_group"])
        self.assertNotIn("duplicate", files["a"]["flags"])
        self.assertIn("duplicate", files["b"]["flags"])
        self.assertEqual(result["summary"], {
            "total": 5, "scored": 4, "errors": 1, "dup_groups": 2,
            "flagged": {"dark": 4, "blurry": 4, "duplicate": 2},
        })

    def test_video_motion_and_fallback(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("未找到 ffmpeg")
        path = self.root / "sample.mp4"
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
            "testsrc=size=160x120:rate=10:duration=1", "-c:v", "mpeg4", str(path),
        ], check=True)
        motion = am.analyze_video(path, duration_ms=1000)["motion"]
        self.assertIsInstance(motion, float)
        self.assertTrue(0 < motion <= 1)
        # 未给时长时按 3 秒取样，后两帧越界，应回退到首帧。
        self.assertIsNone(am.analyze_video(path)["motion"])


if __name__ == "__main__":
    unittest.main()
