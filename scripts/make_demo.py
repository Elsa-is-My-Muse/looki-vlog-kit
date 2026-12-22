#!/usr/bin/env python
"""生成仓库的合成 Demo：画几张虚构插画 → 构造 demo manifest/分镜 → 跑 build_video → 导出 docs/demo.gif 与 docs/demo.mp4。

全部素材都是 PIL 画出来的抽象插画，不含任何真实用户数据，可放心提交到公开仓库。

用法:
    python scripts/make_demo.py            # 生成插画 + 分镜 + 渲染 + 导出
    python scripts/make_demo.py --assets-only   # 只重画 examples/demo/assets
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fonts import find_font, find_font_bold  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO_DATES = {"zh": "2026-01-01", "en": "2026-01-02"}
ASSETS = os.path.join(ROOT, "examples", "demo", "assets")
W, H = 1600, 1200


def _grad(top: tuple[int, int, int], bottom: tuple[int, int, int], h: int = H, w: int = W) -> Image.Image:
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top_a = np.array(top, dtype=np.float32)[None, None, :]
    bot_a = np.array(bottom, dtype=np.float32)[None, None, :]
    arr = (top_a * (1 - t) + bot_a * t).astype(np.uint8)
    arr = np.repeat(arr, w, axis=1)
    return Image.fromarray(arr)


def _watermark(im: Image.Image, text: str = "DEMO") -> Image.Image:
    d = ImageDraw.Draw(im, "RGBA")
    f = ImageFont.truetype(find_font_bold() or "", 34) if find_font_bold() else ImageFont.load_default()
    d.rounded_rectangle([W - 170, H - 78, W - 36, H - 30], radius=10, fill=(0, 0, 0, 90))
    d.text((W - 156, H - 72), text, font=f, fill=(255, 255, 255, 200))
    return im


def draw_river() -> Image.Image:
    im = _grad((176, 220, 250), (236, 246, 252))
    d = ImageDraw.Draw(im)
    d.ellipse([1180, 120, 1330, 270], fill=(255, 240, 180))
    d.ellipse([1210, 150, 1300, 240], fill=(255, 250, 220))
    d.polygon([(0, 640), (360, 470), (760, 610), (1120, 500), (1600, 640), (1600, 760), (0, 760)], fill=(150, 190, 160))
    d.polygon([(0, 700), (460, 590), (900, 690), (1350, 600), (1600, 700), (1600, 800), (0, 800)], fill=(116, 162, 130))
    d.rectangle([0, 760, W, 1010], fill=(140, 196, 228))
    for y in range(790, 1000, 34):
        d.line([(120, y), (520, y)], fill=(196, 228, 246), width=5)
        d.line([(900, y + 12), (1320, y + 12)], fill=(196, 228, 246), width=5)
    d.polygon([(0, 960), (300, 900), (700, 990), (1000, 1010), (1600, 930), (1600, H), (0, H)], fill=(226, 208, 160))
    for x, s in ((260, 1.0), (420, 0.8), (1120, 1.1)):
        d.rectangle([x - 10 * s, 830 - 130 * s, x + 10 * s, 860], fill=(110, 84, 60))
        d.ellipse([x - 80 * s, 830 - 250 * s, x + 80 * s, 830 - 80 * s], fill=(92, 142, 104))
    return _watermark(im)


def draw_desk() -> Image.Image:
    im = _grad((236, 228, 214), (224, 210, 190))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 820, W, H], fill=(186, 140, 96))
    d.rectangle([120, 700, 760, 860], fill=(52, 60, 74))
    d.polygon([(120, 700), (760, 700), (820, 850), (170, 850)], fill=(228, 230, 234))
    for i in range(6):
        cols = [(120, 190, 140), (190, 190, 190), (240, 200, 110), (110, 160, 220), (190, 190, 190), (220, 120, 120)]
        d.rounded_rectangle([200 + (i % 3) * 26, 740 + i * 16, 560 + (i % 5) * 30, 748 + i * 16], radius=3, fill=cols[i])
    d.rounded_rectangle([170, 858, 820, 872], radius=4, fill=(200, 204, 210))
    d.ellipse([930, 700, 1120, 890], fill=(244, 240, 232))
    d.ellipse([965, 735, 1085, 855], fill=(104, 72, 48))
    d.arc([1130, 730, 1230, 840], -80, 80, fill=(244, 240, 232), width=22)
    d.rounded_rectangle([1300, 640, 1460, 860], radius=14, fill=(250, 248, 240))
    for i in range(5):
        d.line([(1326, 680 + i * 34), (1434 - i * 14, 680 + i * 34)], fill=(190, 190, 186), width=6)
    return _watermark(im)


def draw_plant() -> Image.Image:
    im = _grad((238, 244, 248), (214, 228, 236))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([220, 90, 1380, 760], radius=18, fill=(250, 250, 250))
    d.rectangle([250, 120, 1350, 730], fill=(176, 216, 244))
    d.rectangle([790, 120, 810, 730], fill=(250, 250, 250))
    d.rectangle([250, 400, 1350, 420], fill=(250, 250, 250))
    d.ellipse([320, 170, 450, 290], fill=(255, 245, 200))
    d.rectangle([180, 756, 1420, 800], fill=(226, 218, 204))
    d.polygon([(730, 1030), (880, 1030), (920, 1160), (690, 1160)], fill=(201, 111, 74))
    d.rounded_rectangle([680, 1000, 930, 1050], radius=12, fill=(214, 126, 88))
    random.seed(7)
    for ang, length, g in ((-58, 300, 70), (-30, 360, 96), (0, 400, 84), (28, 360, 104), (56, 300, 76), (-80, 220, 88), (80, 220, 92)):
        rad = math.radians(ang - 90)
        ex, ey = 805 + math.cos(rad) * length, 1000 + math.sin(rad) * length
        mx, my = 805 + math.cos(rad) * length * 0.5, 1000 + math.sin(rad) * length * 0.5
        d.line([(805, 1000), (ex, ey)], fill=(66, 110, 74), width=10)
        wdt = 95
        px, py = -math.sin(rad) * wdt, math.cos(rad) * wdt
        d.polygon([(805 + math.cos(rad) * 40, 1000 + math.sin(rad) * 40), (mx + px, my + py), (ex, ey), (mx - px, my - py)],
                  fill=(g, g + 70, g + 26))
    return _watermark(im)


def draw_dusk() -> Image.Image:
    im = _grad((46, 52, 118), (244, 150, 98))
    d = ImageDraw.Draw(im)
    d.ellipse([1040, 560, 1260, 780], fill=(255, 190, 110))
    d.rectangle([0, 760, W, H], fill=(30, 34, 62))
    random.seed(11)
    x = -40
    while x < W:
        bw = random.randint(120, 230)
        bh = random.randint(180, 420)
        d.rectangle([x, 760 - bh, x + bw, 760], fill=(28, 32, 64))
        for wy in range(760 - bh + 26, 740, 44):
            for wx in range(x + 18, x + bw - 20, 38):
                if random.random() < 0.45:
                    d.rectangle([wx, wy, wx + 16, wy + 20], fill=(255, 214, 130))
        x += bw + random.randint(6, 30)
    d.rectangle([0, 760, W, H], fill=(26, 30, 54))
    d.polygon([(0, 900), (W, 860), (W, H), (0, H)], fill=(22, 26, 46))
    for lx in (330, 1250):
        d.rectangle([lx - 6, 520, lx + 6, 1010], fill=(18, 20, 34))
        d.ellipse([lx - 30, 484, lx + 30, 544], fill=(255, 224, 150))
        d.ellipse([lx - 90, 424, lx + 90, 604], fill=(255, 224, 150, 40) if False else (90, 72, 78))
    return _watermark(im)


def draw_night() -> Image.Image:
    im = _grad((9, 16, 52), (36, 54, 112))
    d = ImageDraw.Draw(im)
    random.seed(21)
    for _ in range(170):
        x, y = random.randint(0, W), random.randint(0, 820)
        r = random.choice((2, 2, 3, 4))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 224))
    d.ellipse([1120, 150, 1330, 360], fill=(250, 244, 210))
    d.ellipse([1170, 120, 1380, 330], fill=(14, 22, 60))
    d.polygon([(0, 900), (420, 760), (860, 880), (1280, 780), (1600, 880), (1600, H), (0, H)], fill=(12, 18, 44))
    d.polygon([(0, 980), (520, 900), (1040, 1000), (1600, 930), (1600, H), (0, H)], fill=(8, 12, 32))
    return _watermark(im)


def make_assets(assets_dir: str = ASSETS) -> dict[str, str]:
    os.makedirs(assets_dir, exist_ok=True)
    painters = {
        "01_river.jpg": draw_river,
        "02_desk.jpg": draw_desk,
        "03_plant.jpg": draw_plant,
        "04_dusk.jpg": draw_dusk,
        "05_night.jpg": draw_night,
    }
    out = {}
    for name, fn in painters.items():
        path = os.path.join(assets_dir, name)
        fn().save(path, quality=88)
        out[name] = os.path.relpath(path, ROOT).replace("\\", "/")
    return out


TEXTS = {
    "zh": {
        "voice": "zh-CN-XiaoxiaoNeural", "rate": "+6%",
        "moments": [
            ("m01", "河边晨走", "沿着河边走了一圈，风有点凉，天很蓝。回来冲了杯热咖啡。", "09:05", "09:40", ["01_river.jpg"]),
            ("m02", "书桌前的两小时", "坐在书桌前专注工作，窗台上的绿植晒着太阳。", "10:30", "12:30", ["02_desk.jpg", "03_plant.jpg"]),
            ("m03", "傍晚散步", "路灯亮起来的时候出门散步，抬头还能看见几颗星星。", "18:10", "18:50", ["04_dusk.jpg", "05_night.jpg"]),
        ],
        "title_kicker": "LOOKI · 今日回顾", "title_title": "2026年1月1日", "title_subtitle": "星期四 · 示例城市",
        "title_footer": "{moments} 个时刻 · {files} 个文件 · {t_start}—{t_end}",
        "outro_kicker": "TODAY IN NUMBERS", "outro_title": "今天，被认真记录。",
        "outro_subtitle": "从 {t_start} 到 {t_end}，镜头替我记住了这些：",
        "outro_stats": [["{moments}", "个时刻"], ["{files}", "个文件"], ["{videos} / {images}", "视频 / 图片"], ["{span}", "记录时长"]],
        "outro_footer": "Looki × looki-vlog-kit · {date}",
        "scenes": [
            {"type": "title", "text": "一月一号，星期四，示例城市。这是 Looki 镜头里，示例的一天。", "lead": 0.8, "tail": 1.2, "min": 5.0},
            {"type": "media", "label": "09:05 · 河边｜晨走", "text": "早上九点，沿着河边走了一圈。风有点凉，天很蓝。回来给自己冲了杯热咖啡。",
             "items": [{"ref": "m01-01", "kb": "in"}]},
            {"type": "media", "label": "10:30 · 书桌｜专注", "text": "十点半坐到书桌前，一写就是两个小时。窗台上的绿植晒着太阳，陪我一起发呆。",
             "items": [{"ref": "m02-01", "kb": "pan_r"}, {"ref": "m02-02", "kb": "out"}]},
            {"type": "media", "label": "18:10 · 街头｜黄昏散步", "text": "傍晚出门散步，路灯一盏盏亮起来。抬头，还能看见几颗星星。",
             "items": [{"ref": "m03-01", "kb": "in"}, {"ref": "m03-02", "kb": "out"}]},
            {"type": "outro", "text": "这就是示例的一天。平凡，但被认真记录着。明天见。", "lead": 0.9, "tail": 1.8, "min": 5.5},
        ],
        "demo_mp4": "demo.zh.mp4", "demo_gif": "demo.zh.gif",
    },
    "en": {
        "voice": "en-US-AriaNeural", "rate": "+0%",
        "moments": [
            ("m01", "Morning walk by the river", "Walked along the river — chilly breeze, clear blue sky — then made a hot coffee back home.", "09:05", "09:40", ["01_river.jpg"]),
            ("m02", "Two hours at the desk", "Focused work at the desk while the plant on the windowsill soaked up the sun.", "10:30", "12:30", ["02_desk.jpg", "03_plant.jpg"]),
            ("m03", "Evening stroll", "Went out as the street lamps came on; a few stars were already out.", "18:10", "18:50", ["04_dusk.jpg", "05_night.jpg"]),
        ],
        "title_kicker": "LOOKI · DAILY RECAP", "title_title": "January 2, 2026", "title_subtitle": "Friday · Example City",
        "title_footer": "{moments} moments · {files} files · {t_start}—{t_end}",
        "outro_kicker": "TODAY IN NUMBERS", "outro_title": "A day, faithfully recorded.",
        "outro_subtitle": "Picked from {t_start} to {t_end}, the camera kept these:",
        "outro_stats": [["{moments}", "moments"], ["{files}", "files"], ["{videos} / {images}", "videos / images"], ["{span_en}", "recorded"]],
        "outro_footer": "Looki × looki-vlog-kit · {date}",
        "scenes": [
            {"type": "title", "text": "January second, Friday, Example City. This is one demo day, as seen through Looki.", "lead": 0.8, "tail": 1.2, "min": 5.0},
            {"type": "media", "label": "09:05 · Riverside｜Morning walk", "text": "At nine I walked along the river. A chilly breeze, a clear blue sky — then a hot coffee back home.",
             "items": [{"ref": "m01-01", "kb": "in"}]},
            {"type": "media", "label": "10:30 · Desk｜Deep work", "text": "By ten thirty I was at the desk and stayed for two hours. The plant by the window kept me company in the sun.",
             "items": [{"ref": "m02-01", "kb": "pan_r"}, {"ref": "m02-02", "kb": "out"}]},
            {"type": "media", "label": "18:10 · Street｜Dusk walk", "text": "In the evening I went for a stroll as the street lamps lit up one by one. Look up — a few stars already.",
             "items": [{"ref": "m03-01", "kb": "in"}, {"ref": "m03-02", "kb": "out"}]},
            {"type": "outro", "text": "That was the demo day. Ordinary, and faithfully recorded. See you tomorrow.", "lead": 0.9, "tail": 1.8, "min": 5.5},
        ],
        "demo_mp4": "demo.mp4", "demo_gif": "demo.gif",
    },
}


def build_demo_files(assets: dict[str, str], lang: str = "en") -> None:
    """构造 demo 的 manifest / preview index / storyboard（中文 demo 用 2026-01-01，英文 demo 用 2026-01-02）。"""
    day = DEMO_DATES[lang]
    tx = TEXTS[lang]
    data_dir = os.path.join(ROOT, "data", day)
    prev_dir = os.path.join(ROOT, "preview", day)
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(prev_dir, exist_ok=True)

    manifest_moments, index = [], {}
    for mi, (mid, title, desc, t0, t1, files) in enumerate(tx["moments"], 1):
        mfiles = []
        for fi, fname in enumerate(files, 1):
            fid = f"demo-{mi}-{fi}"
            created = f"{day}T{t0}:00+08:00"
            mfiles.append({
                "id": fid, "media_type": "IMAGE", "metadata": {"width": W, "height": H, "duration_ms": None},
                "created_at": created, "location": None, "path": assets[fname], "has_thumbnail": False,
            })
            index[f"m{mi:02d}-{fi:02d}"] = {"path": assets[fname], "id": fid, "type": "IMAGE", "created_at": created}
        manifest_moments.append({
            "index": mi, "id": mid, "title": title, "description": desc, "media_types": ["IMAGE"],
            "date": day, "tz": "+08:00", "start_time": f"{day}T{t0}:00+08:00", "end_time": f"{day}T{t1}:00+08:00",
            "location": None, "search_context": None, "audio_summary": None, "cover": None, "files": mfiles,
        })

    with open(os.path.join(data_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"date": day, "fetched_at": f"{day}T20:00:00+08:00", "moments": manifest_moments,
                   "journals": [], "daily_summary": [], "download": {"ok": 0, "failed": []}}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(prev_dir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)

    storyboard = {
        "voice": tx["voice"],
        "rate": tx["rate"],
        "generator": "make_demo",
        "title_card": {
            "bg": "m01-01", "kicker": tx["title_kicker"], "title": tx["title_title"],
            "subtitle": tx["title_subtitle"], "footer": tx["title_footer"],
        },
        "outro_card": {
            "bg": "m03-02", "kicker": tx["outro_kicker"], "title": tx["outro_title"],
            "subtitle": tx["outro_subtitle"], "stats": tx["outro_stats"], "footer": tx["outro_footer"],
        },
        "scenes": tx["scenes"],
    }
    with open(os.path.join(data_dir, "storyboard.json"), "w", encoding="utf-8") as f:
        json.dump(storyboard, f, ensure_ascii=False, indent=2)
    print(f"demo data ({lang}) -> data/{day}/ (manifest, storyboard) + preview/{day}/index.json")


def export_docs(video: str, lang: str = "en") -> None:
    docs = os.path.join(ROOT, "docs")
    os.makedirs(docs, exist_ok=True)
    tx = TEXTS[lang]
    mp4 = os.path.join(docs, tx["demo_mp4"])
    gif = os.path.join(docs, tx["demo_gif"])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", "scale=1280:720:flags=lanczos",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "30", "-c:a", "aac", "-b:a", "96k",
                    "-movflags", "+faststart", mp4], check=True)
    vf = ("fps=8,scale=560:315:flags=lanczos,split[a][b];"
          "[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-filter_complex", vf, "-an", gif], check=True)
    print(f"docs/{tx['demo_mp4']} ({os.path.getsize(mp4) / 1e6:.2f} MB), docs/{tx['demo_gif']} ({os.path.getsize(gif) / 1e6:.2f} MB)")


def main() -> None:
    ap = argparse.ArgumentParser(description="生成合成 demo 素材 / 视频 / GIF")
    ap.add_argument("--assets-only", action="store_true")
    ap.add_argument("--lang", choices=["en", "zh"], default="en",
                    help="demo 语言：en（默认，输出 docs/demo.gif|mp4）或 zh（输出 docs/demo.zh.gif|mp4）")
    args = ap.parse_args()

    assets = make_assets()
    print(f"assets -> {ASSETS} ({len(assets)} files)")
    if args.assets_only:
        return
    build_demo_files(assets, args.lang)
    day = DEMO_DATES[args.lang]
    video = os.path.join(ROOT, "output", day, f"今日视频_{day}.mp4")
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_video.py"), "--date", day], check=True)
    export_docs(video, args.lang)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
