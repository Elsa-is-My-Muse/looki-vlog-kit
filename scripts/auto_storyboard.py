#!/usr/bin/env python
"""不靠 AI 也能出片：根据 manifest（+ analysis.json）自动生成一份朴素但可用的 storyboard.json。

有 AI 智能体时，按 skills/looki-daily-vlog/SKILL.md 人工挑镜头写旁白效果更好；
这个脚本是兜底：每个时刻挑 1–3 个质量分最高的镜头，旁白取自时刻描述/音频摘要。

用法:
    python scripts/auto_storyboard.py --date 2026-12-21 [--force] [--max-scenes 10]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
BAD_FLAGS = {"duplicate", "blurry", "dark", "overexposed", "shaky"}
SENT_END = "。！？；"


def weekday_cn(day: str) -> str:
    return WEEKDAYS[dt.date.fromisoformat(day).weekday()]


def compact(s: str | None) -> str:
    return " ".join((s or "").split())


def clip_text(text: str, limit: int = 70) -> str:
    """把描述压成一句适合口播的旁白（≤ limit 字）。"""
    s = compact(text).replace("用户本人", "我").replace("用户", "我")
    if not s:
        return ""
    if len(s) <= limit:
        return s if s[-1] in "。！？…" else s + "。"
    head = s[:limit]
    cut = max(head.rfind(c) for c in SENT_END)
    if cut >= max(3, limit // 3):
        return head[:cut + 1]
    return head.rstrip("，、；：,; ") + "…"


def _loc_dict(value) -> dict:
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {}
    return value if isinstance(value, dict) else {}


def find_place(moments: list[dict]) -> str:
    """从时刻或文件的 location 里取城市名（locality），去重拼接。"""
    places: list[str] = []
    for m in moments:
        cands = [m.get("location")] + [f.get("location") for f in m.get("files") or [] if isinstance(f, dict)]
        for raw in cands:
            loc = _loc_dict(raw)
            city = compact(loc.get("locality"))
            if city and city not in places:
                places.append(city)
            if places:
                return places[0]
    return ""


def ref_of(moment: dict, i: int) -> str:
    """与 contact_sheet.py 一致的镜头编号：m<时刻序号两位>-<文件序号两位>。"""
    return f"m{int(moment['index']):02d}-{i:02d}"


def score_of(analysis: dict, ref: str, file_id: str) -> tuple[float, set[str]]:
    entry = (analysis.get("files") or {}).get(file_id) or {}
    if not entry:
        # 没分析过：用 ref 反查不了分，按 0.5 中性分
        for e in (analysis.get("files") or {}).values():
            if e.get("ref") == ref:
                entry = e
                break
    return float(entry.get("score", 0.5)), set(entry.get("flags") or [])


def pick_items(moment: dict, analysis: dict, max_items: int = 3) -> list[dict]:
    """挑镜头：优先无问题标签的高分镜头，视频至多 1 个打头，其余按分数补齐。"""
    scored = []
    for i, f in enumerate(moment.get("files") or [], 1):
        ref = ref_of(moment, i)
        score, flags = score_of(analysis, ref, f.get("id", ""))
        scored.append({"ref": ref, "media_type": f.get("media_type"), "score": score, "flags": flags})
    good = [s for s in scored if not (s["flags"] & BAD_FLAGS)]
    pool = good or sorted(scored, key=lambda s: -s["score"])[:1]
    if not pool:
        return []
    pool.sort(key=lambda s: -s["score"])
    picked: list[dict] = []
    vid = next((s for s in pool if s["media_type"] == "VIDEO"), None)
    if vid:
        picked.append(vid)
    for s in pool:
        if len(picked) >= max_items:
            break
        if s not in picked:
            picked.append(s)
    return [{"ref": s["ref"]} for s in picked]


def best_bg(moments: list[dict], analysis: dict, exclude: str | None = None) -> str | None:
    best: tuple[float, str] | None = None
    for m in moments:
        for i, f in enumerate(m.get("files") or [], 1):
            ref = ref_of(m, i)
            if ref == exclude:
                continue
            score, flags = score_of(analysis, ref, f.get("id", ""))
            if flags & BAD_FLAGS:
                continue
            if f.get("media_type") != "IMAGE":  # 卡片背景用图片更稳
                continue
            if best is None or score > best[0]:
                best = (score, ref)
    if best:
        return best[1]
    # 兜底：任何一张
    for m in moments:
        for i, f in enumerate(m.get("files") or [], 1):
            if f.get("media_type") == "IMAGE" and ref_of(m, i) != exclude:
                return ref_of(m, i)
    return None


def narration_for(moment: dict) -> str:
    text = clip_text(moment.get("description") or "", 70)
    if not text:
        text = clip_text(moment.get("audio_summary") or "", 70)
    if not text:
        text = compact(moment.get("title")) or "这一刻"
    return text


def build_storyboard(manifest: dict, analysis: dict | None = None, max_scenes: int = 10,
                     voice: str = "zh-CN-XiaoxiaoNeural", rate: str = "+6%") -> dict:
    analysis = analysis or {}
    moments = sorted([m for m in manifest.get("moments") or [] if isinstance(m, dict)],
                     key=lambda m: m.get("start_time") or "")
    if not moments:
        raise ValueError("manifest 里没有时刻数据")
    if len(moments) > max_scenes:
        step = (len(moments) - 1) / (max_scenes - 1)
        moments = [moments[round(k * step)] for k in range(max_scenes)]

    day = manifest.get("date") or moments[0].get("date") or dt.date.today().isoformat()
    d = dt.date.fromisoformat(day)
    city = find_place(moments)
    t0 = min((m.get("start_time") or "")[11:16] for m in moments)
    t1 = max((m.get("end_time") or "")[11:16] for m in moments)
    checks = {"noon": "中午", "afternoon": "下午", "evening": "傍晚"}
    _ = checks  # 预留给更细的口播，不影响输出
    title_bg = best_bg(moments, analysis) or ref_of(moments[0], 1)
    outro_bg = best_bg(moments, analysis, exclude=title_bg) or title_bg

    weekday = weekday_cn(day)
    subtitle = weekday + (f" · {city}" if city else "")
    scenes: list[dict] = [{
        "type": "title",
        "text": f"{d.month}月{d.day}日，{weekday}" + (f"，{city}" if city else "") + "。这是 Looki 镜头里，我的一天。",
        "lead": 0.8, "tail": 1.2, "min": 5.5,
    }]
    for m in moments:
        items = pick_items(m, analysis, 3)
        if not items:
            continue
        start = (m.get("start_time") or "")[11:16]
        title = compact(m.get("title")) or "未命名时刻"
        scenes.append({
            "type": "media",
            "label": f"{start} · {title}",
            "text": narration_for(m),
            "items": items,
        })
    n_files = sum(len(m.get("files") or []) for m in moments)
    scenes.append({
        "type": "outro",
        "text": f"这就是我的{d.month}月{d.day}号。{len(moments)} 个时刻，{n_files} 个文件，平凡，但被认真记录着。明天见。",
        "lead": 0.9, "tail": 1.8, "min": 6.0,
    })
    return {
        "voice": voice,
        "rate": rate,
        "generator": "auto_storyboard",
        "title_card": {
            "bg": title_bg,
            "kicker": "LOOKI · 今日回顾",
            "title": f"{d.year}年{d.month}月{d.day}日",
            "subtitle": subtitle,
            "footer": "{moments} 个时刻 · {files} 个文件 · {t_start}—{t_end}",
        },
        "outro_card": {
            "bg": outro_bg,
            "kicker": "TODAY IN NUMBERS",
            "title": "今天，被认真记录。",
            "subtitle": "从 {t_start} 到 {t_end}，镜头替我记住了这些：",
            "stats": [
                ["{moments}", "个时刻"],
                ["{files}", "个文件"],
                ["{videos} / {images}", "视频 / 图片"],
                ["{span}", "记录时长"],
            ],
            "footer": "Looki × looki-vlog-kit · {date}",
        },
        "scenes": scenes,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="自动生成兜底分镜 storyboard.json")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的 storyboard.json")
    ap.add_argument("--max-scenes", type=int, default=10)
    ap.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    ap.add_argument("--rate", default="+6%")
    args = ap.parse_args()

    data_dir = os.path.join(ROOT, "data", args.date)
    out_path = os.path.join(data_dir, "storyboard.json")
    if os.path.exists(out_path) and not args.force:
        print(f"storyboard 已存在，跳过: {out_path}（--force 可覆盖）")
        return
    manifest = json.load(open(os.path.join(data_dir, "manifest.json"), encoding="utf-8"))
    analysis = {}
    ap_path = os.path.join(data_dir, "analysis.json")
    if os.path.exists(ap_path):
        analysis = json.load(open(ap_path, encoding="utf-8"))
    story = build_storyboard(manifest, analysis, args.max_scenes, args.voice, args.rate)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(story, f, ensure_ascii=False, indent=2)
    print(f"auto storyboard -> {out_path} ({len(story['scenes'])} scenes)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
