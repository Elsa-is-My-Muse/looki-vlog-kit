"""用合成分镜和时长测试可编辑物料导出，无需媒体文件或网络。"""
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import export_editable as ee  # noqa: E402


class TestSubtitlesAndTime(unittest.TestCase):
    def test_ass_to_srt(self):
        ass = r"""[Events]
Dialogue: 0,0:00:01.50,0:00:03.20,Narration,,0,0,0,,{\fad(100,300)}你好,\N世界
Dialogue: 1,0:00:01.70,0:00:04.30,Label,,0,0,0,,角标
Comment: 0,0:00:02.30,0:00:03.40,Narration,,0,0,0,,注释
Dialogue: 0,1:02:03.04,1:02:05.00,Narration,,0,0,0,,{\b1}再见{\b0}
Dialogue: 0,0:00:00.00,0:00:01.00,NarrationCard,,0,0,0,,片头"""
        self.assertEqual(ee.ass_to_srt(ass).strip(), (
            "1\n00:00:01,500 --> 00:00:03,200\n你好,\n世界\n\n"
            "2\n01:02:03,040 --> 01:02:05,000\n再见\n\n"
            "3\n00:00:00,000 --> 00:00:01,000\n片头"
        ))

    def test_seconds_to_tc(self):
        self.assertEqual(ee.seconds_to_tc(0), "00:00:00:00")
        self.assertEqual(ee.seconds_to_tc(1.5), "00:00:01:15")
        self.assertEqual(ee.seconds_to_tc(59.999), "00:01:00:00")
        self.assertEqual(ee.seconds_to_tc(3599.999), "01:00:00:00")
        self.assertEqual(ee.seconds_to_tc(1.5, 24), "00:00:01:12")


class TestShotlist(unittest.TestCase):
    def setUp(self):
        self.story = {"scenes": [
            {"type": "title", "text": "开场"},
            {"type": "media", "label": "晨间", "items": [
                {"ref": "a", "w": 2}, {"ref": "b", "kb": "out"},
            ]},
        ]}
        self.index = {
            "a": {"type": "VIDEO", "path": "raw/walk.mp4"},
            "b": {"type": "IMAGE", "path": r"raw\coffee.jpg"},
        }

    def make_shots(self, natural=2.0):
        return ee.build_shotlist("2026-01-01", self.story, self.index, {1: 2.8}, {"raw/walk.mp4": natural})

    def test_build_shotlist(self):
        shots = self.make_shots()
        title, media = shots["scenes"]
        self.assertEqual(shots["total_duration"], 9.0)
        self.assertEqual(title["items"], [])
        self.assertEqual(title["text"], "开场")
        self.assertEqual((media["start"], media["end"], media["dur"]), (5.0, 9.0, 4.0))
        video, image = media["items"]
        self.assertEqual((video["timeline_start"], video["timeline_end"]), (5.0, 8.0))
        self.assertAlmostEqual(image["timeline_start"], video["timeline_end"] - ee.bv.XFADE)
        self.assertAlmostEqual(image["timeline_end"], media["end"])
        self.assertEqual((video["source_in"], video["source_out"]), (0.1, 2.0))
        self.assertEqual((image["source_in"], image["source_out"]), (0.0, 1.5))
        self.assertIsNone(video["kb"])
        self.assertEqual(image["kb"], "out")

    def test_short_video_cap(self):
        video, image = self.make_shots(1.0)["scenes"][1]["items"]
        self.assertEqual((video["source_in"], video["source_out"]), (0.0, 1.0))
        self.assertAlmostEqual(video["timeline_end"], 5.0 + 1.95)
        self.assertAlmostEqual(image["timeline_end"], 9.0)

    def test_allocation_fallback(self):
        self.story["scenes"][1]["items"][1]["ref"] = "a"
        with redirect_stderr(io.StringIO()) as errors:
            first, second = self.make_shots(0.5)["scenes"][1]["items"]
        self.assertIn("均分", errors.getvalue())
        self.assertAlmostEqual(first["timeline_end"], 7.25)
        self.assertAlmostEqual(second["timeline_start"], 6.75)
        self.assertAlmostEqual(second["timeline_end"], 9.0)

    def test_lead_tail_and_minimum(self):
        self.story["scenes"][1].update(lead=1.0, tail=2.0)
        self.story["scenes"].append({"type": "outro", "min": 6.0})
        _, media, outro = self.make_shots()["scenes"]
        self.assertAlmostEqual(media["dur"], 5.8)
        self.assertAlmostEqual(outro["end"], 16.8)
        self.assertEqual(outro["items"], [])

    def test_shotlist_to_edl(self):
        edl = ee.shotlist_to_edl(self.make_shots())
        self.assertIn("TITLE: looki-vlog-kit 2026-01-01\nFCM: NON-DROP FRAME", edl)
        events = [line.split() for line in edl.splitlines() if line[:3].isdigit()]
        self.assertEqual(events, [
            "001 AX V C 00:00:00:03 00:00:02:00 00:00:05:00 00:00:08:00".split(),
            "002 AX V C 00:00:00:00 00:00:01:15 00:00:07:15 00:00:09:00".split(),
        ])
        self.assertIn("* FROM CLIP NAME: walk.mp4\n* SOURCE FILE: raw/walk.mp4", edl)
        self.assertIn("* FROM CLIP NAME: coffee.jpg", edl)

    def test_shotlist_to_md(self):
        md = ee.shotlist_to_md(self.make_shots())
        self.assertTrue(md.startswith("# Shot list · 2026-01-01"))
        self.assertIn("## 00:05.0 – 00:09.0 · scene 1 (media) · 晨间", md)
        self.assertIn("| 00:05.0 – 00:08.0 | raw/walk.mp4 | 00:00.1 – 00:02.0 | a |", md)


if __name__ == "__main__":
    unittest.main()
