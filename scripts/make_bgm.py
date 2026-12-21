#!/usr/bin/env python
"""用 numpy 合成一段轻柔的背景音乐（暖色 pad + 分解和弦），零外部素材。

用法: python scripts/make_bgm.py --duration 110 --out build/2026-12-21/bgm.wav
"""
from __future__ import annotations

import argparse
import os
import wave

import numpy as np

SR = 48000
BPM = 66.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT  # 一个和弦 4 拍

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
    """把单声道 sig 以 pan(-1..1) 混入立体声 buf。"""
    i0 = int(start * SR)
    if i0 >= len(buf):
        return
    n = min(len(sig), len(buf) - i0)
    left = np.sqrt(0.5 * (1 - pan))
    right = np.sqrt(0.5 * (1 + pan))
    buf[i0:i0 + n, 0] += sig[:n] * left
    buf[i0:i0 + n, 1] += sig[:n] * right


def pad_voice(midi: float, dur: float) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = np.zeros_like(t)
    for k, amp in ((1, 1.0), (2, 0.28), (3, 0.08)):
        sig += amp * np.sin(2 * np.pi * f * k * t + 0.3 * k)
        sig += amp * 0.5 * np.sin(2 * np.pi * f * k * 1.003 * t + 0.7 * k)
    attack, release = 1.4, 1.8
    env = np.minimum(1.0, t / attack) * np.minimum(1.0, (dur - t) / release)
    env = np.clip(env, 0, 1) ** 1.5
    return sig * env * 0.045


def pluck(midi: float, dur: float = 2.2) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    f = hz(midi)
    sig = np.sin(2 * np.pi * f * t) + 0.30 * np.sin(2 * np.pi * 2 * f * t) + 0.07 * np.sin(2 * np.pi * 3 * f * t)
    env = np.exp(-t * 2.6) * np.minimum(1.0, t / 0.012)
    return sig * env * 0.085


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    total = int((args.duration + 0.5) * SR)
    buf = np.zeros((total, 2), dtype=np.float64)
    rng = np.random.default_rng(20261221)

    n_bars = int(np.ceil(args.duration / BAR)) + 1
    for bar in range(n_bars):
        chord = CHORDS[bar % len(CHORDS)]
        t0 = bar * BAR
        # 持续 pad
        for j, midi in enumerate(chord[:5]):
            pan = -0.5 + j * 0.25
            add(buf, t0, pad_voice(midi, BAR + 1.6), pan)
        # 分解和弦（八分音符，随机留白）
        notes = chord[2:] + [chord[2] + 12] + chord[4:2:-1]
        step = BEAT / 2
        for e in range(8):
            if rng.random() < 0.42:
                continue
            midi = notes[(e + bar) % len(notes)]
            if rng.random() < 0.25:
                midi += 12 if rng.random() < 0.5 else 0
            vel = 0.75 + 0.25 * rng.random()
            pan = rng.uniform(-0.45, 0.45)
            add(buf, t0 + e * step + rng.uniform(-0.008, 0.008), pluck(midi) * vel, pan)

    peak = np.abs(buf).max() or 1.0
    buf = buf / peak * 0.85
    pcm = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    with wave.open(args.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("bgm written:", args.out, f"{args.duration:.1f}s")


if __name__ == "__main__":
    main()
