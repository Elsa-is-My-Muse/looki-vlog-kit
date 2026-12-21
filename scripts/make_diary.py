#!/usr/bin/env python
"""根据 Looki 的 manifest 数据生成一篇每日 Markdown 日记。"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent


def text(value: Any) -> str:
    """把任意字段安全转换为可写入 Markdown 的文本。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def compact(value: Any) -> str:
    """合并换行和连续空白。"""
    return " ".join(text(value).split())


def time_piece(value: Any) -> str:
    """按约定提取 HH:MM，短值则原样返回。"""
    value = text(value)
    return value[11:16] if len(value) >= 16 else value


def as_list(value: Any) -> list[Any]:
    """把常见的列表或接口包装安全转换为列表。"""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        data = value.get("data")
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data["items"]
        for key in ("items", "journals", "daily_summary", "summaries"):
            if isinstance(value.get(key), list):
                return value[key]
    return []


def read_optional_list(path: Path) -> list[Any]:
    """读取可选 JSON 列表，文件不存在或内容异常时返回空列表。"""
    try:
        with path.open(encoding="utf-8") as handle:
            return as_list(json.load(handle))
    except (OSError, json.JSONDecodeError, TypeError):
        return []


def media_counts(files: list[Any]) -> tuple[int, int]:
    """统计文件中的视频和图片数量。"""
    videos = images = 0
    for item in files:
        kind = text(item.get("media_type") if isinstance(item, dict) else "").upper()
        if kind.startswith("VIDEO"):
            videos += 1
        elif kind.startswith("IMAGE") or kind.startswith("PHOTO"):
            images += 1
    return videos, images


def _parse_location(value: Any) -> dict[str, Any]:
    """地点字段可能是 dict、JSON 字符串或空值，统一成 dict。"""
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {}
    return value if isinstance(value, dict) else {}


def location_line(moments: list[Any]) -> str:
    """从时刻或其文件的 location 里去重取地点：优先完整街道地址，否则取市区。"""
    streets: list[str] = []
    areas: list[str] = []
    for moment in moments:
        if not isinstance(moment, dict):
            continue
        candidates = [moment.get("location")]
        candidates += [f.get("location") for f in as_list(moment.get("files")) if isinstance(f, dict)]
        for raw in candidates:
            location = _parse_location(raw)
            if not location:
                continue
            street = compact(location.get("street"))
            if street and street not in streets:
                streets.append(street)
            locals_ = [compact(location.get(k)) for k in ("locality", "subLocality")]
            area = compact(" ".join(x for x in locals_ if x))
            if area and area not in areas:
                areas.append(area)
    return "、".join(streets) or "、".join(areas)


def md_cell(value: Any) -> str:
    """清理表格单元格中的换行和竖线。"""
    return compact(value).replace("|", r"\|")


def make_markdown(day: str, manifest: dict[str, Any], journals: list[Any], summaries: list[Any]) -> str:
    """根据数据组装完整的日记 Markdown。"""
    moments = [item for item in as_list(manifest.get("moments")) if isinstance(item, dict)]
    moments.sort(key=lambda item: text(item.get("start_time")))
    all_files = [file for moment in moments for file in as_list(moment.get("files"))]
    videos, images = media_counts(all_files)
    first_start = time_piece(moments[0].get("start_time")) if moments else ""
    last_end = time_piece(moments[-1].get("end_time")) if moments else ""
    places = location_line(moments)

    lines = [f"# {day} · 日记", "> 自动整理的 Looki 日记，素材与文案均来自本机数据。", "", "## 今日概览"]
    overview = [
        f"时刻数：{len(moments)}",
        f"文件数：{len(all_files)}（视频 {videos} / 图片 {images}）",
        f"时间范围：{first_start or '未知'}–{last_end or '未知'}",
    ]
    if places:
        overview.append(f"地点：{places}")
    lines.extend(f"- {item}" for item in overview)

    lines.extend(["", "## 时间线"])
    for moment in moments:
        start = time_piece(moment.get("start_time"))
        end = time_piece(moment.get("end_time"))
        title = compact(moment.get("title")) or "未命名时刻"
        lines.extend([f"### {start}–{end} · {title}"])
        description = text(moment.get("description"))
        if description:
            lines.extend([description, ""])
        audio = compact(moment.get("audio_summary"))
        if audio:
            lines.append(f"- 音频要点：{audio}")
        context = compact(moment.get("search_context"))
        if context:
            lines.append(f"- 标签：{context}")
        files = as_list(moment.get("files"))
        mv, mi = media_counts(files)
        lines.append(f"- 素材：{len(files)} 个文件（视频 {mv} / 图片 {mi}）")
        lines.append("")

    lines.extend(["## Looki 日记"])
    diary_items = []
    for entry in journals:
        if not isinstance(entry, dict) or text(entry.get("type")) != "DIARY":
            continue
        title = text(entry.get("title"))
        description = text(entry.get("description"))
        content = text(entry.get("content"))
        if title or description or content:
            diary_items.append((compact(title) or "未命名", description, content))
    if diary_items:
        for title, description, content in diary_items:
            lines.append(f"### {title}")
            if description:
                lines.extend([description, ""])
            if content:
                lines.extend([content, ""])
    else:
        lines.extend(["今天没有单独的日记。", ""])

    lines.append("## 每日总结")
    if summaries:
        for item in summaries:
            if isinstance(item, dict):
                on_date = text(item.get("on_date"))
                summary = text(item.get("summary"))
            else:
                on_date, summary = "", text(item)
            lines.append(f"- **{compact(on_date)}**：{summary}")
    else:
        lines.append("暂无每日总结。")

    lines.extend(["", "## 素材统计", "| 时刻 | 文件数 | 视频 | 图片 |", "| --- | ---: | ---: | ---: |"])
    for moment in moments:
        files = as_list(moment.get("files"))
        mv, mi = media_counts(files)
        label = f"{time_piece(moment.get('start_time'))}–{time_piece(moment.get('end_time'))} · {compact(moment.get('title')) or '未命名时刻'}"
        lines.append(f"| {md_cell(label)} | {len(files)} | {mv} | {mi} |")
    generated = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    lines.extend(["", f"*由 looki-vlog-kit 生成 · {generated}*"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="生成每日 Markdown 日记")
    parser.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    parser.add_argument("--out", help="输出 Markdown 路径")
    args = parser.parse_args()
    data_dir = ROOT / "data" / args.date
    manifest_path = data_dir / "manifest.json"
    with manifest_path.open(encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict):
        manifest = {}
    journals = as_list(manifest.get("journals")) if "journals" in manifest else read_optional_list(data_dir / "journals.json")
    summaries = as_list(manifest.get("daily_summary")) if "daily_summary" in manifest else read_optional_list(data_dir / "summary_daily.json")
    output = Path(args.out) if args.out else ROOT / "output" / args.date / f"日记_{args.date}.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(make_markdown(args.date, manifest, journals, summaries), encoding="utf-8")
    print(f"diary -> {output}")


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding="utf-8")
    main()
