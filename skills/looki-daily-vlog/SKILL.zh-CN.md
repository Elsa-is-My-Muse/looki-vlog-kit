---
name: looki-daily-vlog
description: 把 Looki 穿戴设备记录的一天（时刻、照片、视频、日记、总结）做成带旁白、字幕、配乐的「今日 Vlog」（16:9 或 9:16），并生成 Markdown 日记 / 周记。Use when the user asks to turn Looki moments / recordings / lifelog into a daily vlog, recap video, or diary, or asks to run the looki-vlog-kit workflow.
---

# Looki 今日 Vlog 工作流

英文版见 [SKILL.md](SKILL.md)。

把某一天的 Looki 数据变成两样东西：

1. `output/<date>/今日视频_<date>.mp4`（竖屏 `今日视频竖版_<date>.mp4`）—— 1080p，约 1.5–2.5 分钟，TTS 旁白 + 词级同步字幕 + 合成背景音乐 + 片头片尾卡片
2. `output/<date>/日记_<date>.md` —— 按时间线整理的 Markdown 日记

整套流程在用户本机完成。**个人数据（`data/` `media/` `preview/` `build/` `output/`）只留在本地，绝不提交、绝不发布。**

## 前置条件

- 仓库根目录有 `scripts/`（`fetch_day.py`、`contact_sheet.py`、`analyze_media.py`、`auto_storyboard.py`、`build_video.py`、`make_bgm.py`、`make_diary.py`、`make_digest.py`、`make_recap.py`、`export_editable.py`、`pipeline.py`、`doctor.py`、`looki_cli.py`、`fonts.py`；可选：`transcribe.py`、`import_folder.py`、`make_demo.py`）
- 已安装 Node.js ≥ 18、Python ≥ 3.10、`ffmpeg` / `ffprobe`；`pip install -r requirements.txt`
- Looki CLI 已安装并登录（`looki auth status` 有输出即可）：
  - `npm install -g @looki-ai/cli`（或仓库内 `npm install`）
  - `looki config set base_url "https://open.looki.tech/"`
  - `looki login`
- 依赖：`requests pillow numpy edge-tts`（edge-tts 需要联网；失败时 Windows 上会回退到 SAPI）
- 可先跑 `python scripts/doctor.py` 自检

## 两种运行模式

- **智能体模式（推荐，质量更好）**：按下面第 1–7 步走，你看拼版、读分析、亲手挑镜头写旁白
- **兜底模式**：`python scripts/pipeline.py --date <D>` 一条命令跑完；缺少 `storyboard.json` 时由 `auto_storyboard.py` 用分析分自动挑镜头、用时刻描述当旁白。用户只想快速看个成片时用这个
- **没有 Looki 设备**：`python scripts/make_demo.py` 用合成素材演示；任意本地照片/视频文件夹可用 `python scripts/import_folder.py --dir <文件夹> --date <D>` 导入成 manifest，再照常跑 `analyze_media.py` → `auto_storyboard.py` → `build_video.py`

## 流程

设 `D` 为目标日期（`YYYY-MM-DD`，用户没指定就用今天）。

### 第 1 步：拉取当天数据

```bash
python scripts/fetch_day.py --date <D>
```

产物：
- `data/<D>/manifest.json` —— 每个时刻的标题、描述、起止时间、地点、`audio_summary`、`search_context`、文件列表（本地路径、类型、时长/尺寸、创建时间）
- `data/<D>/journals.json` / `summary_daily.json` / `memory_overview.json`（可能为空）
- `media/<D>/<NN>/<file_id>.<ext>` —— 原始图片/视频

媒体 URL 是预签名地址，10 分钟过期，脚本在同一次运行里下载完；若出现 `failed`，重跑一次即可。

### 第 2 步：生成缩略图拼版

```bash
python scripts/contact_sheet.py --date <D>
```

产物 `preview/<D>/m<NN>_p<k>.jpg`（4×4 拼版，每格左上角是镜头编号，底部是类型/时长/时间）+ `preview/<D>/index.json`（`"m07-14"` → 文件路径）。

**用图片查看工具逐张看拼版**——挑镜头靠眼睛，不要只凭标题猜。

### 第 2.5 步：素材质量分析（本地、离线）

```bash
python scripts/analyze_media.py --date <D>
```

产出 `data/<D>/analysis.json`：每个文件有 `score`（0–1）、`flags`（`dark` / `overexposed` / `blurry` / `shaky` / `static` / `duplicate`）、`dup_group`、`sharpness`、`brightness`、`motion`，`ref` 与拼版编号一致（`m07-14`）。

挑镜头时先看它：带 `duplicate` / `blurry` / `dark` / `overexposed` / `shaky` 标签的默认不选；同分时图片优先选 `sharpness` 高的。当然最终还是要看图确认。

### 第 2.75 步（可选）：对白转写

```bash
python scripts/transcribe.py --date <D> --limit 40 [--model base] [--lang auto]
```

用本地 Whisper（需 `pip install faster-whisper`，模型首次使用自动下载）转写当天视频片段，写出 `data/<D>/dialogue.json`（`quotes`：`ref`、`text`、`start`、`end`）。挑一句有意思的写进分镜 item 的 `"quote"`，渲染时会在该镜头期间作为强调色引用卡显示在旁白字幕上方。

