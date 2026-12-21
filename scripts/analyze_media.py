#!/usr/bin/env python
"""分析一天的 Looki 图片和视频质量，按时刻标记近似重复，写入 analysis.json。"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent


def _frame_metrics(path: str | Path) -> tuple[dict, Image.Image]:
    """统一图片和视频帧的缩放与测量，并保留灰度图供计算运动量。"""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if image.width > 320:
        height = max(1, round(image.height * 320 / image.width))
        image = image.resize((320, height), Image.Resampling.LANCZOS)

    rgb = np.asarray(image)
    gray = image.convert("L")
    pixels = np.asarray(gray, dtype=np.float32)
    lap = (pixels[:-2, 1:-1] + pixels[2:, 1:-1] + pixels[1:-1, :-2]
           + pixels[1:-1, 2:] - 4 * pixels[1:-1, 1:-1])
    small = np.asarray(gray.resize((9, 8), Image.Resampling.LANCZOS))
    bits = small[:, :-1] < small[:, 1:]
    return {
        "sharpness": float(np.abs(lap).var()) if lap.size else 0.0,
        "brightness": float(pixels.mean()),
        "dark_ratio": float((pixels < 25).mean()),
        "bright_ratio": float((pixels > 235).mean()),
        "colorfulness": float(np.ptp(rgb, axis=2).mean()),
        "dhash": np.packbits(bits).tobytes().hex(),
    }, gray


def analyze_image(path: str | Path) -> dict:
    """测量图片的清晰度、明暗、色彩和差值哈希。"""
    return _frame_metrics(path)[0]


def _extract_frame(path: str | Path, dest: Path, seconds: float) -> tuple[dict, Image.Image]:
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if seconds > 0:
        cmd.extend(["-ss", f"{seconds:.6f}"])
    cmd.extend(["-i", str(path), "-frames:v", "1", str(dest)])
    result = subprocess.run(cmd, capture_output=True)
    # 超过片尾时 ffmpeg 可能成功退出，但没有输出文件。
    if result.returncode or not dest.is_file():
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise OSError(message or f"无法在 {seconds:.3f} 秒抽帧")
    return _frame_metrics(dest)


def analyze_video(path: str | Path, duration_ms: int | None = None) -> dict:
    """在 20%、50%、80% 处取样，抽帧失败时回退到首帧。"""
    duration = duration_ms / 1000 if duration_ms and duration_ms > 0 else 3.0
    with tempfile.TemporaryDirectory() as tmp:
        try:
            frames = [
                _extract_frame(path, Path(tmp) / f"{i}.png", duration * fraction)
                for i, fraction in enumerate((0.2, 0.5, 0.8))
            ]
        except OSError:
            frames = [_extract_frame(path, Path(tmp) / "first.png", 0)]

    metrics = {
        key: sum(values[key] for values, _ in frames) / len(frames)
        for key in frames[0][0] if key != "dhash"
    }
    metrics["dhash"] = frames[len(frames) // 2][0]["dhash"]
    metrics["motion"] = None
    if len(frames) > 1:
        grays = np.array([gray.resize((64, 48)) for _, gray in frames], dtype=np.float32)
        metrics["motion"] = float(np.abs(np.diff(grays, axis=0)).mean()) / 255.0
    return metrics


def score_metrics(metrics: dict, media_type: str) -> tuple[float, list[str]]:
    """按清晰度、曝光、色彩和运动量评分，并返回问题标签。"""
    brightness = metrics["brightness"]
    sharpness = metrics["sharpness"]
    flags = []
    if brightness < 35:
        flags.append("dark")
    if brightness > 215 or metrics["bright_ratio"] > 0.55:
        flags.append("overexposed")
    if sharpness < 40:
        flags.append("blurry")

    motion_score = 0.15
    if media_type == "VIDEO":
        motion = metrics.get("motion")
        motion_score = 0.0
        if motion is not None:
            if motion > 0.35:
                flags.append("shaky")
            if motion < 0.012:
                flags.append("static")
            # 区间两侧分别线性衰减，在 0 和 1 处降为零。
            motion_score = 0.15 * min(motion / 0.05, 1.0, (1 - motion) / 0.65)

    score = (
        min(sharpness / 300, 1) * 0.40
        + (1 - min(abs(brightness - 140) / 140, 1)) * 0.25
        + min(metrics["colorfulness"] / 60, 1) * 0.10
        + motion_score - 0.12 * len(flags)
    )
    return round(max(0.02, min(score, 1.0)), 3), flags


def assign_duplicates(items: list[dict]) -> None:
    """只与先前的代表比较，重复项记录代表在本时刻的分组号。"""
    representatives = []
    for item in items:
        value = int(item["dhash"], 16)
        item["dup_group"] = None
        flags = item.setdefault("flags", [])
        for group, representative in enumerate(representatives, 1):
            if (value ^ representative).bit_count() <= 6:
                item["dup_group"] = group
                flags.append("duplicate")
                break
        else:
            representatives.append(value)


def _analyze_file(root: Path, file: dict) -> dict:
    """隔离单个文件的读取或解码错误，让其余素材继续分析。"""
    try:
        path = root / file["path"]
        if not path.is_file():
            return {"error": f"文件不存在: {file['path']}"}
        kind = file["media_type"]
        if kind == "VIDEO":
            metrics = analyze_video(path, (file.get("metadata") or {}).get("duration_ms"))
        elif kind == "IMAGE":
            metrics = analyze_image(path)
            metrics["motion"] = None
        else:
            return {"error": f"不支持的媒体类型: {kind}"}
        metrics["score"], metrics["flags"] = score_metrics(metrics, kind)
        return metrics
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def build_analysis(manifest: dict, root: str | Path, workers: int = 4) -> dict:
    """并行分析全日素材，按清单原序编号，在每个时刻内独立去重。"""
    root = Path(root)
    files = {}
    dup_groups = 0
    entries = (f for moment in manifest["moments"] for f in moment["files"])
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(lambda f: _analyze_file(root, f), entries)
        for moment in manifest["moments"]:
            idx = moment["index"]
            candidates = []
            for i, file in enumerate(moment["files"], 1):
                item = {
                    "moment": idx, "ref": f"m{idx:02d}-{i:02d}",
                    "path": file["path"], "media_type": file["media_type"],
                    **next(results),
                }
                files[str(file["id"])] = item
                if item.get("dhash"):
                    candidates.append(item)
            assign_duplicates(candidates)
            dup_groups += len({item["dup_group"] for item in candidates} - {None})

    flagged = Counter(flag for item in files.values() for flag in item.get("flags", []))
    errors = sum("error" in item for item in files.values())
    return {
        "date": manifest["date"],
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": files,
        "summary": {
            "total": len(files), "scored": len(files) - errors, "errors": errors,
            "flagged": dict(flagged), "dup_groups": dup_groups,
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force", action="store_true", help="强制重新分析")
    args = ap.parse_args()
    folder = ROOT / "data" / args.date
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    dest = folder / "analysis.json"
    if dest.is_file() and not args.force:
        ids = {str(f["id"]) for m in manifest["moments"] for f in m["files"]}
        try:
            previous = json.loads(dest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
        if "files" in previous and set(previous["files"]) == ids:
            print(f"skipped: {dest}")
            return

    analysis = build_analysis(manifest, ROOT, args.workers)
    dest.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = analysis["summary"]
    flags = " ".join(f"{name}={n}" for name, n in summary["flagged"].items())
    print(f"total={summary['total']} scored={summary['scored']} errors={summary['errors']} "
          f"dup_groups={summary['dup_groups']} {flags}".rstrip())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
