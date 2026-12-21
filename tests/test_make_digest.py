"""make_digest.py 测试：跨天汇总 Markdown 与统计。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import make_digest as dg  # noqa: E402


def day_manifest(day, title, files_v, files_i, diary=None):
    m = {
        "date": day,
        "moments": [{
            "index": 1, "title": title, "description": "描述文字",
            "start_time": f"{day}T09:00:00+08:00", "end_time": f"{day}T10:30:00+08:00",
            "audio_summary": None, "location": None,
            "files": [{"media_type": "VIDEO", "location": '{"locality":"某市"}'} for _ in range(files_v)]
                     + [{"media_type": "IMAGE", "location": None} for _ in range(files_i)],
        }],
        "journals": [diary] if diary else [],
    }
    return m


class TestDigest(unittest.TestCase):
    def setUp(self):
        self.days = [
            {"date": "2026-01-01", "manifest": day_manifest("2026-01-01", "第一天", 1, 1,
                                                            {"type": "DIARY", "title": "元旦日记", "description": "日记内容"})},
            {"date": "2026-01-03", "manifest": day_manifest("2026-01-03", "第三天", 2, 0,
                                                            {"type": "SYSTEM_POST", "title": "系统帖子"})},
        ]

    def test_iter_dates(self):
        self.assertEqual(dg.iter_dates("2026-01-01", "2026-01-03"), ["2026-01-01", "2026-01-02", "2026-01-03"])
        with self.assertRaises(ValueError):
            dg.iter_dates("2026-01-03", "2026-01-01")

    def test_day_stats(self):
        s = dg.day_stats(self.days[0]["manifest"])
        self.assertEqual((s["moments"], s["files"], s["videos"], s["images"]), (1, 2, 1, 1))
        self.assertEqual((s["t_start"], s["t_end"], s["place"]), ("09:00", "10:30", "某市"))

    def test_build_digest(self):
        out = dg.build_digest("2026-01-01", "2026-01-03", self.days, "测试周记")
        self.assertIn("# 2026-01-01 – 2026-01-03 · 测试周记", out)
        self.assertIn("有记录的天数：2 / 3", out)
        self.assertIn("时刻总数：2", out)
        self.assertIn("文件总数：4（视频 3 / 图片 1）", out)
        self.assertIn("- 地点：某市", out)
        self.assertIn("| 01-01 | 星期四 | 1 | 2 | 09:00–10:30 | 某市 |", out)
        self.assertIn("| 01-03 | 星期六 | 1 | 2 | 09:00–10:30 | 某市 |", out)
        self.assertIn("- **09:00 · 第一天** — 描述文字。", out)
        self.assertIn("- **01-01 · 元旦日记**：日记内容", out)
        self.assertNotIn("系统帖子", out)
        self.assertIn("| 2026-01-03 | 1 | 2 | 2 | 0 |", out)

    def test_no_diary(self):
        out = dg.build_digest("2026-01-01", "2026-01-01", [{"date": "2026-01-01", "manifest": day_manifest("2026-01-01", "x", 1, 0)}])
        self.assertIn("这段时间没有单独的日记。", out)


if __name__ == "__main__":
    unittest.main()
