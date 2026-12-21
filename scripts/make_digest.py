#!/usr/bin/env python
"""把一段日期范围（一周 / 一个月）的 Looki 数据汇总成一篇 Markdown 回顾（周记 / 月记）。

用法:
    python scripts/make_digest.py --from-date 2026-12-15 --to-date 2026-12-21
    python scripts/make_digest.py --from-date 2026-12-01 --to-date 2026-12-31 --title 十二月月记

读取:
    data/<date>/manifest.json（范围内有数据的日期，缺的自动跳过）

输出:
    output/digest/<from>_<to>.md（--out 可改）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auto_storyboard import clip_text, compact, find_place, weekday_cn  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def iter_dates(start: str, end: str) -> list[str]:
    d0, d1 = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if d1 < d0:
        raise ValueError("--to-date 不能早于 --from-date")
    return [(d0 + dt.timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]


def load_days(start: str, end: str) -> list[dict]:
    """读取范围内所有存在 manifest.json 的日期。"""
    days: list[dict] = []
    for d in iter_dates(start, end):
        path = os.path.join(ROOT, "data", d, "manifest.json")
        if not os.path.exists(path):
            continue
        try:
            manifest = json.load(open(path, encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(manifest, dict):
            days.append({"date": d, "manifest": manifest})
    return days


def day_stats(manifest: dict) -> dict:
    moments = [m for m in (manifest.get("moments") or []) if isinstance(m, dict)]
    files = [f for m in moments for f in (m.get("files") or []) if isinstance(f, dict)]
    starts = [(m.get("start_time") or "")[11:16] for m in moments if m.get("start_time")]
    ends = [(m.get("end_time") or "")[11:16] for m in moments if m.get("end_time")]
    return {
        "moments": len(moments),
        "files": len(files),
        "videos": sum(1 for f in files if str(f.get("media_type", "")).upper().startswith("VIDEO")),
        "images": sum(1 for f in files if str(f.get("media_type", "")).upper().startswith("IMAGE")),
        "t_start": min(starts) if starts else "",
        "t_end": max(ends) if ends else "",
        "place": find_place(moments),
    }


def build_digest(start: str, end: str, days: list[dict], title: str = "Looki 回顾") -> str:
    total_days = len(iter_dates(start, end))
    all_stats = [day_stats(d["manifest"]) for d in days]
    n_moments = sum(s["moments"] for s in all_stats)
    n_files = sum(s["files"] for s in all_stats)
    n_videos = sum(s["videos"] for s in all_stats)
    n_images = sum(s["images"] for s in all_stats)
    places: list[str] = []
    for s in all_stats:
        if s["place"] and s["place"] not in places:
            places.append(s["place"])

    lines = [f"# {start} – {end} · {title}", "> 由 looki-vlog-kit 跨天汇总生成，数据来自本机 data/<date>/manifest.json。", "", "## 总览"]
    lines.append(f"- 有记录的天数：{len(days)} / {total_days}")
    lines.append(f"- 时刻总数：{n_moments}")
    lines.append(f"- 文件总数：{n_files}（视频 {n_videos} / 图片 {n_images}）")
    if places:
        lines.append(f"- 地点：{'、'.join(places)}")

    lines += ["", "## 每日一览", "| 日期 | 星期 | 时刻 | 文件 | 时间范围 | 地点 |", "| --- | --- | ---: | ---: | --- | --- |"]
    for d, s in zip(days, all_stats):
        md = d["date"][5:]
        rng = f"{s['t_start']}–{s['t_end']}" if s["t_start"] and s["t_end"] else "—"
        lines.append(f"| {md} | {weekday_cn(d['date'])} | {s['moments']} | {s['files']} | {rng} | {s['place'] or '—'} |")

    lines += ["", "## 每日片段"]
    for d, s in zip(days, all_stats):
        lines += ["", f"### {d['date'][5:]} {weekday_cn(d['date'])}"]
        moments = sorted([m for m in (d["manifest"].get("moments") or []) if isinstance(m, dict)],
                         key=lambda m: m.get("start_time") or "")
        if not moments:
            lines.append("（无时刻）")
            continue
        for m in moments:
            hhmm = (m.get("start_time") or "")[11:16] or "--:--"
            title_m = compact(m.get("title")) or "未命名时刻"
            desc = clip_text(m.get("description") or m.get("audio_summary") or "", 80)
            lines.append(f"- **{hhmm} · {title_m}**" + (f" — {desc}" if desc else ""))

    diary: list[tuple[str, str, str]] = []
    for d in days:
        for j in d["manifest"].get("journals") or []:
            if not isinstance(j, dict) or j.get("type") != "DIARY":
                continue
            jt = compact(j.get("title")) or "未命名"
            jd = compact(j.get("description") or j.get("content") or "")
            if jt or jd:
                diary.append((d["date"][5:], jt, jd))
    lines += ["", "## 日记摘录"]
    if diary:
        for md, jt, jd in diary:
            lines.append(f"- **{md} · {jt}**" + (f"：{jd}" if jd else ""))
    else:
        lines.append("这段时间没有单独的日记。")

    lines += ["", "## 素材统计", "| 日期 | 时刻数 | 文件数 | 视频 | 图片 |", "| --- | ---: | ---: | ---: | ---: |"]
    for d, s in zip(days, all_stats):
        lines.append(f"| {d['date']} | {s['moments']} | {s['files']} | {s['videos']} | {s['images']} |")

    generated = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    lines += ["", f"*由 looki-vlog-kit 生成 · {generated}*"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="生成跨天回顾（周记/月记）")
    ap.add_argument("--from-date", required=True, help="起始日期 YYYY-MM-DD")
    ap.add_argument("--to-date", required=True, help="结束日期 YYYY-MM-DD（含）")
    ap.add_argument("--title", default="Looki 回顾")
    ap.add_argument("--out", help="输出 Markdown 路径")
    args = ap.parse_args()

    days = load_days(args.from_date, args.to_date)
    if not days:
        raise SystemExit(f"{args.from_date} ~ {args.to_date} 之间没有找到 data/<date>/manifest.json，先用 fetch_day.py 拉取")
    out = args.out or os.path.join(ROOT, "output", "digest", f"{args.from_date}_{args.to_date}.md")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(build_digest(args.from_date, args.to_date, days, args.title))
    print(f"digest -> {out} ({len(days)} days)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
