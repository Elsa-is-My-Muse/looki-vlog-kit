#!/usr/bin/env python
"""把一段日期范围（一周 / 一个月）里各天的精华镜头剪成「回顾视频」（周回顾 / 月回顾）。

用法:
    python scripts/make_recap.py --from-date 2026-12-15 --to-date 2026-12-21
    python scripts/make_recap.py --from-date 2026-12-01 --to-date 2026-12-31 --title 月回顾 --theme cool

做法:
    1. 读取范围内每天的 data/<date>/manifest.json（有 analysis.json 就用它的分数）
    2. 每天挑 1 个最有分量的时刻 × 最多 N 个最高分镜头（跳过 duplicate/blurry/dark/overexposed/shaky）
    3. 合成 data/<from>_<to>/manifest.json + preview/<from>_<to>/index.json + storyboard.json
    4. 调用 build_video.py 渲染 → output/<from>_<to>/回顾视频_<from>_<to>.mp4

范围内的那些天需要先用 fetch_day.py 拉取并下载好媒体；没拉取或有问题的天会跳过。
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auto_storyboard import BAD_FLAGS, clip_text, compact, find_place, weekday_cn  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEMES = ["warm", "cool", "mint", "rose", "mono"]


def date_range(start: str, end: str) -> list[str]:
    d0, d1 = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if d1 < d0:
        raise ValueError("--to-date 不能早于 --from-date")
    return [(d0 + dt.timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]


def file_score(analysis: dict, file_id: str) -> tuple[float, set[str]]:
    entry = (analysis.get("files") or {}).get(file_id) or {}
    return float(entry.get("score", 0.5)), set(entry.get("flags") or [])


def pick_day_shots(moment: dict, analysis: dict, max_shots: int = 2) -> list[dict]:
    """在一个时刻里挑最多 max_shots 个镜头：优先无问题标签的高分镜头，视频至多 1 个打头。"""
    scored = []
    for f in moment.get("files") or []:
        if not isinstance(f, dict) or not f.get("path"):
            continue
        score, flags = file_score(analysis, str(f.get("id", "")))
        scored.append({"file": f, "score": score, "flags": flags})
    if not scored:
        return []
    good = [s for s in scored if not (s["flags"] & BAD_FLAGS)]
    pool = good or sorted(scored, key=lambda s: -s["score"])[:1]
    pool.sort(key=lambda s: -s["score"])
    picked: list[dict] = []
    vid = next((s for s in pool if s["file"].get("media_type") == "VIDEO"), None)
    if vid:
        picked.append(vid)
    for s in pool:
        if len(picked) >= max_shots:
            break
        if s not in picked:
            picked.append(s)
    return [s["file"] for s in picked]


def best_moment(moments: list[dict], analysis: dict, max_shots: int = 2) -> tuple[dict | None, list[dict]]:
    """返回当天最有分量的（时刻, 镜头列表）：按挑出镜头的最高分比较，同分取文件更多的。"""
    best: tuple[tuple[float, int], dict, list[dict]] | None = None
    for m in moments:
        if not isinstance(m, dict):
            continue
        shots = pick_day_shots(m, analysis, max_shots)
        if not shots:
            continue
        top_score = max(file_score(analysis, str(f.get("id", "")))[0] for f in shots)
        key = (top_score, len(m.get("files") or []))
        if best is None or key > best[0]:
            best = (key, m, shots)
    if best is None:
        return None, []
    return best[1], best[2]


def narration_for_day(manifest: dict, moment: dict, prefer_summary: bool = True) -> str:
    if prefer_summary:
        for item in manifest.get("daily_summary") or []:
            if isinstance(item, dict) and compact(item.get("summary")):
                if not item.get("on_date") or item.get("on_date") == moment.get("date") or not moment.get("date"):
                    text = clip_text(item.get("summary") or "", 60)
                    if text:
                        return text
    text = clip_text(moment.get("description") or "", 60)
    if not text:
        text = clip_text(moment.get("audio_summary") or "", 60)
    return text or compact(moment.get("title")) or "这一天"


def _pick_bg(entries: list[dict], index: dict, exclude: str | None = None) -> str:
    """在所有挑出的镜头里选一张图作为卡片背景（按分数），不行就用任意镜头兜底。"""
    best: tuple[float, str] | None = None
    for e in entries:
        for ref, meta in e["refs"].items():
            if ref == exclude:
                continue
            f = index[ref]
            if f.get("type") != "IMAGE":
                continue
            sc, flags = file_score(e["analysis"], str(f.get("id", "")))
            if flags & BAD_FLAGS:
                continue
            if best is None or sc > best[0]:
                best = (sc, ref)
    if best:
        return best[1]
    for e in entries:
        for ref in e["refs"]:
            if ref != exclude and index[ref].get("type") == "IMAGE":
                return ref
    return next((ref for e in entries for ref in e["refs"] if ref != exclude), "")


def build_recap(start: str, end: str, days: list[dict], title: str = "回顾", max_shots: int = 2,
                theme: str | None = None, voice: str = "zh-CN-XiaoxiaoNeural", rate: str = "+6%",
                music: dict | None = None, mode: str = "highlights") -> tuple[dict, dict, dict]:
    """days: [{"date", "manifest", "analysis"}] → (manifest, index, storyboard)。

    mode="highlights"：每天只挑最有分量的一个时刻（周/月回顾）；mode="full"：把范围内所有时刻按时间顺序全量剪进来（长版 vlog）。
    """
    entries: list[dict] = []
    if mode == "full":
        for d in days:
            manifest = d.get("manifest") or {}
            analysis = d.get("analysis") or {}
            moments = sorted([m for m in (manifest.get("moments") or []) if isinstance(m, dict)],
                             key=lambda m: m.get("start_time") or "")
            for moment in moments:
                shots = pick_day_shots(moment, analysis, max_shots)
                if not shots:
                    continue
                entries.append({"date": d["date"], "moment": moment, "shots": shots, "analysis": analysis,
                                "manifest": manifest})
    else:
        for d in days:
            manifest = d.get("manifest") or {}
            analysis = d.get("analysis") or {}
            moments = sorted([m for m in (manifest.get("moments") or []) if isinstance(m, dict)],
                             key=lambda m: m.get("start_time") or "")
            moment, shots = best_moment(moments, analysis, max_shots)
            if not moment or not shots:
                continue
            entries.append({"date": d["date"], "moment": moment, "shots": shots, "analysis": analysis,
                            "manifest": manifest})
    if not entries:
        raise ValueError("范围内没有找到带可用镜头的时刻数据，先用 fetch_day.py 拉取那些天")

    range_key = f"{start}_{end}"
    recap_moments: list[dict] = []
    index: dict[str, dict] = {}
    for i, e in enumerate(entries, 1):
        moment = copy.deepcopy(e["moment"])
        moment["index"] = i
        shots = copy.deepcopy(e["shots"])
        moment["files"] = shots
        moment["date"] = e["date"]
        recap_moments.append(moment)
        e["refs"] = {}
        for k, f in enumerate(shots, 1):
            ref = f"m{i:02d}-{k:02d}"
            e["refs"][ref] = f.get("id", "")
            index[ref] = {"path": f["path"], "id": f.get("id", ""), "type": f.get("media_type", "IMAGE"),
                          "created_at": f.get("created_at")}
    n_days = len(entries)

    all_moments = [m for d in days for m in ((d.get("manifest") or {}).get("moments") or []) if isinstance(m, dict)]
    city = find_place([e["moment"] for e in entries]) or find_place(all_moments)
    d0, d1 = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    span_title = f"{d0.month}月{d0.day}日 – {d1.month}月{d1.day}日"
    title_bg = _pick_bg(entries, index)
    outro_bg = _pick_bg(entries, index, exclude=title_bg) or title_bg

    intro = (f"{d0.month}月{d0.day}日到{d1.month}月{d1.day}日，{n_days}天的记录，按时间顺序全部剪进来。"
             if mode == "full" else
             f"{d0.month}月{d0.day}日到{d1.month}月{d1.day}日，{n_days}天的记录里，挑出了这些片段。")
    scenes: list[dict] = [{
        "type": "title",
        "text": intro,
        "lead": 0.8, "tail": 1.2, "min": 5.0,
    }]
    for e in entries:
        ed = dt.date.fromisoformat(e["date"])
        hhmm = (e["moment"].get("start_time") or "")[11:16]
        prefix = (f"{ed.month:02d}-{ed.day:02d} {hhmm}" if (mode == "full" and hhmm)
                  else f"{ed.month:02d}-{ed.day:02d} {weekday_cn(e['date'])}")
        scenes.append({
            "type": "media",
            "label": f"{prefix} · {compact(e['moment'].get('title')) or '时刻'}",
            "text": narration_for_day(e["manifest"], e["moment"], prefer_summary=(mode != "full")),
            "items": [{"ref": ref} for ref in e["refs"]],
        })
    scenes.append({
        "type": "outro",
        "text": f"回顾就到这里。{n_days}天里，{len(recap_moments)}个瞬间，平凡，但被认真记录着。",
        "lead": 0.9, "tail": 1.8, "min": 6.0,
    })

    storyboard = {
        "voice": voice,
        "rate": rate,
        "generator": "make_recap",
        "output_prefix": "回顾视频",
        "theme": theme or "warm",
        "title_card": {
            "bg": title_bg,
            "kicker": f"LOOKI · {title}",
            "title": span_title,
            "subtitle": f"{n_days} 天" + (f" · {city}" if city else ""),
            "footer": "{days} 天 · {moments} 个时刻 · {files} 个镜头",
        },
        "outro_card": {
            "bg": outro_bg,
            "kicker": "IN NUMBERS",
            "title": "这些天，被认真记录。",
            "subtitle": "挑出来的 {days} 天里，镜头记住了这些：",
            "stats": [
                ["{days}", "天"],
                ["{moments}", "个时刻"],
                ["{files}", "个镜头"],
                ["{videos} / {images}", "视频 / 图片"],
            ],
            "footer": f"Looki × looki-vlog-kit · {start} – {end}",
        },
        "scenes": scenes,
    }
    if music:
        storyboard["music"] = music
    manifest = {
        "date": range_key,
        "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "moments": recap_moments,
        "journals": [],
        "daily_summary": [],
        "download": {"ok": 0, "failed": []},
        "recap": {"from_date": start, "to_date": end, "days": n_days},
    }
    return manifest, index, storyboard


def load_days(start: str, end: str) -> list[dict]:
    days: list[dict] = []
    for d in date_range(start, end):
        path = os.path.join(ROOT, "data", d, "manifest.json")
        if not os.path.exists(path):
            continue
        try:
            manifest = json.load(open(path, encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        analysis = None
        ap = os.path.join(ROOT, "data", d, "analysis.json")
        if os.path.exists(ap):
            try:
                analysis = json.load(open(ap, encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                analysis = None
        days.append({"date": d, "manifest": manifest, "analysis": analysis})
    return days


def main() -> None:
    ap = argparse.ArgumentParser(description="跨天精华回顾视频（周回顾 / 月回顾）")
    ap.add_argument("--from-date", required=True, help="起始日期 YYYY-MM-DD")
    ap.add_argument("--to-date", required=True, help="结束日期 YYYY-MM-DD（含）")
    ap.add_argument("--title", default="回顾", help="标题里的类型名，如 周回顾 / 月回顾")
    ap.add_argument("--shots", type=int, default=2, help="每天/每时刻最多几个镜头（默认 2）")
    ap.add_argument("--mode", choices=["highlights", "full"], default="highlights",
                    help="highlights=每天挑一个精华时刻（默认，周/月回顾）；full=范围内所有时刻按时间顺序全量剪（长版 vlog）")
    ap.add_argument("--theme", choices=THEMES, default="warm")
    ap.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    ap.add_argument("--rate", default="+6%")
    ap.add_argument("--music-seed", type=int, default=None)
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    ap.add_argument("--no-render", action="store_true", help="只生成 manifest / storyboard，不渲染视频")
    args = ap.parse_args()

    days = load_days(args.from_date, args.to_date)
    if not days:
        raise SystemExit(f"{args.from_date} ~ {args.to_date} 之间没有 data/<date>/manifest.json，先用 fetch_day.py 拉取")
    music = {}
    if args.music_seed is not None:
        music["seed"] = args.music_seed
    if args.bpm is not None:
        music["bpm"] = args.bpm
    manifest, index, story = build_recap(args.from_date, args.to_date, days, args.title, args.shots,
                                          args.theme, args.voice, args.rate, music or None, args.mode)
    key = f"{args.from_date}_{args.to_date}"
    data_dir = os.path.join(ROOT, "data", key)
    prev_dir = os.path.join(ROOT, "preview", key)
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(prev_dir, exist_ok=True)
    with open(os.path.join(data_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(prev_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    with open(os.path.join(data_dir, "storyboard.json"), "w", encoding="utf-8") as f:
        json.dump(story, f, ensure_ascii=False, indent=2)
    print(f"recap data -> data/{key}/ (manifest, storyboard) + preview/{key}/index.json; "
          f"{manifest['recap']['days']} days, {len(manifest['moments'])} moments")
    if args.no_render:
        return
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "build_video.py"), "--date", key, "--aspect", args.aspect]
    subprocess.run(cmd, check=True)
    suffix = "" if args.aspect == "16:9" else "竖版"
    print(f"recap video -> {os.path.join(ROOT, 'output', key, f'回顾视频{suffix}_{key}.mp4')}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
