"""build_video.py 纯函数测试：时长分配、字幕断行、ASS 工具函数。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build_video as bv  # noqa: E402


def W(text, off, dur):
    return {"text": text, "offset": off, "duration": dur}


class TestAllocate(unittest.TestCase):
    def test_single(self):
        self.assertEqual(bv.allocate(10.0, [{}], [999]), [10.0])

    def test_weights_and_overlap(self):
        di = bv.allocate(9.0, [{"w": 1}, {"w": 2}], [999, 999])
        self.assertAlmostEqual(sum(di) - bv.XFADE * 1, 9.0, places=4)
        self.assertAlmostEqual(di[1] / di[0], 2.0, places=4)

    def test_cap_redistributes(self):
        di = bv.allocate(9.0, [{}, {}], [2.0, 999])
        self.assertAlmostEqual(di[0], 2.0, places=4)
        self.assertAlmostEqual(di[1], 9.5 - 2.0, places=4)
        self.assertAlmostEqual(sum(di) - bv.XFADE, 9.0, places=4)

    def test_insufficient_raises(self):
        with self.assertRaises(RuntimeError):
            bv.allocate(10.0, [{}, {}], [1.0, 1.0])


class TestCues(unittest.TestCase):
    def test_short_clause_merges_with_next(self):
        text = "清晨六点，公园里已经有人在跑步。"
        words = [W("清晨", 0.0, 0.3), W("六点", 0.3, 0.3), W("公园", 0.8, 0.3), W("里", 1.1, 0.1),
                 W("已经", 1.2, 0.2), W("有人", 1.4, 0.2), W("在", 1.6, 0.1), W("跑步", 1.7, 0.4)]
        cues = bv.words_to_cues(text, words)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0][2], "清晨六点，公园里已经有人在跑步")

    def test_soft_punct_breaks_long_clause(self):
        text = "窗台上的绿萝长得很好，阳光照进来暖洋洋的。"
        words = [W("窗台", 0.0, 0.3), W("上", 0.3, 0.1), W("的", 0.4, 0.1), W("绿萝", 0.5, 0.3),
                 W("长得", 0.8, 0.3), W("很好", 1.1, 0.3), W("阳光", 1.5, 0.3), W("照", 1.8, 0.1),
                 W("进来", 1.9, 0.3), W("暖洋洋", 2.2, 0.4), W("的", 2.6, 0.1)]
        cues = bv.words_to_cues(text, words)
        self.assertEqual([c[2] for c in cues], ["窗台上的绿萝长得很好", "阳光照进来暖洋洋的"])

    def test_gap_breaks_cue(self):
        text = "先这样后来再说"
        words = [W("先", 0.0, 0.2), W("这样", 0.2, 0.3), W("后来", 1.2, 0.3), W("再说", 1.5, 0.3)]
        cues = bv.words_to_cues(text, words)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0][2], "先这样")

    def test_times_are_monotonic_and_positive(self):
        text = "窗外的雨下了一整夜，早上出门时空气很清新。"
        words = [W("窗外", 0.1, 0.3), W("的", 0.4, 0.1), W("雨", 0.5, 0.2), W("下", 0.7, 0.1),
                 W("了", 0.8, 0.1), W("一整夜", 0.9, 0.5), W("早上", 1.8, 0.3), W("出门", 2.1, 0.3),
                 W("时", 2.4, 0.1), W("空气", 2.5, 0.3), W("很", 2.8, 0.1), W("清新", 2.9, 0.3)]
        cues = bv.words_to_cues(text, words)
        self.assertGreaterEqual(len(cues), 2)
        for s, e, t in cues:
            self.assertGreater(e - s, 0.35)
            self.assertTrue(t)
        for a, b in zip(cues, cues[1:]):
            self.assertLessEqual(a[1], b[0] + 0.02)

    def test_empty_words(self):
        self.assertEqual(bv.words_to_cues("文本", []), [])


class TestAssHelpers(unittest.TestCase):
    def test_ass_time(self):
        self.assertEqual(bv.ass_time(0), "0:00:00.00")
        self.assertEqual(bv.ass_time(3661.5), "1:01:01.50")
        self.assertEqual(bv.ass_time(-5), "0:00:00.00")

    def test_ass_escape(self):
        self.assertEqual(bv.ass_escape("a{b}c\nd"), "a(b)c d")

    def test_make_ass_uses_theme_accent(self):
        import tempfile

        old = bv.GOLD
        try:
            bv.GOLD = bv.THEMES["cool"]  # RGB(124, 200, 255) -> ASS BGR &H00FFC87C
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "subs.ass")
                bv.make_ass([], p, 1.0)
                txt = open(p, encoding="utf-8").read()
                self.assertIn("&H00FFC87C", txt)
        finally:
            bv.GOLD = old

    def test_themes_table(self):
        for name in ("warm", "cool", "mint", "rose", "mono"):
            self.assertIn(name, bv.THEMES)
            self.assertEqual(len(bv.THEMES[name]), 3)


if __name__ == "__main__":
    unittest.main()
