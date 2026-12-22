"""make_demo.py 多语言文案表测试（不渲染）。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import make_demo as md  # noqa: E402


class TestDemoTexts(unittest.TestCase):
    def test_langs_complete(self):
        for lang in ("en", "zh"):
            tx = md.TEXTS[lang]
            self.assertEqual(len(tx["scenes"]), 5)
            refs = [i["ref"] for s in tx["scenes"] if s["type"] == "media" for i in s["items"]]
            self.assertEqual(refs, ["m01-01", "m02-01", "m02-02", "m03-01", "m03-02"])
            self.assertTrue(all(s.get("text") for s in tx["scenes"]))
            self.assertTrue(tx["voice"])
            self.assertEqual(len(tx["moments"]), 3)

    def test_english_is_default(self):
        self.assertTrue(md.TEXTS["en"]["voice"].startswith("en-US"))
        self.assertEqual(md.TEXTS["en"]["demo_gif"], "demo.gif")
        self.assertEqual(md.TEXTS["zh"]["demo_gif"], "demo.zh.gif")
        self.assertNotEqual(md.DEMO_DATES["en"], md.DEMO_DATES["zh"])  # 避免 TTS 缓存互相覆盖


if __name__ == "__main__":
    unittest.main()
