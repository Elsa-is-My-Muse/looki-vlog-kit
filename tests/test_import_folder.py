"""import_folder.py 测试：类型识别、时间聚类、manifest 结构。"""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import import_folder as imp  # noqa: E402


def item(name, ts, media_type="IMAGE", path=None):
    return {"name": name, "ts": ts, "media_type": media_type, "path": path or name, "metadata": {}}


class TestImportFolder(unittest.TestCase):
    def test_media_type_of(self):
        self.assertEqual(imp.media_type_of("a.JPG"), "IMAGE")
        self.assertEqual(imp.media_type_of("b.png"), "IMAGE")
        self.assertEqual(imp.media_type_of("c.mp4"), "VIDEO")
        self.assertEqual(imp.media_type_of("d.MOV"), "VIDEO")
        self.assertIsNone(imp.media_type_of("notes.txt"))

    def test_cluster_by_time(self):
        items = [item("c.jpg", 100 * 60), item("a.jpg", 0), item("b.jpg", 10 * 60), item("d.jpg", 300 * 60)]
        groups = imp.cluster_by_time(items, gap_min=60)
        self.assertEqual([[x["name"] for x in g] for g in groups], [["a.jpg", "b.jpg"], ["c.jpg"], ["d.jpg"]])
        groups2 = imp.cluster_by_time(items, gap_min=200)
        self.assertEqual(len(groups2), 2)  # c 与 d 间隔 200 分钟 -> 合并

    def test_build_manifest_structure(self):
        tz = dt.timezone(dt.timedelta(hours=8))
        groups = [[item("a.jpg", 0), item("b.mp4", 120, "VIDEO")], [item("c.jpg", 7200)]]
        manifest, index = imp.build_manifest(groups, "2026-01-01", tz)
        self.assertEqual(manifest["date"], "2026-01-01")
        self.assertEqual(len(manifest["moments"]), 2)
        m1 = manifest["moments"][0]
        self.assertEqual(m1["index"], 1)
        self.assertEqual(m1["media_types"], ["IMAGE", "VIDEO"])
        self.assertEqual(m1["tz"], "+08:00")
        self.assertEqual([f["path"] for f in m1["files"]], ["a.jpg", "b.mp4"])
        self.assertIn("title", m1)
        self.assertEqual(set(index), {"m01-01", "m01-02", "m02-01"})
        self.assertEqual(index["m01-02"]["type"], "VIDEO")
        self.assertTrue(manifest["moments"][0]["start_time"].endswith("+08:00"))

    def test_exif_time_without_exif(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "plain.jpg")
            Image.new("RGB", (32, 24), (10, 20, 30)).save(p)
            self.assertIsNone(imp.exif_time(p))
            t = imp.file_time(p, "IMAGE")
            self.assertGreater(t, 0)


if __name__ == "__main__":
    unittest.main()
