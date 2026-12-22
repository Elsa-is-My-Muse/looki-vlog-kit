#!/usr/bin/env python
"""非 Looki 素材源：把任意本地照片 / 视频文件夹导入成 looki-vlog-kit 能直接用的 manifest + preview index。

用法:
    python scripts/import_folder.py --dir "D:/Photos/2026-01-01" --date 2026-01-01 [--gap-min 60]

之后不需要 Looki 账号，照常跑：
    python scripts/analyze_media.py  --date 2026-01-01
    python scripts/auto_storyboard.py --date 2026-01-01
    python scripts/build_video.py    --date 2026-01-01
    python scripts/make_diary.py     --date 2026-01-01

行为:
    - 递归扫描 --dir 下的图片（jpg/jpeg/png/webp/bmp）与视频（mp4/mov/m4v/webm/mkv）
    - 拍摄时间优先取 EXIF DateTimeOriginal，其次文件修改时间；按时间排序后，相邻间隔 >= --gap-min 分钟切成不同"时刻"
    - 文件路径：在仓库内的存相对路径，仓库外的存绝对路径（无需把素材搬进仓库）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VID_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def media_type_of(name: str) -> str | None:
    ext = os.path.splitext(name)[1].lower()
    if ext in IMG_EXTS:
        return "IMAGE"
    if ext in VID_EXTS:
        return "VIDEO"
    return None


def exif_time(path: str) -> float | None:
    """EXIF DateTimeOriginal（或 DateTime）→ epoch 秒；没有则返回 None。"""
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            for tag in (36867, 306):  # DateTimeOriginal, DateTime
                raw = exif.get(tag)
                if raw:
                    t = dt.datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S")
                    return t.timestamp()
    except Exception:  # noqa: BLE001
        return None
    return None


def file_time(path: str, media_type: str) -> float:
    if media_type == "IMAGE":
        t = exif_time(path)
        if t is not None:
            return t
    return os.path.getmtime(path)


def probe_video(path: str) -> dict:
    """ffprobe 取宽高与时长；失败返回空 dict。"""
    try:
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height:format=duration", "-of", "json", path],
            capture_output=True, text=True, timeout=30)
        d = json.loads(p.stdout or "{}")
        st = (d.get("streams") or [{}])[0]
        dur = float((d.get("format") or {}).get("duration") or 0)
        return {"width": int(st.get("width") or 0), "height": int(st.get("height") or 0),
                "duration_ms": int(dur * 1000) if dur > 0 else None}
    except Exception:  # noqa: BLE001
        return {"duration_ms": None}


def cluster_by_time(items: list[dict], gap_min: float = 60.0) -> list[list[dict]]:
    """items 需含 "ts"（epoch 秒）。按时间排序后，间隔 >= gap_min 分钟开新组。"""
    ordered = sorted(items, key=lambda x: (x["ts"], x.get("name", "")))
    groups: list[list[dict]] = []
    gap = gap_min * 60.0
    for it in ordered:
        if not groups or it["ts"] - groups[-1][-1]["ts"] >= gap:
            groups.append([it])
        else:
            groups[-1].append(it)
    return groups


def _iso(ts: float, tz: dt.tzinfo) -> str:
    return dt.datetime.fromtimestamp(ts, tz).isoformat(timespec="seconds")


def _tz_str(tz: dt.tzinfo) -> str:
    off = dt.datetime.now(tz).utcoffset() or dt.timedelta(0)
    total = int(off.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{total % 3600 // 60:02d}"


def build_manifest(groups: list[list[dict]], day: str, tz: dt.tzinfo) -> tuple[dict, dict]:
    """groups: 每组的条目 {name, path(已转为仓库相对或绝对), media_type, ts, metadata} → (manifest, preview_index)。"""
    tz_s = _tz_str(tz)
    moments, index = [], {}
    for mi, grp in enumerate(groups, 1):
        files = []
        types = set()
        for fi, it in enumerate(grp, 1):
            fid = f"{mi}-{fi}-{it['name']}"
            ref = f"m{mi:02d}-{fi:02d}"
            types.add(it["media_type"])
            files.append({
                "id": fid, "media_type": it["media_type"], "metadata": it.get("metadata") or {},
                "created_at": _iso(it["ts"], tz), "location": None, "path": it["path"], "has_thumbnail": False,
            })
            index[ref] = {"path": it["path"], "id": fid, "type": it["media_type"], "created_at": _iso(it["ts"], tz)}
        start, end = grp[0]["ts"], grp[-1]["ts"]
        moments.append({
            "index": mi, "id": f"folder-{day}-{mi}",
            "title": f"{dt.datetime.fromtimestamp(start, tz).strftime('%H:%M')} 的片段",
            "description": "", "media_types": sorted(types), "date": day, "tz": tz_s,
            "start_time": _iso(start, tz), "end_time": _iso(max(end, start + 60), tz),
            "location": None, "search_context": None, "audio_summary": None, "cover": None, "files": files,
        })
    manifest = {
        "date": day,
        "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "import_folder",
        "moments": moments, "journals": [], "daily_summary": [],
        "download": {"ok": 0, "failed": []},
    }
    return manifest, index


def _store_path(abs_path: str) -> str:
    rel = os.path.relpath(abs_path, ROOT)
    if rel.startswith(".."):
        return os.path.abspath(abs_path).replace("\\", "/")
    return rel.replace("\\", "/")


def main() -> None:
    ap = argparse.ArgumentParser(description="把本地照片/视频文件夹导入为 manifest + preview index")
    ap.add_argument("--dir", required=True, help="素材文件夹（递归扫描）")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--gap-min", type=float, default=60.0, help="相邻文件间隔超过多少分钟算新时刻（默认 60）")
    args = ap.parse_args()

    src = os.path.abspath(args.dir)
    if not os.path.isdir(src):
        raise SystemExit(f"文件夹不存在: {src}")
    items = []
    for base, _dirs, names in os.walk(src):
        for n in names:
            mt = media_type_of(n)
            if not mt:
                continue
            p = os.path.join(base, n)
            try:
                ts = file_time(p, mt)
            except OSError:
                continue
            if mt == "IMAGE":
                try:
                    with Image.open(p) as im:
                        w, h = im.size
                    meta = {"width": w, "height": h, "duration_ms": None}
                except Exception:  # noqa: BLE001
                    continue
            else:
                meta = probe_video(p)
            items.append({"name": n, "path": _store_path(p), "media_type": mt, "ts": ts, "metadata": meta})
    if not items:
        raise SystemExit(f"在 {src} 下没有找到支持的图片/视频文件")

    groups = cluster_by_time(items, args.gap_min)
    tz = dt.datetime.now().astimezone().tzinfo
    manifest, index = build_manifest(groups, args.date, tz)

    data_dir = os.path.join(ROOT, "data", args.date)
    prev_dir = os.path.join(ROOT, "preview", args.date)
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(prev_dir, exist_ok=True)
    with open(os.path.join(data_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(prev_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(f"imported {len(items)} files -> {len(groups)} moments  (data/{args.date}/manifest.json, preview/{args.date}/index.json)")
    print("next:  python scripts/analyze_media.py --date %s && python scripts/auto_storyboard.py --date %s && python scripts/build_video.py --date %s"
          % (args.date, args.date, args.date))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
