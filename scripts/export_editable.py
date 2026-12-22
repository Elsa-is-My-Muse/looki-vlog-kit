#!/usr/bin/env python
"""从已有分镜和渲染缓存导出镜头表、EDL 和旁白字幕，无需重新渲染。

用法：python scripts/export_editable.py --date 2026-01-01 [--out DIR]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path, PureWindowsPath

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))
import build_video as bv  # noqa: E402


def _srt_time(stamp: str) -> str:
    """将 ASS 的时:分:秒.百分秒转换为 SRT 时间，处理秒数取整后的进位。"""
    h, m, s, cs = map(int, re.split(r"[:.]", stamp))
    minutes, s = divmod(m * 60 + s, 60)
    h, m = divmod(h * 60 + minutes, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{cs * 10:03d}"


def ass_to_srt(ass_text: str) -> str:
    """按 ASS 文件顺序提取普通场景和卡片的旁白，保留正文中的逗号和换行。"""
    cues = []
    for line in ass_text.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        fields = line.split(",", 9)
        if len(fields) != 10 or fields[3].strip() not in ("Narration", "NarrationCard"):
            continue
        start, end = _srt_time(fields[1]), _srt_time(fields[2])
        text = re.sub(r"\{\\[^}]*\}", "", fields[9]).replace(r"\N", "\n")
        cues.append(f"{len(cues) + 1}\n{start} --> {end}\n{text}\n")
    return "\n".join(cues)


def seconds_to_tc(t: float, fps: int = bv.FPS) -> str:
    """将秒数四舍五入到最近的整帧，输出非丢帧时间码。"""
    seconds, frames = divmod(int(t * fps + 0.5), fps)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frames:02d}"


def _scene_items(i, items, start, dur, index, natural_durations) -> list[dict]:
    """分配含交叉淡化的镜头时长，并将视频出点限制在原片范围内。"""
    if not items:
        return []
    sources = [index[it["ref"]] for it in items]
    caps = [natural_durations[src["path"]] * 1.95 if src["type"] == "VIDEO" else 9e9
            for src in sources]
    try:
        durations = bv.allocate(dur, items, caps)
    except Exception as exc:
        print(f"[warn] 场景 {i} 镜头分配失败（{exc}），改为均分时长", file=sys.stderr)
        n = len(items)
        durations = [(dur + (n - 1) * bv.XFADE) / n] * n

    shots = []
    offset = 0.0
    for it, src, length in zip(items, sources, durations):
        source_in, source_out = 0.0, length
        if src["type"] == "VIDEO":
            natural = natural_durations[src["path"]]
            source_in = 0.1 if natural > 1.2 else 0.0
            source_out = source_in + min(length, natural - source_in)
        shots.append({
            "ref": it["ref"], "file": src["path"], "media_type": src["type"], "kb": it.get("kb"),
            "timeline_start": start + offset, "timeline_end": start + offset + length,
            "source_in": source_in, "source_out": source_out,
        })
        offset += length - bv.XFADE
    return shots


def build_shotlist(date, storyboard, index, tts_durations: dict[int, float],
                   natural_durations: dict[str, float], fps=bv.FPS) -> dict:
    """根据场景索引对应的旁白时长和素材路径对应的自然时长重建时间线。"""
    scenes = []
    start = 0.0
    for i, sc in enumerate(storyboard["scenes"]):
        card = sc["type"] in ("title", "outro")
        lead = sc.get("lead", 0.8 if card else 0.45)
        tail = sc.get("tail", 1.4 if card else 0.75)
        minimum = sc.get("min", 5.0) if card else 2.5
        dur = round(max(tts_durations.get(i, 0.0) + lead + tail, minimum), 3)
        items = [] if card else _scene_items(i, sc["items"], start, dur, index, natural_durations)
        scenes.append({
            "index": i, "type": sc["type"], "start": start, "end": start + dur, "dur": dur,
            "label": sc.get("label"), "text": sc.get("text", ""), "items": items,
        })
        start += dur
    return {"date": date, "fps": fps, "total_duration": round(start, 3), "scenes": scenes}


def shotlist_to_edl(shotlist: dict, fps: int = bv.FPS) -> str:
    """按镜头顺序生成简版 CMX3600 EDL，保留素材原路径。"""
    lines = [f"TITLE: looki-vlog-kit {shotlist['date']}", "FCM: NON-DROP FRAME", ""]
    fields = ("source_in", "source_out", "timeline_start", "timeline_end")
    shots = (it for sc in shotlist["scenes"] for it in sc["items"])
    for number, it in enumerate(shots, 1):
        codes = " ".join(seconds_to_tc(it[key], fps) for key in fields)
        lines.extend([
            f"{number:03d}  AX       V     C        {codes}",
            f"* FROM CLIP NAME: {PureWindowsPath(it['file']).name}",
            f"* SOURCE FILE: {it['file']}",
            "",
        ])
    return "\n".join(lines)


def _mmss(t: float) -> str:
    """以分:秒显示时间，保留一位小数。"""
    minutes, tenths = divmod(int(t * 10 + 0.5), 600)
    return f"{minutes:02d}:{tenths / 10:04.1f}"


def shotlist_to_md(shotlist: dict) -> str:
    """按场景生成便于人工核对入出点的 Markdown 镜头表。"""
    lines = [f"# Shot list · {shotlist['date']}", ""]
    for sc in shotlist["scenes"]:
        heading = (f"## {_mmss(sc['start'])} – {_mmss(sc['end'])} · "
                   f"scene {sc['index']} ({sc['type']})")
        if sc["label"]:
            heading += f" · {sc['label']}"
        lines.extend([heading, ""])
        if not sc["items"]:
            continue
        lines.extend(["| 时间线起止 | 来源文件 | 源入出点 | ref |", "|---|---|---|---|"])
        for it in sc["items"]:
            lines.append(f"| {_mmss(it['timeline_start'])} – {_mmss(it['timeline_end'])} "
                         f"| {it['file']} | {_mmss(it['source_in'])} – {_mmss(it['source_out'])} "
                         f"| {it['ref']} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    """读取分镜和媒体时长，将可编辑物料写入指定目录。"""
    ap = argparse.ArgumentParser(description="从已有渲染缓存导出镜头表、EDL 和旁白字幕")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--out", type=Path, help="输出目录，默认 output/<date>/editable")
    args = ap.parse_args()
    day = args.date
    data = ROOT / "data" / day
    build = ROOT / "build" / day
    out = args.out or ROOT / "output" / day / "editable"
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("date", day) != day:
        print(f"[warn] manifest.json 中的日期与 {day} 不符", file=sys.stderr)
    story = json.loads((data / "storyboard.json").read_text(encoding="utf-8"))
    index = json.loads((ROOT / "preview" / day / "index.json").read_text(encoding="utf-8"))

    tts, natural = {}, {}
    for i, sc in enumerate(story["scenes"]):
        mp3 = build / "tts" / f"s{i:02d}.mp3"
        if mp3.is_file():
            tts[i] = bv.ffprobe_duration(str(mp3))
        if sc["type"] == "media":
            for it in sc["items"]:
                src = index[it["ref"]]
                path = src["path"]
                if src["type"] == "VIDEO" and path not in natural:
                    natural[path] = bv.ffprobe_duration(str(ROOT / path))

    shots = build_shotlist(day, story, index, tts, natural)
    out.mkdir(parents=True, exist_ok=True)
    (out / "shotlist.json").write_text(json.dumps(shots, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "shotlist.md").write_text(shotlist_to_md(shots), encoding="utf-8")
    (out / "timeline.edl").write_text(shotlist_to_edl(shots), encoding="utf-8")
    ass = build / "subs.ass"
    if ass.is_file():
        (out / "subtitles.srt").write_text(ass_to_srt(ass.read_text(encoding="utf-8-sig")), encoding="utf-8")
    else:
        print(f"[warn] 未找到 {ass}，跳过 subtitles.srt", file=sys.stderr)
    print(f"已导出 {len(shots['scenes'])} 个场景，共 {shots['total_duration']:.3f} 秒 → {out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