### 第 3 步：写分镜 `data/<D>/storyboard.json`

参考 `examples/storyboard.example.json`。结构：

```json
{
  "voice": "zh-CN-XiaoxiaoNeural",
  "rate": "+6%",
  "title_card":  { "bg": "m02-11", "kicker": "LOOKI · 今日回顾", "title": "2026年1月1日",
                   "subtitle": "星期四 · 城市名", "footer": "{moments} 个时刻 · {files} 个文件 · {t_start}—{t_end}" },
  "outro_card":  { "bg": "m07-06", "kicker": "TODAY IN NUMBERS", "title": "今天，被认真记录。",
                   "subtitle": "从 {t_start} 到 {t_end}，镜头替我记住了这些：",
                   "stats": [["{moments}","个时刻"],["{files}","个文件"],["{videos} / {images}","视频 / 图片"],["{span}","记录时长"]],
                   "footer": "Looki × looki-vlog-kit · {date}" },
  "scenes": [
    { "type": "title", "text": "开场白……", "lead": 0.8, "tail": 1.2, "min": 5.5 },
    { "type": "media", "label": "10:02 · 会议室｜技术攻关", "text": "旁白……",
      "items": [ {"ref": "m01-30"}, {"ref": "m01-35", "kb": "out"}, {"ref": "m01-09", "w": 1.2} ] },
    { "type": "outro", "text": "结束语……", "lead": 0.9, "tail": 1.8, "min": 6.0 }
  ]
}
```

字段说明：
- `items[].ref`：`m<时刻序号两位>-<镜头编号两位>`，来自 `preview/<D>/index.json`
- `items[].kb`（仅图片）：`in` 推近 / `out` 拉远 / `pan_r` 右移 / `pan_l` 左移；不写则自动轮换
- `items[].w`：该镜头在场景里的时长权重，默认 1
- `items[].quote`（可选）：该镜头显示的短引用文字（配合 `transcribe.py` 的对白）
- `label`：左上角常驻角标，建议 `HH:MM · 地点｜主题`
- 卡片里 `{moments} {files} {videos} {images} {t_start} {t_end} {span} {days} {date}` 由脚本自动填充
- 可选字段：`"theme"`（`warm` 默认暖金 / `cool` / `mint` / `rose` / `mono`，影响卡片强调色与角标文字色）、`"music"`（`{"style": "ambient|piano|lofi", "seed": 7, "bpm": 72, "brightness": 0.6}`，都可省略）、`"subtitle"`（`{"size": 1.0, "color": "#FFFFFF", "outline": 3.4, "margin_v": 72, "box": false, "show_label": true}`，都可省略；`box: true` 为底框字幕，`show_label: false` 隐藏左上角角标）、`"output_prefix"`（输出文件名前缀，默认「今日视频」）
- media 场景可选 `"items_916"`：`--aspect 9:16` 时优先使用的另一套镜头（否则沿用 16:9 的 items 居中裁切）
- 每个 `media` 场景最好 2–4 个镜头，全片 7–10 个场景，控制总时长 1.5–2.5 分钟

**挑镜头原则（第一人称设备素材）**
- 优先：画面能看出「在做什么」的镜头——手敲键盘、屏幕、同事、饭盒、设备、窗外
- 避免：天花板/桌底/衣服遮挡/黑屏/运动模糊，以及同一角度连续多张几乎一样的（留最新或最清晰的一张）
- 视频镜头优先于同一时刻的静态图片（更有动感），但 4:3 的 1600×1200 视频裁成 16:9 会切掉上下，确认主体在中间
- 涉及公司代码、客户信息、聊天记录、人脸的镜头，提醒用户自行判断能否放进视频
- 用 `manifest.json` 里的 `description` / `audio_summary` / 图片观感交叉验证，别写错事实

**旁白文案原则**
- 中文口播，每场景 30–70 字，像日记旁白，不像新闻稿；句子短，有细节
- 只用素材里能看到/听到的事实（标题、描述、audio_summary、画面）；不要编造天气、情绪、对话
- 时间统一用 24 小时制口语（"上午十点""傍晚六点半"），和 `start_time`/`end_time` 对齐
- 结尾可以自然带出数字：时刻数、文件数、起止时间（和 `outro_card` 的 `stats` 一致）
- 不写「Looki 记录显示」这类机器口吻；第一人称「我」或中性旁白都可以

**English narration (when the user writes in English / uses an `en-US-*` voice)**
- 2–3 short sentences per scene (~15–30 words). Read it aloud in your head; if it drags, cut
- Subtitles wrap around 15 characters per line in `words_to_cues`, so keep clauses short and use commas — long sentences split at commas or hard-wrap mid-phrase
- Pick `voice` like `en-US-AriaNeural` or `en-US-GuyNeural`, `rate` around `+0%`–`+8%`
- Card copy (`title_card`, `outro_card`) and `label`s should be in the same language as the narration

### 第 4 步：渲染视频

```bash
python scripts/build_video.py --date <D>
```

