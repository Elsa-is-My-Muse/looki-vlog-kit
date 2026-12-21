#!/usr/bin/env python
"""一键流水线：拉取数据 → 缩略图 → 素材分析 → 分镜（缺省自动生成）→ 渲染视频 → 生成日记。

用法:
    python scripts/pipeline.py --date 2026-12-21
    python scripts/pipeline.py --date 2026-12-21 --aspect 9:16     # 竖屏版
    python scripts/pipeline.py --date 2026-12-21 --refresh         # 重新拉取并重算分析

有 AI 智能体时，更好的用法是先只跑到分镜：pipeline 会在缺少 storyboard.json 时
自动生成一份兜底分镜；你可以在 --skip-video 之后让智能体按 SKILL.md 重写
data/<date>/storyboard.json，再单独运行 build_video.py。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def step(n: int, total: int, title: str, script: str, *args: str) -> None:
    print(f"\n[{n}/{total}] {title}")
    cmd = [sys.executable, os.path.join(SCRIPTS, script), *args]
    p = subprocess.run(cmd)
    if p.returncode != 0:
        raise SystemExit(f"步骤失败（{script} 退出码 {p.returncode}）")


def main() -> None:
    ap = argparse.ArgumentParser(description="looki-vlog-kit 一键流水线")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    ap.add_argument("--refresh", action="store_true", help="重新拉取数据、重建缩略图与分析")
    ap.add_argument("--force-storyboard", action="store_true", help="用自动分镜覆盖已有的 storyboard.json")
    ap.add_argument("--max-scenes", type=int, default=10)
    ap.add_argument("--skip-video", action="store_true")
    ap.add_argument("--skip-diary", action="store_true")
    args = ap.parse_args()
    day = args.date

    data_dir = os.path.join(ROOT, "data", day)
    manifest = os.path.join(data_dir, "manifest.json")
    index = os.path.join(ROOT, "preview", day, "index.json")
    analysis = os.path.join(data_dir, "analysis.json")
    storyboard = os.path.join(data_dir, "storyboard.json")

    plan: list[tuple[str, str, tuple[str, ...]]] = []
    if args.refresh or not os.path.exists(manifest):
        plan.append(("拉取 Looki 数据并下载媒体", "fetch_day.py", ("--date", day)))
    if args.refresh or not os.path.exists(index):
        plan.append(("生成缩略图拼版", "contact_sheet.py", ("--date", day)))
    if os.path.exists(os.path.join(SCRIPTS, "analyze_media.py")) and (args.refresh or not os.path.exists(analysis)):
        plan.append(("分析素材质量（模糊/遮挡/晃动/重复）", "analyze_media.py", ("--date", day)))
    if args.force_storyboard or not os.path.exists(storyboard):
        plan.append(("自动生成兜底分镜 storyboard.json", "auto_storyboard.py",
                     ("--date", day, "--max-scenes", str(args.max_scenes)) + (("--force",) if args.force_storyboard else ())))
    if not args.skip_video:
        plan.append(("渲染今日视频", "build_video.py", ("--date", day, "--aspect", args.aspect)))
    if not args.skip_diary:
        plan.append(("生成 Markdown 日记", "make_diary.py", ("--date", day)))

    if not plan:
        print("所有产物都已存在，没有需要执行的步骤（--refresh / --force-storyboard 可强制重做）")
    else:
        print(f"looki-vlog-kit pipeline · {day} · {len(plan)} 步")
        for i, (title, script, sargs) in enumerate(plan, 1):
            step(i, len(plan), title, script, *sargs)

    out_dir = os.path.join(ROOT, "output", day)
    print("\n输出目录:", out_dir)
    if os.path.isdir(out_dir):
        for name in sorted(os.listdir(out_dir)):
            full = os.path.join(out_dir, name)
            if os.path.isfile(full):
                print(f"  {name}  ({os.path.getsize(full) / 1e6:.1f} MB)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
