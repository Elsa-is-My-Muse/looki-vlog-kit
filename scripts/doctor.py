#!/usr/bin/env python
"""环境自检：检查跑通 looki-vlog-kit 需要的工具、依赖与登录状态。

用法:
    python scripts/doctor.py

有任何「必需」项失败时退出码为 1。
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fonts  # noqa: E402
import looki_cli  # noqa: E402


def _ver(cmd: list[str], timeout: int = 15) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        line = (p.stdout or p.stderr).strip().splitlines()
        return line[0].strip() if line else ""
    except Exception as e:  # noqa: BLE001
        return f"error: {e}"


def main() -> None:
    results: list[tuple[str, str, bool, str]] = []  # (level, name, ok, detail)

    def add(level: str, name: str, ok: bool, detail: str = "") -> None:
        results.append((level, name, ok, detail))

    # Python
    v = sys.version_info
    add("必需", "Python ≥ 3.10", (v.major, v.minor) >= (3, 10), f"{v.major}.{v.minor}.{v.micro}")

    # Python 包
    for mod, pip_name, level in [
        ("requests", "requests", "必需"),
        ("PIL", "pillow", "必需"),
        ("numpy", "numpy", "必需"),
        ("edge_tts", "edge-tts", "推荐"),
    ]:
        ok = importlib.util.find_spec(mod) is not None
        hint = "" if ok else f"pip install {pip_name}"
        add(level, f"Python 包 {pip_name}", ok, hint)

    # ffmpeg / ffprobe
    for exe in ("ffmpeg", "ffprobe"):
        path = shutil.which(exe)
        add("必需", exe, bool(path), (path or "未在 PATH 中找到，请安装 ffmpeg 并加入 PATH"))
    if shutil.which("ffmpeg"):
        try:
            filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True,
                                     encoding="utf-8", errors="replace", timeout=20).stdout
        except Exception:  # noqa: BLE001
            filters = ""
        need = ["ass", "xfade", "zoompan"]
        missing = [f for f in need if f" {f} " not in filters]
        add("必需", "ffmpeg 滤镜 ass/xfade/zoompan", not missing,
            "缺少: " + ", ".join(missing) if missing else _ver(["ffmpeg", "-version"]))
        add("Windows", "SAPI 兜底语音（可选）", os.name == "nt", "" if os.name == "nt" else "非 Windows 无 SAPI 兜底，edge-tts 失败时会报错")

    # Node + Looki CLI
    node = shutil.which("node")
    try:
        cmd = looki_cli.cli_command()
        add("必需", "Looki CLI", True, " ".join(cmd))
    except looki_cli.LookiCLIError as e:
        add("必需", "Looki CLI", False, str(e))
        cmd = None
    if cmd and cmd[0].endswith(("node", "node.exe")):
        add("必需", "Node.js", bool(node), _ver(["node", "--version"]) if node else "未在 PATH 中找到")
    if cmd:
        try:
            d = looki_cli.run_cli("auth", "status")
            ok = d.get("code") == 0 and bool((d.get("data") or {}).get("user"))
            add("必需", "Looki 登录状态", ok, "已登录（looki login）" if ok else "未登录，运行 looki login")
        except Exception as e:  # noqa: BLE001
            add("必需", "Looki 登录状态", False, f"检查失败: {e}")

    # 字体
    fr, fb = fonts.find_font(), fonts.find_font_bold()
    add("推荐", "中文字体", bool(fr), fr or "未找到，可设 LOOKI_FONT / LOOKI_FONT_BOLD")
    add("推荐", "中文字体（粗体）", bool(fb), fb or "未找到，将回退正文字体")

    # 输出
    bad = 0
    for level, name, ok, detail in results:
        mark = "✓" if ok else ("✗" if level == "必需" else "!")
        if level == "必需" and not ok:
            bad += 1
        print(f"{mark} [{level}] {name}" + (f" — {detail}" if detail else ""))
    print()
    if bad:
        print(f"有 {bad} 个必需项未通过，请先按提示处理。")
        sys.exit(1)
    print("环境就绪，可以运行 python scripts/pipeline.py --date YYYY-MM-DD")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
