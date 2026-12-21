"""make_diary.py 测试：Markdown 组装、地点解析、日记过滤与容错。"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import make_diary as md  # noqa: E402


def sample_manifest():
    return {
        "date": "2026-01-01",
        "moments": [
            {
                "index": 1,
                "title": "上午测试\n会议",
                "description": "一段描述。",
                "start_time": "2026-01-01T09:05:00+08:00",
                "end_time": "2026-01-01T10:00:00+08:00",
                "audio_summary": "要点A\n  要点B",
                "search_context": "标签1,标签2",
                "location": None,
                "files": [
                    {"media_type": "VIDEO", "location": '{"street":"某街1号","locality":"某市","subLocality":"某区"}'},
                    {"media_type": "IMAGE", "location": None},
                ],
            },
            {
                "index": 2,
                "title": "下午",
                "description": "",
                "start_time": "2026-01-01T14:10:00+08:00",
                "end_time": "2026-01-01T15:00:00+08:00",
                "audio_summary": None,
                "search_context": None,
                "location": {"locality": "某市"},
                "files": [{"media_type": "IMAGE"}],
            },
        ],
        "journals": [
            {"type": "DIARY", "title": "测试日记", "description": "日记描述", "content": "第一段\n第二段"},
            {"type": "SYSTEM_POST", "title": "系统帖子", "description": "不该出现"},
            {"type": "MOMENT_TEXT", "title": "片段文本", "description": "也不该出现"},
        ],
        "daily_summary": [{"on_date": "2026-01-01", "summary": "总结文本"}],
    }


class TestMakeDiary(unittest.TestCase):
    def render(self):
        m = sample_manifest()
        return md.make_markdown("2026-01-01", m, m["journals"], m["daily_summary"])

    def test_overview_and_stats(self):
        out = self.render()
        self.assertIn("# 2026-01-01 · 日记", out)
        self.assertIn("时刻数：2", out)
        self.assertIn("文件数：3（视频 1 / 图片 2）", out)
        self.assertIn("时间范围：09:05–15:00", out)
        self.assertIn("地点：某街1号", out)  # 完整街道优先，且去重

    def test_timeline(self):
        out = self.render()
        self.assertIn("### 09:05–10:00 · 上午测试 会议", out)  # 标题换行压成空格
        self.assertIn("- 音频要点：要点A 要点B", out)
        self.assertIn("- 标签：标签1,标签2", out)
        self.assertIn("- 素材：2 个文件（视频 1 / 图片 1）", out)

    def test_journals_filtered(self):
        out = self.render()
        self.assertIn("### 测试日记", out)
        self.assertIn("第一段\n第二段", out)
        self.assertNotIn("系统帖子", out)
        self.assertNotIn("也不该出现", out)

    def test_daily_summary(self):
        out = self.render()
        self.assertIn("- **2026-01-01**：总结文本", out)

    def test_empty_manifest_does_not_crash(self):
        out = md.make_markdown("2026-01-01", {}, [], [])
        self.assertIn("时刻数：0", out)
        self.assertIn("今天没有单独的日记。", out)
        self.assertIn("暂无每日总结。", out)
        self.assertIn("时间范围：未知–未知", out)

    def test_read_optional_list_wrappers(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "journals.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"code": 0, "data": {"items": [{"type": "DIARY"}]}}, f)
            self.assertEqual(md.read_optional_list(md.Path(p)), [{"type": "DIARY"}])
            missing = md.read_optional_list(md.Path(os.path.join(d, "nope.json")))
            self.assertEqual(missing, [])

    def test_location_helper_plain_string_ignored(self):
        self.assertEqual(md.location_line([{"location": "不是JSON"}, {"location": None}, "bad"]), "")
        self.assertEqual(md.location_line([{"location": {"locality": "某市", "subLocality": "某区"}}]), "某市 某区")


if __name__ == "__main__":
    unittest.main()
