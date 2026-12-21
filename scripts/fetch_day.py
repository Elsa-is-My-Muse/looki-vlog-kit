#!/usr/bin/env python
"""拉取某一天的 Looki 时刻 / 文件 / 日记 / 总结，并把原始媒体下载到本地。

用法:
    python scripts/fetch_day.py            # 默认今天
    python scripts/fetch_day.py --date 2026-01-15

产物:
    data/<date>/moments.json, journals.json, summary_daily.json, memory_overview.json
    data/<date>/files/<moment_id>.json
    data/<date>/manifest.json
    media/<date>/<NN>/<file_id>.<ext>

注意:
    媒体 temporary_url 是预签名地址，10 分钟后过期，所以脚本在同一次运行里完成下载。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import sys
import time
import urllib.parse

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from looki_cli import paged, run_cli  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ext_for(media_type: str, url: str) -> str:
    path = urllib.parse.urlparse(url).path
    suffix = os.path.splitext(path)[1].lower()
    if suffix in (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".m4a", ".mp3", ".wav", ".aac"):
        return suffix
    return {"IMAGE": ".jpg", "VIDEO": ".mp4", "AUDIO": ".m4a"}.get(media_type, ".bin")


def download(url: str, dest: str, tries: int = 3) -> int:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    last: Exception | None = None
    for attempt in range(tries):
        try:
            with requests.get(url, stream=True, timeout=(15, 120)) as r:
                r.raise_for_status()
                tmp = dest + ".part"
                n = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 18):
                        if chunk:
                            f.write(chunk)
                            n += len(chunk)
                os.replace(tmp, dest)
                return n
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"download failed: {url.split('?')[0]}: {last}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    day = args.date

    data_dir = os.path.join(ROOT, "data", day)
    media_dir = os.path.join(ROOT, "media", day)
    os.makedirs(os.path.join(data_dir, "files"), exist_ok=True)

    def save(name: str, obj: dict) -> None:
        with open(os.path.join(data_dir, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)

    # 1. 当天的数据
    moments = paged("moment", "list", "--date", day, "--limit", "100", "--sort", "asc")
    save("moments.json", {"code": 0, "detail": "OK", "data": {"items": moments}})

    for name, cli_args in [
        ("journals.json", ("journal", "list", "--date", day, "--limit", "100", "--sort", "asc")),
        ("summary_daily.json", ("summary", "list", "--type", "daily", "--date", day)),
        ("memory_overview.json", ("memory", "overview",)),
    ]:
        try:
            save(name, run_cli(*cli_args))
        except Exception as e:  # noqa: BLE001
            print(f"[warn] {name}: {e}")

    def load_items(name: str) -> list[dict]:
        try:
            return (json.load(open(os.path.join(data_dir, name), encoding="utf-8")).get("data") or {}).get("items") or []
        except Exception:  # noqa: BLE001
            return []

    journals = load_items("journals.json")
    summary = load_items("summary_daily.json")

    # 2. 每个时刻的文件列表 + 下载任务
    tasks: list[tuple[str, str, str]] = []  # (url, dest, label)
    manifest_moments = []
    seen_ids: set[str] = set()

    for idx, m in enumerate(moments, 1):
        mid = m["id"]
        files = paged("moment", "files", mid, "--limit", "100")
        save(os.path.join("files", f"{mid}.json"), {"code": 0, "detail": "OK", "data": {"items": files}})

        mdir = os.path.join(media_dir, f"{idx:02d}")
        entries = []
        for it in files:
            fid = it["id"]
            seen_ids.add(fid)
            fe = it.get("file") or {}
            url = fe.get("temporary_url")
            if not url:
                continue
            ext = ext_for(fe.get("media_type", ""), url)
            dest = os.path.join(mdir, f"{fid}{ext}")
            tasks.append((url, dest, f"{idx:02d}/{fid}"))
            entries.append({
                "id": fid,
                "media_type": fe.get("media_type"),
                "metadata": fe.get("metadata"),
                "created_at": it.get("created_at"),
                "location": it.get("location"),
                "path": os.path.relpath(dest, ROOT).replace("\\", "/"),
                "has_thumbnail": bool(it.get("thumbnail")),
            })

        cover = m.get("cover_file") or {}
        cover_entry = None
        cf_file = cover.get("file") or {}
        if cover.get("id") and cover["id"] not in seen_ids and cf_file.get("temporary_url"):
            cid = cover["id"]
            seen_ids.add(cid)
            url = cf_file["temporary_url"]
            ext = ext_for(cf_file.get("media_type", ""), url)
            dest = os.path.join(mdir, f"cover_{cid}{ext}")
            tasks.append((url, dest, f"{idx:02d}/cover"))
            cover_entry = {
                "id": cid,
                "media_type": cf_file.get("media_type"),
                "metadata": cf_file.get("metadata"),
                "path": os.path.relpath(dest, ROOT).replace("\\", "/"),
            }
        elif cover.get("id"):
            hit = next((e for e in entries if e["id"] == cover["id"]), None)
            if hit:
                cover_entry = {"id": hit["id"], "media_type": hit["media_type"], "metadata": hit["metadata"], "path": hit["path"]}

        loc = m.get("location")
        if isinstance(loc, str) and loc.startswith("{"):
            try:
                loc = json.loads(loc)
            except json.JSONDecodeError:
                pass

        manifest_moments.append({
            "index": idx,
            "id": mid,
            "title": m.get("title"),
            "description": m.get("description"),
            "media_types": m.get("media_types"),
            "date": m.get("date"),
            "tz": m.get("tz"),
            "start_time": m.get("start_time"),
            "end_time": m.get("end_time"),
            "location": loc,
            "search_context": m.get("search_context"),
            "audio_summary": m.get("audio_summary"),
            "cover": cover_entry,
            "files": entries,
        })
        print(f"  [{idx}/{len(moments)}] {m.get('title')}: {len(entries)} files")

    if not manifest_moments:
        print(f"no moments found for {day}")

    # 3. 并发下载（预签名 URL 10 分钟过期）
    print(f"downloading {len(tasks)} files -> {media_dir}")
    report = {"ok": 0, "failed": []}

    def job(t: tuple[str, str, str]):
        url, dest, label = t
        return label, dest, download(url, dest)

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(job, t): t for t in tasks}
        done = 0
        for fut in cf.as_completed(futs):
            label = futs[fut][2]
            done += 1
            try:
                fut.result()
                report["ok"] += 1
            except Exception as e:  # noqa: BLE001
                report["failed"].append({"label": label, "error": str(e)})
            if done % 20 == 0 or done == len(tasks):
                print(f"  {done}/{len(tasks)} done ({time.time() - t0:.1f}s)")

    for e in report["failed"]:
        print(f"  [fail] {e['label']}: {e['error']}")

    manifest = {
        "date": day,
        "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "moments": manifest_moments,
        "journals": journals,
        "daily_summary": summary,
        "download": report,
    }
    save("manifest.json", manifest)
    print(f"manifest -> {os.path.join(data_dir, 'manifest.json')}")
    print(f"done: ok={report['ok']} failed={len(report['failed'])}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
