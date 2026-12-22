<div align="center">

# looki-vlog-kit

**把 Looki 穿戴设备记录的一天，自动剪成带旁白、字幕、配乐的今日 Vlog（16:9 / 9:16），顺手写好日记。**

数据从官方 Looki CLI 取，剪辑用 ffmpeg，旁白用 edge-tts，素材全程留在本地。<br>
一套给 Claude Code / Codex 等 AI 智能体用的工作流 + 一组能单独跑的本地脚本；没有智能体时也能一条命令出片。

[English](README.md) | [简体中文](README.zh-CN.md)

[![CI](https://github.com/Elsa-is-My-Muse/looki-vlog-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/Elsa-is-My-Muse/looki-vlog-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Claude Code skill](https://img.shields.io/badge/Claude%20Code-skill-d97757)](skills/looki-daily-vlog/SKILL.md)
[![Codex skill](https://img.shields.io/badge/Codex-skill-10a37f)](skills/looki-daily-vlog/SKILL.md)
[![GitHub stars](https://img.shields.io/github/stars/Elsa-is-My-Muse/looki-vlog-kit?style=social)](https://github.com/Elsa-is-My-Muse/looki-vlog-kit/stargazers)

[![demo](docs/demo.zh.gif)](docs/demo.zh.mp4)

<sub>👆 合成 Demo（虚构插画素材，`python scripts/make_demo.py --lang zh` 生成，42 秒；英文版见 <a href="README.md">README.md</a>）· <a href="docs/demo.zh.mp4">看带旁白的完整 MP4</a></sub>

</div>

## 适合谁

- **戴 Looki（L1 等）的人**：每天攒下一堆时刻和视频，想一条命令变成能回看的「今日回顾」，再配一篇 Markdown 日记
- **玩 AI Agent 的人**：想看看 Claude Code / Codex 这类智能体如何接手「看素材 → 挑镜头 → 写旁白 → 渲染 → 自查」的完整剪辑工作流
- **在意隐私的人**：不想把一天的生活视频传到任何云剪辑服务——除了旁白 TTS，全部处理都在本机

## 30 秒先看效果（不需要 Looki 设备）

只需要 Python ≥ 3.10 和 `ffmpeg`（在 PATH 里）。脚本会画几张虚构插画、造一份 demo 分镜、真实跑完整条渲染管线：

```bash
git clone https://github.com/Elsa-is-My-Muse/looki-vlog-kit.git
cd looki-vlog-kit
pip install -r requirements.txt
python scripts/make_demo.py --lang zh   # 默认英文；中文旁白加 --lang zh
# -> output/2026-01-01/今日视频_2026-01-01.mp4   （同时刷新 docs/demo.gif 与 docs/demo.mp4）
```

## 接入真实的 Looki 数据

前置：Node.js ≥ 18、Python ≥ 3.10、`ffmpeg` + `ffprobe`、一个 Looki 账号。

```bash
# 1. 官方 Looki CLI：安装并登录（浏览器打开终端给出的链接完成设备码授权）
npm install -g @looki-ai/cli        # 或者仓库内：npm install
looki config set base_url "https://open.looki.tech/"
looki login

# 2. Python 依赖 + 环境自检
pip install -r requirements.txt
python scripts/doctor.py

# 3a. 一键流水线（没有 storyboard.json 时自动生成兜底分镜）
python scripts/pipeline.py --date 2026-01-01

# 3b. 或者分步跑，让智能体写分镜：
python scripts/fetch_day.py --date 2026-01-01
python scripts/contact_sheet.py --date 2026-01-01
python scripts/analyze_media.py --date 2026-01-01
#    让智能体按 skills/looki-daily-vlog/SKILL.md 写 data/2026-01-01/storyboard.json
python scripts/build_video.py --date 2026-01-01
python scripts/make_diary.py  --date 2026-01-01
```

产物：

- `output/<date>/今日视频_<date>.mp4`（竖屏加 `--aspect 9:16` → `今日视频竖版_<date>.mp4`）
- `output/<date>/日记_<date>.md`

## 作为 Agent Skill 安装

```bash
npx skills add Elsa-is-My-Muse/looki-vlog-kit --skill looki-daily-vlog
```

或者把 `skills/looki-daily-vlog/` 复制到你的技能目录（例如 `~/.claude/skills/`）。装好后对智能体说：

> 用 looki-daily-vlog 技能把今天 Looki 记录剪成今日 Vlog，并写一篇日记。

Codex 等没有技能目录的智能体，直接说「读 `skills/looki-daily-vlog/SKILL.md` 并照做」即可。SKILL.md 里包含完整步骤、分镜格式、挑镜头原则、旁白文案规范、抽帧自查和隐私检查。

## 它做什么

- **取数**：`fetch_day.py` 通过官方 Looki CLI (`@looki-ai/cli`) 拉取某天的时刻、媒体文件、日记、每日总结，并在 10 分钟有效期内把原始图片/视频下载到 `media/<date>/`
- **选镜头**：`contact_sheet.py` 生成带编号的缩略图拼版；`analyze_media.py` 在本地给每个文件打分——清晰度（拉普拉斯方差）、亮度、过暗/过曝、视频晃动/静止、dHash 近似重复分组，输出 `data/<date>/analysis.json`
- **写分镜**：智能体按 [`SKILL.md`](skills/looki-daily-vlog/SKILL.md) 看拼版、挑镜头、写旁白，产出 `data/<date>/storyboard.json`。没有智能体时 `auto_storyboard.py` 根据分析分自动挑镜头、用时刻描述生成旁白兜底
- **出片**：`build_video.py` 用 ffmpeg 渲染 1080p / 30fps 视频（`--aspect 9:16` 出竖屏）——图片逐帧 lanczos Ken Burns、镜头交叉淡化、片头片尾卡片、TTS 旁白、词级同步字幕（ASS 烧录）、numpy 合成的轻音乐
- **写日记**：`make_diary.py` 把时刻描述、音频摘要、Looki 日记和每日总结整理成 Markdown；`make_digest.py` 把多天合并成周记/月记；`make_recap.py` 把多天的精华镜头剪成周 / 月回顾视频
- **检查与编排**：`doctor.py` 环境自检；`pipeline.py` 一键跑完全流程
- **更多**：`export_editable.py` 在成片后导出 SRT 字幕、镜头清单（JSON/Markdown）和 CMX3600 EDL；`transcribe.py` 可选用本地 Whisper 转写视频对白（分镜 item 的 `"quote"` 引用卡）；`import_folder.py` 把任意本地照片/视频文件夹导入成 manifest（不需要 Looki 设备）；还有配乐风格（`ambient` / `piano` / `lofi`）、字幕样式 `subtitle`、卡片主题、竖屏专属镜头 `items_916`、虚化留白 `--fit blur`、离线 TTS（`--tts piper` / `sapi`）

## 工作流

```
Looki 设备 ──▶ 官方 Looki CLI / 开放平台 API
                     │  looki login (OAuth 设备码)
                     ▼
          scripts/fetch_day.py         ──▶ data/<date>/manifest.json + media/<date>/
                     ▼
          scripts/contact_sheet.py     ──▶ preview/<date>/m*.jpg + index.json
          scripts/analyze_media.py     ──▶ data/<date>/analysis.json（质量分/问题标签/重复组）
                     ▼
   ┌─ AI 智能体读 SKILL.md 挑镜头写旁白 ──▶ data/<date>/storyboard.json
   └─ 或 scripts/auto_storyboard.py 自动兜底分镜 ──▶ 同一份 storyboard.json
                     ▼
          scripts/build_video.py       ──▶ output/<date>/今日视频_<date>.mp4（或 今日视频竖版_<date>.mp4）
          scripts/make_diary.py        ──▶ output/<date>/日记_<date>.md
          scripts/make_digest.py       ──▶ output/digest/<from>_<to>.md
          scripts/make_recap.py        ──▶ output/<from>_<to>/回顾视频_<from>_<to>.mp4（周/月回顾）
```

## 更多用法

```bash
# 竖屏 9:16（抖音/小红书/视频号）；与横屏共用分镜和 TTS 缓存
python scripts/build_video.py --date 2026-01-01 --aspect 9:16

# 只改了旁白文案：复用已渲染镜头，只重做字幕/配音/混音（约 1 分钟）
python scripts/build_video.py --date 2026-01-01 --reuse-scenes

# 用自动分镜覆盖已有的 storyboard.json
python scripts/auto_storyboard.py --date 2026-01-01 --force --max-scenes 8

# 跨天文字回顾（周记 / 月记）
python scripts/make_digest.py --from-date 2026-01-01 --to-date 2026-01-07 --title 周记

# 周 / 月回顾视频：每天挑一个最高分时刻 + 最多 2 个镜头 → 回顾片（需先拉取那些天的数据）
python scripts/make_recap.py --from-date 2026-01-01 --to-date 2026-01-07 --title 周回顾 --theme cool

# 竖屏不想硬裁：虚化背景 + 完整画面
python scripts/build_video.py --date 2026-01-01 --aspect 9:16 --fit blur

# 离线旁白：Piper（pip install piper-tts，指定语音模型 .onnx）
python scripts/build_video.py --date 2026-01-01 --tts piper --piper-model /path/to/voice.onnx

# 多天按时间顺序全量剪成长版（不是挑精华）
python scripts/make_recap.py --from-date 2026-01-01 --to-date 2026-01-07 --mode full

# 成片后导出可编辑物料（SRT + 镜头清单 + EDL）
python scripts/export_editable.py --date 2026-01-01

# 可选：本地 Whisper 对白转写 -> data/<date>/dialogue.json（需 pip install faster-whisper）
python scripts/transcribe.py --date 2026-01-01 --limit 40

# 不用 Looki：任意本地照片/视频文件夹
python scripts/import_folder.py --dir ~/Pictures/2026-01-01 --date 2026-01-01

# 单元测试
python -m unittest discover -s tests -v
```

`analysis.json` 里每个文件有 `score`（0–1）、`flags`（`dark` / `overexposed` / `blurry` / `shaky` / `static` / `duplicate`）、`dup_group`、`sharpness`、`brightness`、`motion` 等字段，自动分镜和智能体挑镜头都用它。

## 支持矩阵

| 平台 | 状态 | 说明 |
| --- | --- | --- |
| Windows 10/11 | ✅ 端到端验证 | 作者本机实测；edge-tts 失败时有离线 SAPI 兜底；中文字体自动找微软雅黑 |
| Linux (Ubuntu) | ✅ 单元测试 CI · ⚠️ 端到端未手工验证 | CI 里跑测试；渲染需要 ffmpeg（含 libass、xfade）和中文字体（如 fonts-noto-cjk），无 SAPI 兜底 |
| macOS | ⚠️ 理论支持，未经端到端验证 | 字体查找包含 PingFang；需要能联网用 edge-tts |

## 目录结构

```
looki-vlog-kit/
├── scripts/
│   ├── looki_cli.py        Looki CLI 封装（定位可执行文件、--json、自动翻页）
│   ├── fetch_day.py        拉取某天数据 + 下载媒体 + 生成 manifest
│   ├── contact_sheet.py    生成带编号的缩略图拼版
│   ├── analyze_media.py    素材质量分析（清晰度/亮度/晃动/重复检测/评分）
│   ├── auto_storyboard.py  无 AI 兜底自动分镜
│   ├── build_video.py      分镜 → 成片（TTS、字幕、卡片、转场、混音；16:9 / 9:16）
│   ├── make_bgm.py         numpy 合成背景音乐（无外部素材）
│   ├── make_diary.py       生成 Markdown 日记
│   ├── make_digest.py      跨天周记 / 月记
│   ├── make_recap.py       跨天回顾视频（--mode highlights 精华 / full 全量）
│   ├── export_editable.py  导出 SRT / 镜头清单 / EDL
│   ├── transcribe.py       可选：本地 Whisper 对白转写（引用卡素材）
│   ├── import_folder.py    把任意本地照片/视频文件夹导入成 manifest
│   ├── make_demo.py        合成 demo 素材 + 渲染 + 导出 GIF/MP4
│   ├── pipeline.py         一键流水线
│   ├── doctor.py           环境自检
│   └── fonts.py            跨平台中文字体查找
├── skills/looki-daily-vlog/SKILL.md   智能体工作流说明
├── examples/
│   ├── storyboard.example.json        分镜文件示例
│   └── demo/assets/                   合成 demo 插画（PIL 画的，可重新生成）
├── docs/
│   ├── demo.gif / demo.mp4            合成 demo 成片
│   ├── privacy.md                     隐私与发布前检查
│   └── roadmap.md                     路线图
├── tests/                  单元测试（不联网、不依赖真实数据）
├── .github/                CI、issue 模板、PR 模板
├── CHANGELOG.md / CONTRIBUTING.md / README.md（英文）
├── requirements.txt
└── LICENSE (MIT)
```

本地运行后会出现（已在 `.gitignore` 里，不要提交）：

```
data/<date>/      原始 JSON、manifest.json、analysis.json、storyboard.json
media/<date>/     下载的原始图片/视频
preview/<date>/   缩略图拼版
build/<date>/     TTS 音频、分镜段、场景、字幕、中间文件（竖屏在 build/<date>_9x16/）
output/<date>/    成片与日记
output/digest/    周记 / 月记
```

## 分镜文件 `storyboard.json`

- `title_card` / `outro_card`：片头片尾卡片。`bg` 是任意 `mNN-NN` 镜头；文本支持 `{moments} {files} {videos} {images} {t_start} {t_end} {span} {days} {date}` 占位符，由脚本按 `manifest.json` 自动填
- `scenes[]`：
  - `type: "title" | "outro"`：卡片场景，`text` 为口播，`lead/tail/min` 控制时长
  - `type: "media"`：`items` 是镜头列表，`ref` 指向 `preview/<date>/index.json` 的键；图片可加 `kb`（`in`/`out`/`pan_r`/`pan_l`）；镜头可加 `w` 调时长权重；`label` 是左上角角标
- `voice` / `rate`：edge-tts 音色与语速（默认 `zh-CN-XiaoxiaoNeural`, `+6%`）
- `theme`：`warm`（默认暖金）/ `cool` / `mint` / `rose` / `mono`，切换卡片强调色与角标文字色
- `music`：`{"style": "ambient" | "piano" | "lofi", "seed": 7, "bpm": 72, "brightness": 0.6}`（都可省略），控制配乐风格、随机变化、速度与明亮度
- `subtitle`：`{"size": 1.0, "color": "#FFFFFF", "outline": 3.4, "margin_v": 72, "box": false, "show_label": true}`（都可省略）——`box: true` 底框字幕，`show_label: false` 隐藏左上角角标
- media 场景可选 `"items_916"`：`--aspect 9:16` 时使用的另一套镜头；item 可选 `"quote": "..."`：该镜头期间的引用卡文字
- `output_prefix`：输出文件名前缀（默认「今日视频」；回顾视频用「回顾视频」）

场景时长由该场景旁白长度自动决定；视频镜头不够长会轻微慢放，图片自动做 Ken Burns 推拉。

## 可调环境变量

| 变量 | 作用 |
| --- | --- |
| `LOOKI_CLI_BIN` | 指定 Looki CLI 路径（可执行文件或 `index.js`） |
| `LOOKI_FONT` / `LOOKI_FONT_BOLD` | 文档卡片用的中文字体文件 |
| `LOOKI_FONT_FAMILY` | ASS 字幕用的字体族名（默认按字体文件自动推断） |

## FAQ

**没有 Looki 设备或账号，能用吗？**
能看效果但不能处理真实数据。`python scripts/make_demo.py` 会用合成素材跑完整管线；真实素材需要 Looki 账号并通过官方 CLI 登录。

**需要申请 API Key 吗？**
不需要。用的是官方 CLI 的 OAuth 设备码登录，凭据由 CLI 自己保存在 `~/.looki/`，脚本不读取也不落盘任何 key。

**我的视频会被上传吗？**
不会。联网只有两处：从 Looki 官方接口拉数据、把旁白文本发给 Microsoft edge-tts 合成语音（Windows 上失败时回退到本地 SAPI）。素材分析、分镜兜底、渲染、配乐、日记全部在本机完成。

**支持哪些智能体？**
凡能读 `SKILL.md` 并执行命令的都可以：Claude Code、Codex 等。没有智能体也能用 `pipeline.py` 的兜底模式。

**支持竖屏吗？**
支持，`build_video.py --aspect 9:16` 输出 1080×1920。

**为什么不用 WebUI？**
这个项目刻意保持「本地脚本 + 智能体工作流」，不想引入常驻服务。见 [ROADMAP](docs/roadmap.md)。

## 隐私与安全

- 所有个人数据只写入本地 `data/ media/ preview/ build/ output/`，这些目录已在 `.gitignore` 中
- 分享视频前，请检查画面里的电脑屏幕、聊天窗口、人脸、车牌等；细节见 [docs/privacy.md](docs/privacy.md)
- 仓库里的 demo 和测试夹具全部是合成/虚构内容，不含任何真实用户素材

## 已知限制

- 视频输出支持 16:9（1920×1080）和 9:16（1080×1920）两种固定画幅
- 背景音乐是程序合成的极简氛围音，不是曲库
- 字幕位置固定在底部居中，长句会按标点/15 字自动断行
- 视频原声默认静音，只保留 TTS 旁白 + 合成配乐；`audio_summary` 只用于写文案
- `make_digest.py` 只汇总文字；跨天视频由 `make_recap.py` 生成（`--mode highlights` 每天挑精华，`--mode full` 按时间顺序全量剪）
- 对白转写需要可选依赖 `faster-whisper`（首次运行下载模型）；Piper TTS 需要自备语音模型 `.onnx`

## 致谢

- [Looki 开放平台](https://platform.looki.tech/zh) 与其官方 CLI `@looki-ai/cli`
- `edge-tts`、`ffmpeg`、`Pillow`、`NumPy`

## License

[MIT](LICENSE)
