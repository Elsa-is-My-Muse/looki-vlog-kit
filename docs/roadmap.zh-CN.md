[English](roadmap.md) | [简体中文](roadmap.zh-CN.md)

# 路线图

这里按大致顺序列出大家提出过的想法。内容不代表承诺，欢迎通过 issue 推动你感兴趣的事项。

## 近期

- [x] **每周 / 每月回顾视频** — 已在 v0.4.0 发布，脚本为 `scripts/make_recap.py`（每天选出最佳时刻并挑选精彩镜头）。
- [x] **从视频音频生成对话字幕** — 已在 v0.5.0 推出：可选的 `scripts/transcribe.py`（本地 Whisper，需 `faster-whisper`）+ 分镜 item 的 `"quote"` 引用卡。
- [ ] **macOS 端到端验证** — CI 会在 Ubuntu 和 Windows 上运行单元测试。预计 macOS（Pillow/NumPy/ffmpeg + edge-tts）也能正常工作，但尚未完成端到端验证。
- [x] **更多卡片主题** — 已在 v0.4.0 推出：`storyboard.json` 的 `"theme": "warm" | "cool" | "mint" | "rose" | "mono"`。

## 后续 / 探索中

- [x] **竖屏优先的分镜** — 已在 v0.5.0 推出：media 场景可写 `"items_916"`，另有 `--fit blur`（虚化背景 + 完整画面）。
- [x] **多语言旁白** — SKILL.md 加入英文旁白规范；demo 默认英文（`make_demo.py --lang en`）。
- [x] **其他 TTS 后端** — v0.5.0 新增 `--tts piper`（`--piper-model voice.onnx`），与 `--tts sapi`（Windows）、`--tts edge` 并列。
- [ ] **插件打包** — 除了兼容 `npx skills` 的 skill 目录，也作为 Claude Code / Codex 插件发布。

## 明确不在计划中

- 托管式 Web 界面或云端渲染 — 本工具有意采用本地优先的方式，让你的生活记录保存在自己的机器上。
- 随附音乐或素材 — 背景音乐会在运行时合成。
