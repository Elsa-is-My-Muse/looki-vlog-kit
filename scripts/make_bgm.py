#!/usr/bin/env python
"""用 numpy 合成一段轻柔的背景音乐（暖色 pad + 分解和弦），零外部素材。

用法:
    python scripts/make_bgm.py --duration 110 --out build/2026-12-21/bgm.wav
    python scripts/make_bgm.py --duration 42 --out bgm.wav --seed 7 --bpm 72 --brightness 0.7
"""
from __future__ import annotations

import argparse
import os
import sys
import wave

import numpy as np

SR = 48000
DEFAULT_BPM = 66.0
DEFAULT_SEED = 20261221

# 每个和弦一组 MIDI 音高（C4=60）
CHORDS = [
    [48, 55, 59, 64, 67, 71],   # Cmaj9 (C3 G3 B3 E4 G4 B4)
    [45, 52, 55, 60, 64, 67],   # Am7
    [41, 48, 52, 57, 60, 64],   # Fmaj7
    [43, 50, 55, 59, 62, 64],   # G6
]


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


def pad_voice(midi: float, dur: float, brightness: float = 0.5) -> np.ndarray:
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
    return sig * env * 0.045


def pluck(midi: float, dur: float = 2.2, brightness: float = 0.5) -> np.ndarray:
    """拨弦音色。brightness 越大泛音越丰富、衰减越慢。"""
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = (np.sin(2 * np.pi * f * t)
           + (0.15 + 0.40 * brightness) * np.sin(2 * np.pi * 2 * f * t)
           + (0.02 + 0.12 * brightness) * np.sin(2 * np.pi * 3 * f * t))
    env = np.exp(-t * (3.4 - 1.6 * brightness)) * np.minimum(1.0, t / 0.012)
    return sig * env * 0.085


def main() -> None:
    ap = argparse.ArgumentParser(description="合成轻柔背景音乐（零外部素材）")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help="随机种子，不同种子得到不同的分解和弦变化")
    ap.add_argument("--bpm", type=float, default=DEFAULT_BPM, help="速度（拍/分钟），默认 66")
    ap.add_argument("--brightness", type=float, default=0.5, help="0..1，音色明亮程度，默认 0.5")
    args = ap.parse_args()

    bpm = max(30.0, min(args.bpm, 180.0))
    brightness = max(0.0, min(args.brightness, 1.0))
    beat = 60.0 / bpm
    bar = 4 * beat  # 一个和弦 4 拍

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    total = int((args.duration + 0.5) * SR)
    buf = np.zeros((total, 2), dtype=np.float64)
    rng = np.random.default_rng(args.seed)
    chord_offset = int(args.seed) % len(CHORDS)

    n_bars = int(np.ceil(args.duration / bar)) + 1
    for b in range(n_bars):
        chord = CHORDS[(b + chord_offset) % len(CHORDS)]
        t0 = b * bar
        # 持续 pad
        for j, midi in enumerate(chord[:5]):
            pan = -0.5 + j * 0.25
            add(buf, t0, pad_voice(midi, bar + 1.6, brightness), pan)
        # 分解和弦（八分音符，随机留白）
        notes = chord[2:] + [chord[2] + 12] + chord[4:2:-1]
        step = beat / 2
        for e in range(8):
            if rng.random() < 0.42:
                continue
            midi = notes[(e + b) % len(notes)]
            if rng.random() < 0.25:
                midi += 12 if rng.random() < 0.5 else 0
            vel = 0.75 + 0.25 * rng.random()
            pan = rng.uniform(-0.45, 0.45)
            add(buf, t0 + e * step + rng.uniform(-0.008, 0.008), pluck(midi, brightness=brightness) * vel, pan)

    peak = np.abs(buf).max() or 1.0
    buf = buf / peak * 0.85
    pcm = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    with wave.open(args.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("bgm written:", args.out, f"{args.duration:.1f}s (bpm={bpm:g} seed={args.seed} brightness={brightness:g})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
