#!/usr/bin/env python
"""用 numpy 合成一段轻柔的背景音乐（零外部素材）。

风格 --style:
    ambient  暖色 pad + 分解和弦（默认）
    piano    稀疏的钢琴感琶音 + 轻 pad + 低音
    lofi     柔和拨弦 + 轻微摇摆节奏 + 底噪

用法:
    python scripts/make_bgm.py --duration 110 --out build/2026-12-21/bgm.wav
    python scripts/make_bgm.py --duration 42 --out bgm.wav --style piano --seed 7 --bpm 60
"""
from __future__ import annotations

import argparse
import os
import sys
import wave

import numpy as np

SR = 48000
DEFAULT_SEED = 20261221
DEFAULT_BPM = {"ambient": 66.0, "piano": 60.0, "lofi": 76.0}
STYLES = ("ambient", "piano", "lofi")

# 每个和弦一组 MIDI 音高（C4=60）
CHORDS = [
    [48, 55, 59, 64, 67, 71],   # Cmaj9 (C3 G3 B3 E4 G4 B4)
    [45, 52, 55, 60, 64, 67],   # Am7
    [41, 48, 52, 57, 60, 64],   # Fmaj7
    [43, 50, 55, 59, 62, 64],   # G6
]

# 风格参数：pad 增益 / 跳过音符概率 / 八分音符摇摆比例 / 是否加低音 / 底噪
STYLE_PARAMS = {
    "ambient": {"pad_gain": 1.0, "skip": 0.42, "swing": 0.50, "bass": False, "noise": 0.0},
    "piano": {"pad_gain": 0.45, "skip": 0.52, "swing": 0.50, "bass": True, "noise": 0.0},
    "lofi": {"pad_gain": 1.15, "skip": 0.36, "swing": 0.58, "bass": False, "noise": 0.0045},
}


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def add(buf: np.ndarray, start: float, sig: np.ndarray, pan: float = 0.0) -> None:
    """把单声道 sig 以 pan(-1..1) 混入立体声 buf。start 略小于 0 时裁掉对应开头的采样。"""
    i0 = int(round(start * SR))
    if i0 < 0:
        sig = sig[-i0:]
        i0 = 0
    if i0 >= len(buf) or len(sig) == 0:
        return
    n = min(len(sig), len(buf) - i0)
    if n <= 0:
        return
    left = np.sqrt(0.5 * (1 - pan))
    right = np.sqrt(0.5 * (1 + pan))
    buf[i0:i0 + n, 0] += sig[:n] * left
    buf[i0:i0 + n, 1] += sig[:n] * right


def pad_voice(midi: float, dur: float, brightness: float = 0.5, gain: float = 1.0) -> np.ndarray:
    """持续铺底音色。brightness 0..1 控制泛音多少（越大越亮）。"""
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = np.zeros_like(t)
    partials = ((1, 1.0), (2, 0.18 + 0.25 * brightness), (3, 0.03 + 0.12 * brightness))
    for k, amp in partials:
        sig += amp * np.sin(2 * np.pi * f * k * t + 0.3 * k)
        sig += amp * 0.5 * np.sin(2 * np.pi * f * k * 1.003 * t + 0.7 * k)
    attack, release = 1.4, 1.8
    env = np.minimum(1.0, t / attack) * np.minimum(1.0, (dur - t) / release)
    env = np.clip(env, 0, 1) ** 1.5
    return sig * env * 0.045 * gain


def pluck_ambient(midi: float, dur: float = 2.2, brightness: float = 0.5) -> np.ndarray:
    """ambient 风格的拨弦音色。"""
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = (np.sin(2 * np.pi * f * t)
           + (0.15 + 0.40 * brightness) * np.sin(2 * np.pi * 2 * f * t)
           + (0.02 + 0.12 * brightness) * np.sin(2 * np.pi * 3 * f * t))
    env = np.exp(-t * (3.4 - 1.6 * brightness)) * np.minimum(1.0, t / 0.012)
    return sig * env * 0.085


def pluck_piano(midi: float, dur: float = 3.0, brightness: float = 0.5) -> np.ndarray:
    """piano 风格：软起音、衰减更慢、泛音略多。"""
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = (np.sin(2 * np.pi * f * t)
           + (0.30 + 0.35 * brightness) * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 2.5)
           + (0.08 + 0.12 * brightness) * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t * 4.0)
           + 0.04 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-t * 6.0))
    env = np.exp(-t * (2.2 - 0.9 * brightness)) * np.minimum(1.0, t / 0.02)
    return sig * env * 0.10


