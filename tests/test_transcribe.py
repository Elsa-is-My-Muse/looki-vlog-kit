"""transcribe.py 的离线单元测试。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import transcribe


class TranscribeTests(unittest.TestCase):
    def test_filter_segments(self):
        segments = [
            {"file_id": "b", "start": 0, "text": "正常保留"},
            {"file_id": "a", "start": 2, "text": "太短"},
            {"file_id": "a", "start": 1, "text": "！、。"},
            {"file_id": "a", "start": 0, "text": "这是一句很长很长很长很长很长很长的话呀"},
        ]
        result = transcribe.filter_segments(segments, min_chars=3, max_chars=12)
        self.assertEqual([item["text"] for item in result], ["正常保留"])

    def test_filter_order_and_whitespace(self):
        segments = [
            {"file_id": "z", "start": 1, "text": "  今天天气，真不错！ "},
            {"file_id": "a", "start": 2, "text": "我喜欢这"},
            {"file_id": "a", "start": 1, "text": "今天阳光真好"},
        ]
        result = transcribe.filter_segments(segments)
        self.assertEqual([item["file_id"] for item in result], ["a", "a", "z"])
        self.assertEqual(result[-1]["text"], "今天天气 真不错")

    def test_dedupe_texts(self):
        quotes = [
            {"text": "今天的天气真不错！"},
            {"text": "今天的天气真不错"},
            {"text": "我准备回家吃饭"},
        ]
        result = transcribe.dedupe_texts(quotes)
        self.assertEqual(len(result), 2)
        self.assertIs(result[0], quotes[0])
        self.assertIs(result[1], quotes[2])

    def test_ref_of(self):
        self.assertEqual(transcribe.ref_of(3, 2), "m03-02")


if __name__ == "__main__":
    unittest.main()
