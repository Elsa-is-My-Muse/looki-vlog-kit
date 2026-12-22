#!/usr/bin/env python
"""从一天的 Looki 视频中转写对白，并筛选适合分镜引用的短句。"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def ref_of(moment_index: int, file_pos: int) -> str:
    """按时刻和素材在时刻中的位置生成引用编号。"""
    return f"m{int(moment_index):02d}-{int(file_pos):02d}"


def _clean_text(text: str) -> str:
    """把标点和符号折成空格，并压缩连续空白。"""
    return " ".join(
        "".join(" " if unicodedata.category(char)[0] in "PS" else char
                for char in str(text)).split()
    )


def filter_segments(segments: list[dict], min_chars: int = 4,
                    max_chars: int = 40) -> list[dict]:
    """清理转写文本，过滤过短、过长或没有文字内容的片段。"""
    result = []
    for segment in segments:
        item = dict(segment)
        item["text"] = _clean_text(item.get("text", ""))
        if min_chars <= len(item["text"]) <= max_chars:
            result.append(item)
    return sorted(result, key=lambda item: (item["file_id"], item["start"]))


def _normalized(text: str) -> str:
    """生成忽略大小写、空白和标点符号的比较文本。"""
    return "".join(char.lower() for char in str(text)
                   if not char.isspace() and unicodedata.category(char)[0] not in "PS")


def dedupe_texts(quotes: list[dict], similarity: float = 0.85) -> list[dict]:
    """按文本相似度去掉重复句子，并保留先出现的条目。"""
    kept = []
    normalized = []
    for quote in quotes:
        text = _normalized(quote.get("text", ""))
        if any(difflib.SequenceMatcher(None, text, prior).ratio() >= similarity
               for prior in normalized):
            continue
        kept.append(quote)
        normalized.append(text)
    return kept


def _transcribe(model, path: Path, language: str | None):
    """转写单个视频，并兼容不支持 vad_filter 参数的版本。"""
    try:
        return model.transcribe(str(path), language=language, vad_filter=True)
    except TypeError:
        return model.transcribe(str(path), language=language)


def main() -> None:
    """读取当天清单，转写存在的视频并写出 dialogue.json。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=dt.date.today().isoformat(),
                        help="YYYY-MM-DD，默认今天")
    parser.add_argument("--limit", type=int, default=40, help="最多处理的视频数")
    parser.add_argument("--model", default="base", help="faster-whisper 模型名称")
    parser.add_argument("--lang", default="auto", help="语言代码，auto 表示自动检测")
    parser.add_argument("--out", type=Path, help="输出文件路径")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit 必须大于或等于 0")

    folder = ROOT / "data" / args.date
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    selected = []
    if args.limit:
        for moment in manifest["moments"]:
            for position, file in enumerate(moment["files"], 1):
                path = ROOT / file["path"]
                if file.get("media_type") == "VIDEO" and path.is_file():
                    selected.append((moment["index"], position, file, path))
                    if len(selected) >= args.limit:
                        break
            if len(selected) >= args.limit:
                break

    raw_segments = []
    if selected:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            print("缺少可选依赖 faster-whisper，请运行 pip install faster-whisper",
                  file=sys.stderr)
            raise SystemExit(1)
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        language = None if args.lang == "auto" else args.lang
        for moment_index, position, file, path in selected:
            segments, _ = _transcribe(model, path, language)
            for segment in segments:
                raw_segments.append({
                    "file_id": file["id"],
                    "ref": ref_of(moment_index, position),
                    "moment": moment_index,
                    "start": round(segment.start, 2),
                    "end": round(segment.end, 2),
                    "text": str(segment.text).strip(),
                })

    filtered = filter_segments(raw_segments)
    quotes = dedupe_texts([
        {key: segment[key] for key in ("ref", "file_id", "text", "start", "end")}
        for segment in filtered
    ])
    output = {
        "date": args.date,
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "model": args.model,
        "files_scanned": len(selected),
        "segment_count": len(raw_segments),
        "segments": raw_segments,
        "quotes": quotes,
    }
    dest = args.out or folder / "dialogue.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"scanned={len(selected)} segments={len(raw_segments)} quotes={len(quotes)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
