"""auto_storyboard.py 测试：挑镜头、旁白压缩、兜底分镜结构。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import auto_storyboard as sb  # noqa: E402


def sample_manifest():
    return {
        "date": "2026-01-05",
        "moments": [
            {
                "index": 1,
                "title": "上午开会",
                "description": "用户本人在会议室里和同事讨论方案，屏幕上全是代码。后面还有很多很多很多很多很多的细节描述需要被裁掉。",
                "start_time": "2026-01-05T09:10:00+08:00",
                "end_time": "2026-01-05T10:00:00+08:00",
                "audio_summary": None,
                "location": None,
                "files": [
                    {"id": "a", "media_type": "VIDEO", "location": '{"locality":"某市"}'},
                    {"id": "b", "media_type": "VIDEO"},
                    {"id": "c", "media_type": "IMAGE"},
                    {"id": "d", "media_type": "IMAGE"},
                ],
            },
            {
                "index": 2,
                "title": "午饭",
                "description": "",
                "start_time": "2026-01-05T12:00:00+08:00",
                "end_time": "2026-01-05T12:30:00+08:00",
                "audio_summary": "背景音里在聊午饭吃什么。",
                "location": None,
                "files": [{"id": "e", "media_type": "IMAGE"}],
            },
        ],
    }


def sample_analysis():
    return {
        "files": {
            "a": {"ref": "m01-01", "score": 0.30, "flags": ["blurry"]},
            "b": {"ref": "m01-02", "score": 0.90, "flags": []},
            "c": {"ref": "m01-03", "score": 0.80, "flags": []},
            "d": {"ref": "m01-04", "score": 0.95, "flags": ["duplicate"]},
            "e": {"ref": "m02-01", "score": 0.70, "flags": []},
        }
    }


class TestHelpers(unittest.TestCase):
    def test_clip_text_first_person_and_sentence_cut(self):
        out = sb.clip_text("用户本人坐在桌边。第二句很长很长很长很长很长很长很长很长很长很长很长很长的内容", 12)
        self.assertEqual(out, "我坐在桌边。")

    def test_clip_text_no_punct_truncates_with_ellipsis(self):
        out = sb.clip_text("一二三四五六七八九十十一十二十三十四", 8)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 9)

    def test_clip_text_short_gets_period(self):
        self.assertEqual(sb.clip_text("很短的描述", 20), "很短的描述。")

    def test_find_place_from_file_location_json(self):
        self.assertEqual(sb.find_place(sample_manifest()["moments"]), "某市")

    def test_weekday(self):
        self.assertEqual(sb.weekday_cn("2026-01-05"), "星期一")


class TestPickItems(unittest.TestCase):
    def test_skips_flagged_and_prefers_video(self):
        m = sample_manifest()["moments"][0]
        items = sb.pick_items(m, sample_analysis(), max_items=3)
        refs = [i["ref"] for i in items]
        self.assertEqual(refs, ["m01-02", "m01-03"])  # blurry / duplicate 被过滤，视频在前

    def test_all_flagged_falls_back_to_best_one(self):
        m = {"index": 3, "files": [{"id": "x", "media_type": "IMAGE"}, {"id": "y", "media_type": "IMAGE"}]}
        an = {"files": {"x": {"ref": "m03-01", "score": 0.2, "flags": ["dark"]},
                        "y": {"ref": "m03-02", "score": 0.4, "flags": ["blurry"]}}}
        self.assertEqual(sb.pick_items(m, an), [{"ref": "m03-02"}])

    def test_without_analysis_neutral_score(self):
        m = sample_manifest()["moments"][1]
        self.assertEqual(sb.pick_items(m, {}), [{"ref": "m02-01"}])
        self.assertEqual(sb.pick_items({"index": 4, "files": []}, {}), [])


class TestBuildStoryboard(unittest.TestCase):
    def test_structure(self):
        story = sb.build_storyboard(sample_manifest(), sample_analysis())
        self.assertEqual(story["scenes"][0]["type"], "title")
        self.assertEqual(story["scenes"][-1]["type"], "outro")
        media = [s for s in story["scenes"] if s["type"] == "media"]
        self.assertEqual(len(media), 2)
        self.assertEqual(media[0]["label"], "09:10 · 上午开会")
        self.assertIn("我", media[0]["text"])
        self.assertNotIn("用户本人", media[0]["text"])
        self.assertEqual(media[1]["text"], "背景音里在聊午饭吃什么。")
        self.assertTrue(story["title_card"]["bg"].startswith("m0"))
        self.assertIn("2026年1月5日", story["title_card"]["title"])
        self.assertIn("星期一", story["title_card"]["subtitle"])
        self.assertIn("某市", story["title_card"]["subtitle"])
        self.assertIn("{date}", story["outro_card"]["footer"])  # 占位符由 build_video 渲染时填充
        self.assertEqual(story["generator"], "auto_storyboard")

    def test_max_scenes_subsamples(self):
        manifest = sample_manifest()
        manifest["moments"] = []
        for i in range(1, 21):
            manifest["moments"].append({
                "index": i, "title": f"时刻{i}", "description": "描述", "start_time": f"2026-01-05T{i % 24:02d}:00:00+08:00",
                "end_time": f"2026-01-05T{i % 24:02d}:30:00+08:00", "files": [{"id": f"f{i}", "media_type": "IMAGE"}],
            })
        story = sb.build_storyboard(manifest, {}, max_scenes=5)
        media = [s for s in story["scenes"] if s["type"] == "media"]
        self.assertEqual(len(media), 5)
        self.assertEqual(media[0]["label"], "01:00 · 时刻1")
        self.assertEqual(media[-1]["label"], "20:00 · 时刻20")

    def test_empty_manifest_raises(self):
        with self.assertRaises(ValueError):
            sb.build_storyboard({}, {})


if __name__ == "__main__":
    unittest.main()