- 首次会逐场景调 edge-tts（带词级时间戳，缓存在 `build/<D>/tts/`）；之后改文案只需重跑，缓存自动命中，加 `--force-tts` 强制重合成
- 中间产物（分镜段、场景、卡片、`subs.ass`、`bgm.wav`）在 `build/<D>/`，成片在 `output/<D>/`
- 默认参数可调：`--bgm-volume 0.2`、`--skip-tts`
- 只改了旁白文案（未动分镜镜头）时可以加 `--reuse-scenes`，复用已渲染的 `video_only.mp4`，只重做字幕/配音/混音，省去几分钟的镜头渲染
- 竖屏版：`python scripts/build_video.py --date <D> --aspect 9:16` → `output/<D>/今日视频竖版_<D>.mp4`；中间文件在 `build/<D>_9x16/`，会自动复用 `build/<D>/tts/` 的旁白缓存
- 竖屏不想硬裁：加 `--fit blur`（虚化背景 + 完整画面居中）
- 离线/换 TTS：`--tts piper --piper-model <voice.onnx>`（或环境变量 `LOOKI_PIPER_MODEL`）；`--tts sapi` 用 Windows 自带语音

### 第 5 步：抽帧自查

```bash
mkdir -p build/check
ffmpeg -y -ss <秒> -i "output/<D>/今日视频_<D>.mp4" -frames:v 1 -vf scale=960:540 build/check/f.jpg
```

至少检查：片头卡片、每个场景第一句字幕（标点是否正常、有没有溢出）、片尾卡片（数字排版是否重叠）。发现问题改 `scripts/build_video.py` 或分镜后重跑。

### 第 6 步：生成日记

```bash
python scripts/make_diary.py --date <D>
```

输出 `output/<D>/日记_<D>.md`：今日概览、时间线（每个时刻的时间/标题/描述/音频要点）、Looki 自带日记与每日总结、素材统计。可以用 `--out` 指定路径。

用户要周记/月记时，把范围内的日期都拉取后汇总：

```bash
python scripts/make_digest.py --from-date <起> --to-date <止> --title 周记
```

输出 `output/digest/<起>_<止>.md`：总览、每日一览表、每日片段、日记摘录、素材统计。

想要周 / 月回顾**视频**时（每天挑一个最高分时刻 + 最多 2 个镜头拼成回顾片）：

```bash
python scripts/make_recap.py --from-date <起> --to-date <止> --title 周回顾 --theme cool
```

会生成 `data/<起>_<止>/`（manifest + storyboard）并调用 `build_video.py` 渲染出
`output/<起>_<止>/回顾视频_<起>_<止>.mp4`。`--no-render` 只生成分镜，`--aspect 9:16` 出竖屏，
`--shots 3` 调每天镜头数，`--music-seed` / `--bpm` 调配乐。
加 `--mode full` 则不挑精华，而是把范围内所有时刻按时间顺序全量剪成长版视频。

成片之后可以导出可编辑工程物料：

```bash
python scripts/export_editable.py --date <D>
```

写出 `output/<D>/editable/`：`subtitles.srt`、`shotlist.json` + `shotlist.md`（时间线位置、源入出点、ref）、`timeline.edl`（CMX3600，可导入 Premiere / DaVinci 等）。

### 第 7 步：交付与隐私检查

- 告诉用户成片和日记的路径、时长、大小
- **不要**把 `data/ media/ preview/ build/ output/` 提交到 git，也不要在未经用户明确同意时上传/发布视频
- 提醒用户：分享前确认画面里没有不想公开的屏幕内容、聊天、人脸车牌
- 旁白文本会发送到 Microsoft edge-tts 在线合成；文本敏感时请改用本地 TTS：`--tts sapi`（Windows）或 `--tts piper`（离线）

## 常见问题

| 问题 | 处理 |
| --- | --- |
| `Looki CLI not found` | `npm install -g @looki-ai/cli`，或仓库根目录 `npm install`；也可用 `LOOKI_CLI_BIN` 指定路径 |
| `looki login` 等待授权 | 打开终端给出的 `https://web.looki.tech/oauth/device?user_code=...` 链接完成授权 |
| 某个时刻没有文件 | 该时刻可能只有文字/音频摘要，跳过即可 |
| 素材不够铺满场景 | `allocate()` 会报「素材总时长不足」，减少该场景文案或增加镜头 |
| 中文显示成方块 | 设 `LOOKI_FONT` / `LOOKI_FONT_BOLD`（字体文件）和 `LOOKI_FONT_FAMILY`（ASS 字体族名） |
| edge-tts 403 / 超时 | `pip install -U edge-tts`；仍失败时 Windows 会自动回退 SAPI（Microsoft Huihui） |
| 环境哪里没装好 | `python scripts/doctor.py` 会逐项检查并给出提示 |
| 只想快速出片 | `python scripts/pipeline.py --date <D>`（自动兜底分镜）；要竖屏加 `--aspect 9:16` |
| 没有 Looki 设备 | `python scripts/make_demo.py`（合成 demo）或 `python scripts/import_folder.py --dir <文件夹>` |
