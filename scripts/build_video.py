#!/usr/bin/env python
"""把一天的 Looki 素材按分镜剪成一条带旁白、字幕、背景音乐的 1080p 视频。

用法:
    python scripts/build_video.py                    # 默认今天
    python scripts/build_video.py --date 2026-01-15

依赖:
    data/<date>/manifest.json      (fetch_day.py 产物)
    data/<date>/storyboard.json    (分镜 + 旁白文案，见 examples/storyboard.example.json)
    preview/<date>/index.json      (contact_sheet.py 产物，把 m01-03 映射到文件)
    ffmpeg / ffprobe, edge-tts(联网，失败时回退 Windows SAPI), pillow, numpy

产物:
    output/<date>/今日视频_<date>.mp4
    中间文件在 build/<date>/
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fonts import ass_family, find_font, find_font_bold  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 画面尺寸是模块级变量，main() 会根据 --aspect 在 16:9 与 9:16 之间切换
W, H = 1920, 1080
CARD_W, CARD_H = 3840, 2160
FPS = 30
XFADE = 0.5

FONT_REG = find_font()
FONT_BOLD = find_font_bold() or FONT_REG
FONT_FAMILY = ass_family(FONT_REG)
# 卡片/角标的强调色。可用 storyboard.json 的 "theme" 切换：warm / cool / mint / rose / mono
THEMES = {
    "warm": (245, 197, 107),   # 默认暖金
    "cool": (124, 200, 255),   # 冷蓝
    "mint": (126, 224, 180),   # 薄荷绿
    "rose": (255, 150, 170),   # 玫瑰粉
    "mono": (232, 232, 232),   # 黑白灰
}
GOLD = THEMES["warm"]

PUNCT = "，。！？；：、,.!?;:…~～"
KEEP_PUNCT = "，！？；：…"
KB_CYCLE = ["in", "out", "pan_r", "pan_l"]


# ---------------------------------------------------------------- helpers

def run(cmd: list[str], cwd: str | None = None, timeout: float | None = None) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"cmd failed ({p.returncode}): {' '.join(str(c) for c in cmd[:8])}...\n{p.stderr[-1500:]}")
    return p


def ffprobe_duration(path: str) -> float:
    p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(p.stdout.strip())


def load_font(path: str | None, size: int) -> ImageFont.FreeTypeFont:
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


# ---------------------------------------------------------------- TTS

async def _tts_edge(text: str, voice: str, rate: str) -> tuple[bytes, list[dict]]:
    import edge_tts

    c = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    audio = bytearray()
    words: list[dict] = []
    async for ch in c.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            words.append({"offset": ch["offset"] / 1e7, "duration": ch["duration"] / 1e7, "text": ch["text"]})
    if len(audio) < 1500:
        raise RuntimeError("tts returned empty audio")
    return bytes(audio), words


def _tts_sapi(text: str, out_wav: str, build_dir: str) -> None:
    """离线兜底：Windows SAPI (Microsoft Huihui)。没有词级时间戳，字幕时间靠字符比例估算。"""
    if os.name != "nt":
        raise RuntimeError(
            "edge-tts failed and the offline SAPI fallback is Windows-only. "
            "Check your network / run `pip install -U edge-tts`, or plug in another local TTS."
        )
    txt = os.path.join(build_dir, "tts", "_sapi_in.txt")
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text)
    out_abs = os.path.abspath(out_wav)
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SelectVoice('Microsoft Huihui Desktop'); "
        f"$s.SetOutputToWaveFile('{out_abs}'); "
        f"$s.Speak([IO.File]::ReadAllText('{os.path.abspath(txt)}', [Text.Encoding]::UTF8)); "
        "$s.Dispose()"
    )
    run(["powershell", "-NoProfile", "-Command", ps], timeout=180)


async def tts_scene(idx: int, text: str, voice: str, rate: str, tts_dir: str, build_dir: str, force: bool) -> dict:
    mp3 = os.path.join(tts_dir, f"s{idx:02d}.mp3")
    wj = os.path.join(tts_dir, f"s{idx:02d}.words.json")
    if not force and os.path.exists(mp3) and os.path.exists(wj) and os.path.getsize(mp3) > 1500:
        return {"file": mp3, "words": json.load(open(wj, encoding="utf-8")), "backend": "edge(cache)"}

    last_err = None
    for attempt in range(4):
        try:
            audio, words = await _tts_edge(text, voice, rate)
            with open(mp3, "wb") as f:
                f.write(audio)
            with open(wj, "w", encoding="utf-8") as f:
                json.dump(words, f, ensure_ascii=False)
            return {"file": mp3, "words": words, "backend": "edge"}
        except Exception as e:  # noqa: BLE001
            last_err = e
            await asyncio.sleep(1.5 * (attempt + 1))

    print(f"  [warn] s{idx:02d} edge-tts failed ({last_err}); falling back to Windows SAPI")
    wav = os.path.join(tts_dir, f"s{idx:02d}.wav")
    _tts_sapi(text, wav, build_dir)
    dur = ffprobe_duration(wav)
    chars = [ch for ch in text if ch.strip()]
    step = dur / max(len(chars), 1)
    words = [{"offset": i * step, "duration": step, "text": ch} for i, ch in enumerate(chars)]
    return {"file": wav, "words": words, "backend": "sapi"}


# ---------------------------------------------------------------- cards

def _cover_bg(path: str, blur: float, brightness: float) -> Image.Image:
    im = Image.open(path)
    im = ImageOps.exif_transpose(im).convert("RGB")
    im = ImageOps.fit(im, (CARD_W, CARD_H), method=Image.Resampling.LANCZOS)
    im = im.filter(ImageFilter.GaussianBlur(blur))
    im = ImageEnhance.Brightness(im).enhance(brightness)
    return im


def _shadow_text(draw: ImageDraw.ImageDraw, xy, text, fnt, fill, anchor="ma", shadow=(0, 6), shadow_fill=(0, 0, 0, 170)) -> None:
    draw.text((xy[0] + shadow[0], xy[1] + shadow[1]), text, font=fnt, fill=shadow_fill, anchor=anchor)
    draw.text(xy, text, font=fnt, fill=fill, anchor=anchor)


def _gradient_overlay(base: Image.Image, top_alpha: int, bottom_alpha: int) -> Image.Image:
    import numpy as np

    grad = np.linspace(top_alpha, bottom_alpha, CARD_H, dtype=np.float32)[:, None]
    alpha = np.repeat(grad, CARD_W, axis=1).astype("uint8")
    ov = np.zeros((CARD_H, CARD_W, 4), dtype="uint8")
    ov[..., 0:3] = (6, 8, 12)
    ov[..., 3] = alpha
    return Image.alpha_composite(base.convert("RGBA"), Image.fromarray(ov)).convert("RGB")


def _fit_font(text: str, path: str | None, start_size: int, min_size: int, max_width: int) -> ImageFont.FreeTypeFont:
    size = start_size
    while size > min_size:
        f = load_font(path, size)
        try:
            w = f.getbbox(text)[2] - f.getbbox(text)[0]
        except Exception:  # noqa: BLE001
            w = 0
        if w <= max_width:
            return f
        size -= 6
    return load_font(path, min_size)


def make_cards(story: dict, index: dict, stats: dict, cards_dir: str) -> tuple[str, str]:
    os.makedirs(cards_dir, exist_ok=True)
    S = 2  # 4K 画布，字号 = 1080p 设计值的 2 倍
    cx = CARD_W // 2
    portrait = CARD_H > CARD_W
    title_path = os.path.join(cards_dir, "card_title.png")
    outro_path = os.path.join(cards_dir, "card_outro.png")

    if not portrait:
        # ---- 片头（16:9，设计画布 1920x1080）
        tc = story["title_card"]
        bg = _cover_bg(os.path.join(ROOT, index[tc["bg"]]["path"]), 10, 0.50)
        bg = _gradient_overlay(bg, 150, 200)
        d = ImageDraw.Draw(bg, "RGBA")
        _shadow_text(d, (cx, 720), tc["kicker"].format(**stats), load_font(FONT_BOLD, 44 * S), GOLD)
        title = tc["title"].format(**stats)
        _shadow_text(d, (cx, 830), title, _fit_font(title, FONT_BOLD, 136 * S, 72 * S, CARD_W - 360), (255, 255, 255), shadow=(0, 8))
        _shadow_text(d, (cx, 1150), tc["subtitle"].format(**stats), load_font(FONT_REG, 58 * S), (238, 238, 238))
        d.rounded_rectangle([cx - 80 * S, 1310, cx + 80 * S, 1310 + 5 * S], radius=3, fill=GOLD)
        _shadow_text(d, (cx, 1390), tc["footer"].format(**stats), load_font(FONT_REG, 42 * S), (220, 220, 220))
        bg.save(title_path)

        # ---- 片尾
        oc = story["outro_card"]
        bg = _cover_bg(os.path.join(ROOT, index[oc["bg"]]["path"]), 12, 0.36)
        bg = _gradient_overlay(bg, 170, 215)
        d = ImageDraw.Draw(bg, "RGBA")
        _shadow_text(d, (cx, 430), oc["kicker"].format(**stats), load_font(FONT_BOLD, 40 * S), GOLD)
        heading = oc["title"].format(**stats)
        _shadow_text(d, (cx, 530), heading, _fit_font(heading, FONT_BOLD, 112 * S, 64 * S, CARD_W - 360), (255, 255, 255), shadow=(0, 8))
        _shadow_text(d, (cx, 840), oc["subtitle"].format(**stats), load_font(FONT_REG, 46 * S), (228, 228, 228))
        stats_list = oc.get("stats") or []
        n = len(stats_list)
        if n:
            col_w = min(760, (CARD_W - 320) // n)
            x0 = cx - col_w * (n - 1) // 2
            for i, (val, lab) in enumerate(stats_list):
                px = x0 + i * col_w
                v = val.format(**stats)
                f = _fit_font(v, FONT_BOLD, 108 * S, 56 * S, col_w - 60)
                _shadow_text(d, (px, 1100), v, f, GOLD, shadow=(0, 5))
                _shadow_text(d, (px, 1345), lab.format(**stats), load_font(FONT_REG, 38 * S), (225, 225, 225))
        _shadow_text(d, (cx, 1930), oc["footer"].format(**stats), load_font(FONT_REG, 38 * S), (200, 200, 200))
        bg.save(outro_path)
        return title_path, outro_path

    # ---- 竖屏（9:16，设计画布 1080x1920，坐标以设计px × S 写入 2160x3840）
    tc = story["title_card"]
    bg = _cover_bg(os.path.join(ROOT, index[tc["bg"]]["path"]), 10, 0.50)
    bg = _gradient_overlay(bg, 150, 205)
    d = ImageDraw.Draw(bg, "RGBA")
    _shadow_text(d, (cx, 760 * S), tc["kicker"].format(**stats), load_font(FONT_BOLD, 36 * S), GOLD)
    title = tc["title"].format(**stats)
    _shadow_text(d, (cx, 830 * S), title, _fit_font(title, FONT_BOLD, 100 * S, 56 * S, CARD_W - 200 * S), (255, 255, 255), shadow=(0, 8))
    _shadow_text(d, (cx, 945 * S), tc["subtitle"].format(**stats), load_font(FONT_REG, 44 * S), (238, 238, 238))
    d.rounded_rectangle([cx - 70 * S, 1015 * S, cx + 70 * S, 1015 * S + 5 * S], radius=3, fill=GOLD)
    _shadow_text(d, (cx, 1055 * S), tc["footer"].format(**stats), load_font(FONT_REG, 34 * S), (220, 220, 220))
    bg.save(title_path)

    oc = story["outro_card"]
    bg = _cover_bg(os.path.join(ROOT, index[oc["bg"]]["path"]), 12, 0.36)
    bg = _gradient_overlay(bg, 170, 215)
    d = ImageDraw.Draw(bg, "RGBA")
    _shadow_text(d, (cx, 470 * S), oc["kicker"].format(**stats), load_font(FONT_BOLD, 34 * S), GOLD)
    heading = oc["title"].format(**stats)
    _shadow_text(d, (cx, 540 * S), heading, _fit_font(heading, FONT_BOLD, 84 * S, 52 * S, CARD_W - 180 * S), (255, 255, 255), shadow=(0, 8))
    _shadow_text(d, (cx, 720 * S), oc["subtitle"].format(**stats), load_font(FONT_REG, 36 * S), (228, 228, 228))
    stats_list = oc.get("stats") or []
    n = len(stats_list)
    if n:
        cols = 2 if n > 1 else 1
        col_w = 470 * S
        for i, (val, lab) in enumerate(stats_list):
            r, c = divmod(i, cols)
            row_n = min(cols, n - r * cols)
            px = cx + int((c - (row_n - 1) / 2) * col_w)
            v = val.format(**stats)
            f = _fit_font(v, FONT_BOLD, 76 * S, 44 * S, col_w - 60 * S)
            _shadow_text(d, (px, (930 + r * 265) * S), v, f, GOLD, shadow=(0, 5))
            _shadow_text(d, (px, (1040 + r * 265) * S), lab.format(**stats), load_font(FONT_REG, 30 * S), (225, 225, 225))
    _shadow_text(d, (cx, 1815 * S), oc["footer"].format(**stats), load_font(FONT_REG, 30 * S), (200, 200, 200))
    bg.save(outro_path)
    return title_path, outro_path


# ---------------------------------------------------------------- segment rendering

def render_image_seg(img_path: str, out: str, dur: float, kb: str, card: bool = False) -> None:
    """图片 Ken Burns：逐帧 lanczos 缩放 + 逐帧裁剪窗口。

    比 ffmpeg zoompan 的内部缩放清晰得多（zoompan 是双线性级缩放，实测清晰度掉 15%+）。
    """
    D = max(dur, 0.04)
    prog = f"min(t/{D:.3f},1)"
    amp = 0.05 if card else 0.10
    x = f"(in_w-{W})/2"
    y = f"(in_h-{H})/2"
    if kb == "out":
        z = f"1+{amp}-{amp}*{prog}"
    elif kb == "pan_r":
        z = "1.09"
        x = f"(in_w-{W})*{prog}"
    elif kb == "pan_l":
        z = "1.09"
        x = f"(in_w-{W})*(1-{prog})"
    else:  # "in" 或未知
        z = f"1+{amp}*{prog}"
    # 卡片 PNG 已经是目标画幅；普通素材先按目标比例居中裁切，再由 lanczos 逐帧缩放到 1920~2112 宽
    pre = "" if card else f"crop=w='trunc(min(iw,ih*{W}/{H})/2)*2':h='trunc(min(ih,iw*{H}/{W})/2)*2',"
    vf = (pre + f"scale=w='trunc({W}*({z})/2)*2':h='trunc({H}*({z})/2)*2':eval=frame:flags=lanczos,"
          f"crop={W}:{H}:x='{x}':y='{y}',format=yuv420p")
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 0.3:.3f}", "-i", img_path,
        "-vf", vf, "-t", f"{dur:.3f}", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "14",
        "-pix_fmt", "yuv420p", "-r", str(FPS), out,
    ]
    run(cmd)


def render_video_seg(src: str, out: str, dur: float) -> None:
    nat = ffprobe_duration(src)
    ss = 0.1 if nat > 1.2 else 0.0
    avail = max(nat - ss, 0.2)
    k = None
    input_t = min(dur, avail)
    if dur > avail + 0.03:
        k = min(dur / avail, 2.5)
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1,fps={FPS}"
    vf += f",setpts={k:.5f}*(PTS-STARTPTS)" if k else ",setpts=PTS-STARTPTS"
    vf += ",format=yuv420p"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ss:.3f}", "-t", f"{input_t + 0.05:.3f}", "-i", src,
        "-vf", vf, "-t", f"{dur:.3f}", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "14",
        "-pix_fmt", "yuv420p", "-r", str(FPS), out,
    ]
    run(cmd)


def render_scene(segs: list[str], durs: list[float], T: float, out: str, fade_in: float, fade_out: float) -> None:
    n = len(segs)
    if n == 1:
        vf = f"fade=t=in:st=0:d={fade_in:.2f},fade=t=out:st={max(T - fade_out, 0):.3f}:d={fade_out:.2f},format=yuv420p"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", segs[0], "-vf", vf, "-t", f"{T:.3f}", "-an",
             "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", "-r", str(FPS), out])
        return
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for s in segs:
        cmd += ["-i", s]
    parts = []
    lab, acc = "0:v", durs[0]
    for k in range(1, n):
        off = acc - XFADE
        nxt = f"v{k}"
        parts.append(f"[{lab}][{k}:v]xfade=transition=fade:duration={XFADE}:offset={off:.3f}[{nxt}]")
        acc = off + durs[k]
        lab = nxt
    parts.append(f"[{lab}]fade=t=in:st=0:d={fade_in:.2f},fade=t=out:st={max(T - fade_out, 0):.3f}:d={fade_out:.2f},format=yuv420p[vout]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]", "-t", f"{T:.3f}", "-an",
            "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", "-r", str(FPS), out]
    run(cmd)


def allocate(T: float, items: list[dict], caps: list[float]) -> list[float]:
    """把场景时长 T 分给 n 个子镜头，考虑内部交叉淡化重叠；视频镜头超过上限的部分按权重重新分配。"""
    n = len(items)
    if n == 1:
        return [T]
    S = T + XFADE * (n - 1)
    w = [float(it.get("w", 1.0)) for it in items]
    di = [0.0] * n
    free = set(range(n))
    remaining = S
    while free:
        wsum = sum(w[i] for i in free)
        changed = False
        for i in list(free):
            share = remaining * w[i] / wsum
            if share > caps[i]:
                di[i] = caps[i]
                free.discard(i)
                remaining -= caps[i]
                changed = True
        if not changed:
            for i in free:
                di[i] = remaining * w[i] / wsum
            break
    total = sum(di) - XFADE * (n - 1)
    if total < T - 0.05:
        raise RuntimeError(f"素材总时长不足: 需要 {T:.2f}s, 只能排 {total:.2f}s，请调整分镜")
    return di


# ---------------------------------------------------------------- ASS subtitles

def ass_time(t: float) -> str:
    t = max(t, 0)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def ass_escape(s: str) -> str:
    return s.replace("{", "(").replace("}", ")").replace("\n", " ")


def _align_punct(text: str, words: list[dict]) -> list[tuple[dict, str]]:
    """edge-tts 的 WordBoundary 不含标点；把原文标点对齐回每个词后面。"""
    pos = 0
    out: list[tuple[dict, str]] = []
    toks = [w["text"] for w in words]
    for i, w in enumerate(words):
        t = w["text"]
        idx = text.find(t, pos)
        if idx < 0:
            out.append((w, ""))
            continue
        pos = idx + len(t)
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if nxt:
            j = text.find(nxt, pos)
            between = text[pos:j] if j >= 0 else text[pos:pos + 8]
        else:
            between = text[pos:]
        out.append((w, "".join(c for c in between if c in PUNCT)))
    return out


def words_to_cues(text: str, words: list[dict], max_chars: int = 15) -> list[tuple[float, float, str]]:
    if not words:
        return []
    aligned = _align_punct(text, words)
    groups: list[list[tuple[dict, str]]] = []
    cur: list[tuple[dict, str]] = []

    def flush() -> None:
        nonlocal cur
        if cur:
            groups.append(cur)
            cur = []

    for i, (w, punct) in enumerate(aligned):
        cur.append((w, punct))
        nxt = aligned[i + 1][0] if i + 1 < len(aligned) else None
        gap = (nxt["offset"] - (w["offset"] + w["duration"])) if nxt else 999.0
        plen = sum(len(x[0]["text"]) for x in cur)
        hard = any(c in "。！？；：.!?;:" for c in punct)
        soft = any(c in "，、" for c in punct)
        # 太短的半句（如「星期一，」）不单独成行，和下一句合并
        if hard or (soft and plen >= 5) or gap > 0.45 or plen >= max_chars or nxt is None:
            flush()

    out: list[tuple[float, float, str]] = []
    for i, g in enumerate(groups):
        start = g[0][0]["offset"]
        end = g[-1][0]["offset"] + g[-1][0]["duration"]
        if i + 1 < len(groups):
            end = min(end + 0.15, groups[i + 1][0][0]["offset"] - 0.02)
        else:
            end = end + 0.30
        end = max(end, start + 0.6)
        parts: list[str] = []
        for w, punct in g:
            parts.append(w["text"])
            keep = [c for c in punct if c in KEEP_PUNCT or c == "、"]
            if keep:
                parts.append(keep[-1])
        disp = "".join(parts).strip().rstrip("，、；：,; ")
        if disp.strip("。！？…. "):
            out.append((start, end, disp))
    return out


def make_ass(timeline: list[dict], out_path: str, total: float) -> None:
    fam = FONT_FAMILY
    # ASS 颜色是 &HAABBGGRR —— 用主题强调色给左上角角标文字上色
    accent = f"&H00{GOLD[2]:02X}{GOLD[1]:02X}{GOLD[0]:02X}"
    if H > W:  # 竖屏 9:16
        styles = (
            f"Style: Narration,{fam},56,&H00FFFFFF,&H000000FF,&H00141414,&H80000000,-1,0,0,0,100,100,1,0,1,3.4,1.4,2,60,60,170,1\n"
            f"Style: NarrationCard,{fam},56,&H00FFFFFF,&H000000FF,&H00141414,&H80000000,-1,0,0,0,100,100,1,0,1,3.4,1.4,2,60,60,170,1\n"
            f"Style: Label,{fam},34,{accent},&H000000FF,&H99141414,&H99141414,-1,0,0,0,100,100,2,0,3,11,0,7,44,40,60,1"
        )
    else:
        styles = (
            f"Style: Narration,{fam},60,&H00FFFFFF,&H000000FF,&H00141414,&H80000000,-1,0,0,0,100,100,1,0,1,3.4,1.4,2,90,90,72,1\n"
            f"Style: NarrationCard,{fam},58,&H00FFFFFF,&H000000FF,&H00141414,&H80000000,-1,0,0,0,100,100,1,0,1,3.4,1.4,2,90,90,196,1\n"
            f"Style: Label,{fam},36,{accent},&H000000FF,&H99141414,&H99141414,-1,0,0,0,100,100,2,0,3,11,0,7,54,40,46,1"
        )
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for sc in timeline:
        if sc.get("label"):
            lines.append(
                f"Dialogue: 1,{ass_time(sc['start'] + 0.15)},{ass_time(sc['end'] - 0.30)},Label,,0,0,0,,"
                f"{{\\fad(250,350)}}{ass_escape(sc['label'])}"
            )
        if not sc.get("text"):
            continue
        style = "NarrationCard" if sc["type"] in ("title", "outro") else "Narration"
        for cs, ce, text in words_to_cues(sc["text"], sc["words"]):
            gs = sc["start"] + sc["lead"] + cs - 0.03
            ge = min(sc["start"] + sc["lead"] + ce, sc["end"] - 0.15)
            if ge - gs < 0.35:
                continue
            lines.append(f"Dialogue: 0,{ass_time(gs)},{ass_time(ge)},{style},,0,0,0,,{ass_escape(text)}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD，默认今天")
    ap.add_argument("--force-tts", action="store_true")
    ap.add_argument("--skip-tts", action="store_true", help="只用缓存，缺了就报错")
    ap.add_argument("--bgm-volume", type=float, default=0.20)
    ap.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9",
                    help="输出画幅：16:9 横屏（默认）或 9:16 竖屏")
    ap.add_argument("--reuse-scenes", action="store_true",
                    help="复用 build/<date>/video_only.mp4，只重做字幕/音频/混音（改文案后可配合 --force-tts）")
    args = ap.parse_args()
    day = args.date

    global W, H, CARD_W, CARD_H, GOLD
    if args.aspect == "9:16":
        W, H, CARD_W, CARD_H = 1080, 1920, 2160, 3840
    variant = "" if args.aspect == "16:9" else "_" + args.aspect.replace(":", "x")

    if not shutil_ok():
        raise SystemExit("ffmpeg / ffprobe not found in PATH")

    data_dir = os.path.join(ROOT, "data", day)
    build_dir = os.path.join(ROOT, "build", day + variant)
    out_dir = os.path.join(ROOT, "output", day)
    manifest = json.load(open(os.path.join(data_dir, "manifest.json"), encoding="utf-8"))
    story = json.load(open(os.path.join(data_dir, "storyboard.json"), encoding="utf-8"))
    theme = story.get("theme", "warm")
    if theme not in THEMES:
        print(f"[warn] 未知 theme {theme!r}，可选: {', '.join(THEMES)}，已回退 warm")
        theme = "warm"
    GOLD = THEMES[theme]
    index = json.load(open(os.path.join(ROOT, "preview", day, "index.json"), encoding="utf-8"))
    for sub in ("tts", "seg", "scenes", "cards", "audio"):
        os.makedirs(os.path.join(build_dir, sub), exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    if variant:
        # 竖屏与横屏共用同一份分镜和 TTS 文案：把默认 build/<date>/tts 的缓存拷过来，避免重复合成
        base_tts = os.path.join(ROOT, "build", day, "tts")
        if os.path.isdir(base_tts):
            import shutil as _shutil

            for name in os.listdir(base_tts):
                dst = os.path.join(build_dir, "tts", name)
                if not os.path.exists(dst):
                    _shutil.copy2(os.path.join(base_tts, name), dst)

    # ---- 统计数字
    moments = manifest.get("moments") or []
    if not moments:
        raise SystemExit(f"data/{day}/manifest.json 里没有时刻数据，先检查 fetch_day.py 的输出")
    all_files = [f for m in moments for f in m["files"]]
    t0 = min(m["start_time"] for m in moments)[11:16]
    t1 = max(m["end_time"] for m in moments)[11:16]
    span_min = int(round((int(t1[:2]) * 60 + int(t1[3:]) - int(t0[:2]) * 60 - int(t0[3:]))))
    stats = {
        "moments": len(moments),
        "files": len(all_files),
        "videos": sum(1 for f in all_files if f["media_type"] == "VIDEO"),
        "images": sum(1 for f in all_files if f["media_type"] == "IMAGE"),
        "t_start": t0,
        "t_end": t1,
        "span": f"{span_min // 60} 小时 {span_min % 60} 分",
        "days": len({str(m.get("date")) for m in moments if m.get("date")}) or 1,
        "date": day,
    }
    print("stats:", stats)

    # ---- TTS
    t_begin = time.time()
    scenes = story["scenes"]
    voice, rate = story.get("voice", "zh-CN-XiaoxiaoNeural"), story.get("rate", "+6%")
    print(f"[1/6] TTS ({voice}, rate {rate})")
    tts: list[dict] = []
    for i, sc in enumerate(scenes):
        text = sc.get("text", "")
        if not text:
            tts.append({"file": None, "words": [], "dur": 0.0, "backend": "-"})
            continue
        if args.skip_tts:
            mp3 = os.path.join(build_dir, "tts", f"s{i:02d}.mp3")
            wj = os.path.join(build_dir, "tts", f"s{i:02d}.words.json")
            if not (os.path.exists(mp3) and os.path.exists(wj)):
                raise RuntimeError(f"missing tts cache for scene {i}")
            r = {"file": mp3, "words": json.load(open(wj, encoding="utf-8")), "backend": "edge(cache)"}
        else:
            r = asyncio.run(tts_scene(i, text, voice, rate, os.path.join(build_dir, "tts"), build_dir, args.force_tts))
        r["dur"] = ffprobe_duration(r["file"])
        tts.append(r)
        print(f"  s{i:02d} {r['dur']:.2f}s [{r['backend']}] {text[:24]}...")

    # ---- 时间线
    timeline: list[dict] = []
    cur = 0.0
    for i, (sc, t) in enumerate(zip(scenes, tts)):
        if sc["type"] in ("title", "outro"):
            lead, tail, mind = sc.get("lead", 0.8), sc.get("tail", 1.4), sc.get("min", 5.0)
            dur = max(t["dur"] + lead + tail, mind)
        else:
            lead, tail = 0.45, 0.75
            dur = max(t["dur"] + lead + tail, 2.5)
        dur = round(dur, 3)
        timeline.append({"i": i, "type": sc["type"], "start": cur, "end": cur + dur, "dur": dur, "lead": lead,
                         "text": sc.get("text", ""), "words": t["words"], "label": sc.get("label"), "scene": sc})
        cur += dur
    total = round(cur, 3)
    print(f"timeline total: {total:.1f}s, {len(timeline)} scenes")

    video_only = os.path.join(build_dir, "video_only.mp4")
    reuse = args.reuse_scenes and os.path.exists(video_only)
    if args.reuse_scenes and not reuse:
        print("[warn] --reuse-scenes 需要已有的 video_only.mp4，本次完整渲染")

    # ---- 片头/片尾卡片
    print("[2/6] cards")
    title_png, outro_png = make_cards(story, index, stats, os.path.join(build_dir, "cards"))

    # ---- 渲染每个场景
    if reuse:
        print("[3/6] render scenes: reused")
    else:
        print("[3/6] render scenes")
    scene_files: list[tuple[str, float]] = []
    kb_count = 0
    for tl in ([] if reuse else timeline):
        sc = tl["scene"]
        T = tl["dur"]
        sdir = os.path.join(build_dir, "seg")
        segs: list[str] = []
        durs: list[float] = []
        if sc["type"] in ("title", "outro"):
            png = title_png if sc["type"] == "title" else outro_png
            seg = os.path.join(sdir, f"s{tl['i']:02d}_00.mp4")
            render_image_seg(png, seg, T, "in", card=True)
            segs, durs = [seg], [T]
        else:
            items = sc["items"]
            caps: list[float] = []
            for it in items:
                e = index[it["ref"]]
                caps.append(ffprobe_duration(os.path.join(ROOT, e["path"])) * 1.95 if e["type"] == "VIDEO" else 9e9)
            di = allocate(T, items, caps)
            for k, (it, d) in enumerate(zip(items, di)):
                e = index[it["ref"]]
                src = os.path.join(ROOT, e["path"])
                seg = os.path.join(sdir, f"s{tl['i']:02d}_{k:02d}.mp4")
                if e["type"] == "VIDEO":
                    render_video_seg(src, seg, d)
                else:
                    kb = it.get("kb") or KB_CYCLE[kb_count % len(KB_CYCLE)]
                    kb_count += 1
                    render_image_seg(src, seg, d, kb)
                segs.append(seg)
                durs.append(d)
        scene_mp4 = os.path.join(build_dir, "scenes", f"s{tl['i']:02d}.mp4")
        if sc["type"] == "media":
            render_scene(segs, durs, T, scene_mp4, 0.20, 0.25)
        else:
            render_scene(segs, durs, T, scene_mp4, 0.55, 0.55)
        scene_files.append((scene_mp4, T))
        print(f"  scene {tl['i']:02d} [{sc['type']:5s}] {T:5.2f}s -> {os.path.basename(scene_mp4)}")

    # ---- 拼接场景 + 旁白音轨
    print("[4/6] concat scenes + narration track")
    if reuse:
        print("  video_only.mp4 kept")
    else:
        with open(os.path.join(build_dir, "scenes.txt"), "w", encoding="utf-8") as f:
            for p, _ in scene_files:
                rel = os.path.relpath(p, build_dir).replace("\\", "/")
                f.write(f"file '{rel}'\n")
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "scenes.txt", "-c", "copy", "video_only.mp4"], cwd=build_dir)

    wav_list = []
    for tl, t in zip(timeline, tts):
        wav = os.path.join(build_dir, "audio", f"s{tl['i']:02d}.wav")
        T = tl["dur"]
        if t["file"]:
            af = (f"aresample=48000,pan=stereo|c0=c0|c1=c0,adelay={int(tl['lead'] * 1000)}:all=1,"
                  f"apad=whole_dur={T:.3f},atrim=0:{T:.3f}")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", t["file"], "-af", af, "-ac", "2", "-ar", "48000",
                 "-c:a", "pcm_s16le", "-t", f"{T:.3f}", wav])
        else:
            run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", f"{T:.3f}", "-c:a", "pcm_s16le", wav])
        wav_list.append(wav)
    with open(os.path.join(build_dir, "audio.txt"), "w", encoding="utf-8") as f:
        for w in wav_list:
            f.write(f"file '{os.path.relpath(w, build_dir).replace(os.sep, '/')}'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "audio.txt", "-c", "copy", "narration.wav"], cwd=build_dir)
    narr_dur = ffprobe_duration(os.path.join(build_dir, "narration.wav"))
    print(f"  narration.wav {narr_dur:.2f}s")

    # ---- 字幕 + 背景音乐
    print("[5/6] subtitles + bgm")
    make_ass(timeline, os.path.join(build_dir, "subs.ass"), total)
    bgm = os.path.join(build_dir, "bgm.wav")
    bgm_cmd = [sys.executable, os.path.join(ROOT, "scripts", "make_bgm.py"), "--duration", f"{total:.2f}", "--out", bgm]
    music = story.get("music") or {}
    if "seed" in music:
        bgm_cmd += ["--seed", str(int(music["seed"]))]
    if "bpm" in music:
        bgm_cmd += ["--bpm", str(float(music["bpm"]))]
    if "brightness" in music:
        bgm_cmd += ["--brightness", str(float(music["brightness"]))]
    run(bgm_cmd)

    # ---- 最终合成
    print("[6/6] final mux")
    prefix = story.get("output_prefix", "今日视频")
    out_mp4 = os.path.join(out_dir, f"{prefix}{'' if args.aspect == '16:9' else '竖版'}_{day}.mp4")
    fc = (
        "[0:v]ass=subs.ass[v];"
        "[1:a]aresample=48000,volume=1.0[a1];"
        f"[2:a]aresample=48000,volume={args.bgm_volume:.3f},afade=t=in:st=0:d=1.5,afade=t=out:st={max(total - 2.6, 0):.2f}:d=2.6[a2];"
        "[a1][a2]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
    )
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", "video_only.mp4", "-i", "narration.wav", "-i", "bgm.wav",
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
         "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out_mp4], cwd=build_dir)

    size_mb = os.path.getsize(out_mp4) / 1e6
    print(f"done in {time.time() - t_begin:.0f}s -> {out_mp4} ({size_mb:.1f} MB, {ffprobe_duration(out_mp4):.1f}s)")


def shutil_ok() -> bool:
    import shutil

    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
