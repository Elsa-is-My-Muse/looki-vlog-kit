#!/usr/bin/env python
"""为每个时刻生成带编号的缩略图拼版，方便挑选镜头。

用法: python scripts/contact_sheet.py [--date YYYY-MM-DD]  (默认今天)
输出: preview/<date>/m<NN>_p<K>.jpg + preview/<date>/index.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fonts import find_font_bold  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CELL_W, CELL_H = 480, 360
COLS, ROWS = 4, 4
FONT_PATH = find_font_bold()


def font(size: int) -> ImageFont.FreeTypeFont:
    try:
        if FONT_PATH:
            return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        pass
    return ImageFont.load_default()


def video_frame(path: str, dest: str, duration_ms: int | None) -> None:
    t = 0.5
    if duration_ms and duration_ms > 2500:
        t = min(duration_ms / 1000 * 0.35, 2.5)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", path,
        "-frames:v", "1", "-vf", f"scale={CELL_W}:{CELL_H}:force_original_aspect_ratio=decrease,"
        f"pad={CELL_W}:{CELL_H}:(ow-iw)/2:(oh-ih)/2:color=0x111111", dest,
    ]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or not os.path.exists(dest):
        # 尝试从 0 秒取帧
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-frames:v", "1", "-vf",
                        f"scale={CELL_W}:{CELL_H}:force_original_aspect_ratio=decrease,"
                        f"pad={CELL_W}:{CELL_H}:(ow-iw)/2:(oh-ih)/2:color=0x111111", dest], capture_output=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    args = ap.parse_args()
    day = args.date
    data_dir = os.path.join(ROOT, "data", day)
    prev_dir = os.path.join(ROOT, "preview", day)
    tmp_dir = os.path.join(prev_dir, "_tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    manifest = json.load(open(os.path.join(data_dir, "manifest.json"), encoding="utf-8"))

    index = {}
    f_small, f_big = font(22), font(30)
    for m in manifest["moments"]:
        cells = []
        for i, fe in enumerate(m["files"], 1):
            path = os.path.join(ROOT, fe["path"])
            label = f"{i:02d}"
            meta = fe.get("metadata") or {}
            t = (fe.get("created_at") or "")[11:19]
            if fe["media_type"] == "VIDEO":
                thumb = os.path.join(tmp_dir, f"m{m['index']:02d}_{i:02d}.jpg")
                video_frame(path, thumb, meta.get("duration_ms"))
                sub = f"VID {meta.get('duration_ms', 0) / 1000:.1f}s {t}"
            else:
                thumb = path
                sub = f"IMG {meta.get('width')}x{meta.get('height')} {t}"
            if not os.path.exists(thumb):
                print(f"  [warn] no frame for {fe['path']}")
                continue
            cells.append((label, sub, thumb, fe))
            index[f"m{m['index']:02d}-{label}"] = {"path": fe["path"], "id": fe["id"], "type": fe["media_type"], "created_at": fe.get("created_at")}

        per = COLS * ROWS
        pages = (len(cells) + per - 1) // per or 1
        for p in range(pages):
            chunk = cells[p * per:(p + 1) * per]
            rows = (len(chunk) + COLS - 1) // COLS
            sheet = Image.new("RGB", (COLS * CELL_W, rows * CELL_H), (20, 20, 20))
            for k, (label, sub, thumb, fe) in enumerate(chunk):
                try:
                    im = Image.open(thumb)
                    im = ImageOps.exif_transpose(im).convert("RGB")
                except Exception as e:  # noqa: BLE001
                    print(f"  [warn] {thumb}: {e}")
                    continue
                if im.size != (CELL_W, CELL_H):
                    im = ImageOps.fit(im, (CELL_W, CELL_H))
                x, y = (k % COLS) * CELL_W, (k // COLS) * CELL_H
                sheet.paste(im, (x, y))
                d = ImageDraw.Draw(sheet)
                d.rectangle([x, y, x + 64, y + 34], fill=(0, 0, 0))
                d.text((x + 6, y + 2), label, fill=(255, 235, 80), font=f_big)
                d.rectangle([x, y + CELL_H - 28, x + CELL_W, y + CELL_H], fill=(0, 0, 0))
                d.text((x + 6, y + CELL_H - 27), sub, fill=(230, 230, 230), font=f_small)
            out = os.path.join(prev_dir, f"m{m['index']:02d}_p{p + 1}.jpg")
            sheet.save(out, quality=82)
            print("sheet:", os.path.relpath(out, ROOT), f"({len(chunk)} cells)")

    with open(os.path.join(prev_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
