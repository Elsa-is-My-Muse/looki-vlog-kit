[English](roadmap.md) | [简体中文](roadmap.zh-CN.md)

# Roadmap

Ideas people have asked for, loosely ordered. Nothing here is a promise — open an issue if you want to push one forward.

## Near term

- [x] **Weekly / monthly recap video** — shipped in v0.4.0 as `scripts/make_recap.py` (best moment per day + top shots).
- [x] **Dialogue captions from video audio** — shipped in v0.5.0 as optional `scripts/transcribe.py` (local Whisper, needs `faster-whisper`) + `"quote"` quote cards on storyboard items.
- [ ] **macOS end-to-end verification** — CI runs the unit tests on Ubuntu and Windows; macOS is expected to work (Pillow/NumPy/ffmpeg + edge-tts) but hasn't been verified end to end.
- [x] **More card themes** — shipped in v0.4.0: `"theme": "warm" | "cool" | "mint" | "rose" | "mono"` in `storyboard.json`.

## Later / exploring

- [x] **Portrait-first storyboards** — shipped in v0.5.0: per-scene `"items_916"` for 9:16, plus `--fit blur` (blurred background, uncropped frame).
- [x] **i18n narration** — English narration guidance in SKILL.md and an English demo (`make_demo.py --lang en`, the default).
- [x] **Alternative TTS backends** — v0.5.0 adds `--tts piper` (`--piper-model voice.onnx`) alongside `--tts sapi` (Windows) and `--tts edge`.
- [ ] **Plugin packaging** — ship as a Claude Code / Codex plugin in addition to the `npx skills`-compatible skill folder.

## Explicitly not planned

- A hosted web UI or cloud rendering — this tool is deliberately local-first and keeps your lifelog on your machine.
- Bundled music or stock assets — the background music is synthesized on the fly.
