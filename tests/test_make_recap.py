"""make_recap.py 测试：跨天挑镜头、合成 manifest/index/storyboard。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import make_recap as rc  # noqa: E402


def F(fid, mt, path):
    return {"id": fid, "media_type": mt, "path": path, "created_at": "2026-01-05T09:00:00+08:00", "metadata": {}}


def day_manifest(date, title, files, desc="一段描述", summary=None):
    moment = {
        "index": 1, "id": f"mom-{date}", "title": title, "description": desc, "date": date, "tz": "+08:00",
        "start_time": f"{date}T09:00:00+08:00", "end_time": f"{date}T09:30:00+08:00", "location": None,
        "files": files,
    }
    return {
        "date": date, "moments": [moment], "journals": [],
        "daily_summary": [{"on_date": date, "summary": summary}] if summary else [],
    }


class TestRecap(unittest.TestCase):
    def setUp(self):
        self.day1 = day_manifest("2026-01-05", "第一天",
                                 [F("a", "VIDEO", "m/a.mp4"), F("b", "IMAGE", "m/b.jpg"), F("c", "IMAGE", "m/c.jpg")],
                                 summary="第一天总结。")
        self.day2 = day_manifest(
            "2026-01-07", "第二天", [F("d", "IMAGE", "m/d.jpg"), F("e", "IMAGE", "m/e.jpg")],
            desc="用户本人在公园里散步，看到了很多很多很多很多很多很多很多的风景和有趣的事情需要被截断掉。")
        self.analysis1 = {"files": {"a": {"score": 0.4, "flags": ["blurry"]},
                                    "b": {"score": 0.9, "flags": []},
                                    "c": {"score": 0.8, "flags": ["duplicate"]}}}
        self.analysis2 = {"files": {"d": {"score": 0.6, "flags": []}, "e": {"score": 0.7, "flags": []}}}
        self.days = [
            {"date": "2026-01-05", "manifest": self.day1, "analysis": self.analysis1},
            {"date": "2026-01-07", "manifest": self.day2, "analysis": self.analysis2},
        ]

    def test_date_range(self):
        self.assertEqual(rc.date_range("2026-01-05", "2026-01-07"), ["2026-01-05", "2026-01-06", "2026-01-07"])
        with self.assertRaises(ValueError):
            rc.date_range("2026-01-07", "2026-01-05")

    def test_pick_day_shots_filters_flags(self):
        shots = rc.pick_day_shots(self.day1["moments"][0], self.analysis1, 2)
        self.assertEqual([s["id"] for s in shots], ["b"])  # blurry / duplicate 都被过滤

    def test_pick_day_shots_prefers_video_first(self):
        an = {"files": {"a": {"score": 0.6, "flags": []}, "b": {"score": 0.9, "flags": []}}}
        shots = rc.pick_day_shots(self.day1["moments"][0], an, 2)
        self.assertEqual([s["id"] for s in shots], ["a", "b"])  # 视频打头，再按分数补

    def test_best_moment_prefers_higher_score(self):
        m2 = {
            "index": 2, "id": "mom-2", "title": "第二段", "description": "", "date": "2026-01-05",
            "start_time": "2026-01-05T15:00:00+08:00", "end_time": "2026-01-05T16:00:00+08:00",
            "files": [F("z", "IMAGE", "m/z.jpg")],
        }
        an = {"files": {"b": {"score": 0.3, "flags": []}, "z": {"score": 0.95, "flags": []}}}
        best, shots = rc.best_moment([self.day1["moments"][0], m2], an, 2)
        self.assertEqual(best["id"], "mom-2")
        self.assertEqual([s["id"] for s in shots], ["z"])

    def test_build_recap_structure(self):
        manifest, index, story = rc.build_recap("2026-01-05", "2026-01-07", self.days, title="周回顾")
        self.assertEqual(manifest["date"], "2026-01-05_2026-01-07")
        self.assertEqual([m["index"] for m in manifest["moments"]], [1, 2])
        self.assertEqual([f["id"] for f in manifest["moments"][0]["files"]], ["b"])
        self.assertEqual([f["id"] for f in manifest["moments"][1]["files"]], ["e", "d"])
        self.assertEqual(index["m02-01"]["path"], "m/e.jpg")
        self.assertEqual(index["m01-01"]["type"], "IMAGE")
        self.assertEqual(story["output_prefix"], "回顾视频")
        self.assertEqual(story["theme"], "warm")
        self.assertEqual(story["title_card"]["title"], "1月5日 – 1月7日")
        self.assertIn("2 天", story["title_card"]["subtitle"])
        self.assertIn("周回顾", story["title_card"]["kicker"])
        self.assertEqual(story["scenes"][0]["type"], "title")
        self.assertEqual(story["scenes"][1]["label"], "01-05 星期一 · 第一天")
        self.assertEqual(story["scenes"][1]["text"], "第一天总结。")
        self.assertTrue(story["scenes"][2]["text"].startswith("我"))
        self.assertNotIn("用户本人", story["scenes"][2]["text"])
        self.assertEqual(story["scenes"][-1]["type"], "outro")
        self.assertEqual([i["ref"] for i in story["scenes"][1]["items"]], ["m01-01"])
        self.assertEqual([i["ref"] for i in story["scenes"][2]["items"]], ["m02-01", "m02-02"])
        self.assertEqual(story["title_card"]["bg"], "m01-01")  # b(0.9) 是分数最高的图片
        self.assertEqual(story["outro_card"]["bg"], "m02-01")  # 片尾换一张：e(0.7)

    def test_theme_and_music_passthrough(self):
        _, _, story = rc.build_recap("2026-01-05", "2026-01-07", self.days, theme="cool",
                                     music={"seed": 7, "bpm": 72})
        self.assertEqual(story["theme"], "cool")
        self.assertEqual(story["music"], {"seed": 7, "bpm": 72})

    def test_no_data_raises(self):
        with self.assertRaises(ValueError):
            rc.build_recap("2026-01-05", "2026-01-07",
                           [{"date": "2026-01-05", "manifest": {"moments": []}, "analysis": None}])

    def test_days_without_files_skipped(self):
        days = self.days + [{"date": "2026-01-06", "manifest": day_manifest("2026-01-06", "空", []), "analysis": None}]
        manifest, _, _ = rc.build_recap("2026-01-05", "2026-01-07", days)
        self.assertEqual(len(manifest["moments"]), 2)

    def test_works_without_analysis(self):
        days = [{"date": "2026-01-05", "manifest": self.day1, "analysis": None}]
        manifest, _, _ = rc.build_recap("2026-01-05", "2026-01-07", days)
        self.assertEqual(len(manifest["moments"][0]["files"]), 2)  # 没有分析分时按原顺序挑 2 个

    def test_full_mode_includes_all_moments(self):
        m_extra = {
            "index": 2, "id": "mom-extra", "title": "下午", "description": "下午的一段描述。", "date": "2026-01-05",
            "start_time": "2026-01-05T15:00:00+08:00", "end_time": "2026-01-05T15:30:00+08:00",
            "files": [F("y", "IMAGE", "m/y.jpg")],
        }
        d1 = {"date": "2026-01-05", "moments": [self.day1["moments"][0], m_extra], "journals": [],
              "daily_summary": [{"on_date": "2026-01-05", "summary": "整天总结。"}]}
        days = [{"date": "2026-01-05", "manifest": d1, "analysis": None}, self.days[1]]
        manifest, _, story = rc.build_recap("2026-01-05", "2026-01-07", days, mode="full")
        media = [s for s in story["scenes"] if s["type"] == "media"]
        self.assertEqual(len(media), 3)  # day1 两个时刻 + day2 一个
        self.assertEqual(media[1]["label"], "01-05 15:00 · 下午")
        self.assertEqual(media[1]["text"], "下午的一段描述。")
        self.assertEqual(media[0]["text"], "一段描述。")  # full 模式用时刻描述，不用整天总结
        _, _, story_h = rc.build_recap("2026-01-05", "2026-01-07", days)
        self.assertEqual(len([s for s in story_h["scenes"] if s["type"] == "media"]), 2)  # highlights 仍每天 1 个


if __name__ == "__main__":
    unittest.main()
