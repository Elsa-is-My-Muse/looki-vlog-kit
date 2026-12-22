"""make_bgm.py 轻量测试：风格表、音色函数、负起点混音。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import numpy as np  # noqa: E402

import make_bgm as bgm  # noqa: E402


class TestBgm(unittest.TestCase):
    def test_styles_table(self):
        for s in ("ambient", "piano", "lofi"):
            self.assertIn(s, bgm.STYLES)
            self.assertIn(s, bgm.STYLE_PARAMS)
            self.assertIn(s, bgm.DEFAULT_BPM)
        self.assertEqual(set(bgm.PLUCKS), {"ambient", "piano", "lofi"})

    def test_pluck_shapes_and_levels(self):
        for name, fn in bgm.PLUCKS.items():
            sig = fn(60, dur=1.0, brightness=0.5)
            self.assertEqual(len(sig), bgm.SR, name)
            self.assertTrue(np.all(np.isfinite(sig)), name)
            self.assertGreater(float(np.abs(sig).max()), 1e-4, name)

    def test_pad_shape(self):
        sig = bgm.pad_voice(60, 2.0, brightness=0.5, gain=1.0)
        self.assertEqual(len(sig), 2 * bgm.SR)
        self.assertTrue(np.all(np.isfinite(sig)))

    def test_add_negative_start_is_clipped(self):
        buf = np.zeros((100, 2))
        sig = np.ones(1000)
        bgm.add(buf, -0.0005, sig, pan=0.0)  # 24 个采样为负 → 不崩，只写入剩余部分
        self.assertGreater(float(buf.sum()), 0.0)
        self.assertEqual(buf.shape, (100, 2))

    def test_add_out_of_range_ignored(self):
        buf = np.zeros((100, 2))
        bgm.add(buf, 10.0, np.ones(100))
        self.assertEqual(float(np.abs(buf).sum()), 0.0)


if __name__ == "__main__":
    unittest.main()