def pluck_lofi(midi: float, dur: float = 2.4, brightness: float = 0.5) -> np.ndarray:
    """lofi 风格：双振荡器轻微失谐 + 短促柔和衰减。"""
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = (0.5 * np.sin(2 * np.pi * f * 0.997 * t) + 0.5 * np.sin(2 * np.pi * f * 1.003 * t)
           + (0.25 + 0.25 * brightness) * np.sin(2 * np.pi * 2 * f * t)
           + (0.05 + 0.08 * brightness) * np.sin(2 * np.pi * 3 * f * t))
    env = np.exp(-t * (2.4 - 0.8 * brightness)) * np.minimum(1.0, t / 0.03)
    return sig * env * 0.085


PLUCKS = {"ambient": pluck_ambient, "piano": pluck_piano, "lofi": pluck_lofi}


def main() -> None:
    ap = argparse.ArgumentParser(description="合成轻柔背景音乐（零外部素材）")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--style", choices=STYLES, default="ambient", help="音乐风格，默认 ambient")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help="随机种子，不同种子得到不同的分解和弦变化")
    ap.add_argument("--bpm", type=float, default=None, help="速度（拍/分钟）；默认 ambient 66 / piano 60 / lofi 76")
    ap.add_argument("--brightness", type=float, default=0.5, help="0..1，音色明亮程度，默认 0.5")
    args = ap.parse_args()

    style = args.style
    sp = STYLE_PARAMS[style]
    bpm_raw = args.bpm if args.bpm is not None else DEFAULT_BPM[style]
    bpm = max(30.0, min(bpm_raw, 180.0))
    brightness = max(0.0, min(args.brightness, 1.0))
    beat = 60.0 / bpm
    bar = 4 * beat  # 一个和弦 4 拍

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    total = int((args.duration + 0.5) * SR)
    buf = np.zeros((total, 2), dtype=np.float64)
    rng = np.random.default_rng(args.seed)
    chord_offset = int(args.seed) % len(CHORDS)
    pluck = PLUCKS[style]

    n_bars = int(np.ceil(args.duration / bar)) + 1
    for b in range(n_bars):
        chord = CHORDS[(b + chord_offset) % len(CHORDS)]
        t0 = b * bar
        # 持续 pad
        for j, midi in enumerate(chord[:5]):
            pan = -0.5 + j * 0.25
            add(buf, t0, pad_voice(midi, bar + 1.6, brightness, sp["pad_gain"]), pan)
        # 分解和弦（八分音符，随机留白；swing 让奇数位八分音符略滞后）
        notes = chord[2:] + [chord[2] + 12] + chord[4:2:-1]
        step = beat / 2
        for e in range(8):
            if rng.random() < sp["skip"]:
                continue
            midi = notes[(e + b) % len(notes)]
            if rng.random() < 0.25:
                midi += 12 if rng.random() < 0.5 else 0
            vel = 0.75 + 0.25 * rng.random()
            pan = rng.uniform(-0.45, 0.45)
            pair, idx = divmod(e, 2)
            pos_beats = pair + idx * sp["swing"]  # swing=0.5 → 标准八分；>0.5 奇数位略滞后
            add(buf, t0 + pos_beats * beat + rng.uniform(-0.008, 0.008), pluck(midi, brightness=brightness) * vel, pan)
            if sp["bass"] and e in (0, 4):
                add(buf, t0 + e * step, pluck(chord[0], dur=3.5, brightness=brightness) * 0.55, 0.0)

    if sp["noise"] > 0:
        noise = rng.standard_normal(total)
        win = 24
        noise = np.convolve(noise, np.ones(win) / win, mode="same") * (sp["noise"] * 12)
        buf[:, 0] += noise
        buf[:, 1] += np.roll(noise, 17)

    peak = np.abs(buf).max() or 1.0
    buf = buf / peak * 0.85
    pcm = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    with wave.open(args.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("bgm written:", args.out,
          f"{args.duration:.1f}s (style={style} bpm={bpm:g} seed={args.seed} brightness={brightness:g})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
