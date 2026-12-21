"""跨平台查找可用的中文字体（Pillow 路径 + ASS 字体族名）。

可用环境变量覆盖:
    LOOKI_FONT       正文字体文件路径
    LOOKI_FONT_BOLD  粗体字体文件路径
    LOOKI_FONT_FAMILY  ASS 字幕使用的字体族名（默认自动推断）
"""
from __future__ import annotations

import os
import shutil
import subprocess

REG_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\Deng.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
]
BOLD_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]
FAMILY_BY_FILE = {
    "msyh.ttc": "Microsoft YaHei",
    "msyhbd.ttc": "Microsoft YaHei",
    "simhei.ttf": "SimHei",
    "simsun.ttc": "SimSun",
    "Deng.ttf": "DengXian",
    "PingFang.ttc": "PingFang SC",
    "STHeiti Medium.ttc": "Heiti SC",
    "NotoSansCJK-Regular.ttc": "Noto Sans CJK SC",
    "NotoSansCJK-Bold.ttc": "Noto Sans CJK SC",
    "wqy-microhei.ttc": "WenQuanYi Micro Hei",
}


def _first_existing(cands: list[str], env: str | None = None) -> str | None:
    if env and os.environ.get(env) and os.path.exists(os.environ[env]):
        return os.environ[env]
    for p in cands:
        if os.path.exists(p):
            return p
    return None


def _fc_match() -> str | None:
    if not shutil.which("fc-match"):
        return None
    try:
        out = subprocess.run(
            ["fc-match", "-f", "%{file}", ":lang=zh"], capture_output=True, text=True, timeout=10
        ).stdout.strip()
        return out if out and os.path.exists(out) else None
    except Exception:  # noqa: BLE001
        return None


def find_font() -> str | None:
    return _first_existing(REG_CANDIDATES, "LOOKI_FONT") or _fc_match()


def find_font_bold() -> str | None:
    return _first_existing(BOLD_CANDIDATES, "LOOKI_FONT_BOLD") or find_font()


def ass_family(font_path: str | None) -> str:
    if os.environ.get("LOOKI_FONT_FAMILY"):
        return os.environ["LOOKI_FONT_FAMILY"]
    if font_path:
        name = os.path.basename(font_path)
        if name in FAMILY_BY_FILE:
            return FAMILY_BY_FILE[name]
    return "Microsoft YaHei"
