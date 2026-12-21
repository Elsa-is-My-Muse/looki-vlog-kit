# looki-vlog-kit

把 Looki 穿戴设备记录的一天，自动剪成一条带旁白、字幕、配乐的「今日 Vlog」，再生成一篇 Markdown 日记。

一套给 AI 智能体（Claude Code / Codex / 其他 coding agent）用的工作流 + 一组在本机跑的 Python 脚本：数据从官方 Looki CLI 取，剪辑用 ffmpeg，旁白用 edge-tts，素材全程留在本地。没有智能体也能跑：素材分析 + 自动分镜兜底，一条命令出片。

> Turn a day of Looki moments into a narrated daily vlog (16:9 or 9:16, subtitles, music) and a Markdown diary — locally, driven by an AI agent skill. See [README.en.md](README.en.md).

## 它做什么

- **取数**：`fetch_day.py` 通过官方 Looki CLI (`@looki-ai/cli`) 拉取某天的时刻、媒体文件、日记、每日总结，并在 10 分钟有效期内把原始图片/视频下载到 `media/<date>/`
- **选镜头**：`contact_sheet.py` 给每个时刻生成带编号的缩略图拼版；`analyze_media.py` 在本地给每个文件打分——清晰度（拉普拉斯方差）、亮度、过暗/过曝、视频晃动/静止、dHash 近似重复分组，输出 `data/<date>/analysis.json`
- **写分镜**：智能体按 [`skills/looki-daily-vlog/SKILL.md`](skills/looki-daily-vlog/SKILL.md) 看拼版、挑镜头、写旁白，产出 `data/<date>/storyboard.json`。没有智能体时 `auto_storyboard.py` 根据分析分自动挑镜头，用时刻描述生成旁白兜底
- **出片**：`build_video.py` 用 ffmpeg 渲染 1920×1080 / 30fps 视频（`--aspect 9:16` 出竖屏 1080×1920）——图片 Ken Burns 推拉、镜头交叉淡化、片头片尾卡片、TTS 旁白、词级同步字幕（ASS 烧录）、numpy 合成的轻音乐
- **写日记**：`make_diary.py` 把时刻描述、音频摘要、Looki 日记和每日总结整理成 Markdown；`make_digest.py` 把多天合并成周记/月记
- **检查与编排**：`doctor.py` 环境自检；`pipeline.py` 一键跑完全流程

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
```

## 快速开始

前置：Node.js ≥ 18、Python ≥ 3.10、`ffmpeg` 和 `ffprobe` 在 PATH 里。

```bash
git clone https://github.com/Elsa-is-My-Muse/looki-vlog-kit.git
cd looki-vlog-kit

# 1. Looki CLI（全局装或装到仓库本地都行）
npm install -g @looki-ai/cli        # 或者: npm install
looki config set base_url "https://open.looki.tech/"
looki login                          # 浏览器打开终端给出的链接完成授权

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
#    （结构见 examples/storyboard.example.json）
python scripts/build_video.py --date 2026-01-01
python scripts/make_diary.py  --date 2026-01-01
```

产物：

- `output/<date>/今日视频_<date>.mp4`（竖屏则是 `今日视频竖版_<date>.mp4`）
- `output/<date>/日记_<date>.md`

## 更多用法

```bash
# 竖屏 9:16（抖音/小红书/视频号）；与横屏共用分镜和 TTS 缓存
python scripts/build_video.py --date 2026-01-01 --aspect 9:16

# 只改了旁白文案：复用已渲染镜头，只重做字幕/配音/混音（约 1 分钟）
python scripts/build_video.py --date 2026-01-01 --reuse-scenes

# 用自动分镜覆盖已有的 storyboard.json
python scripts/auto_storyboard.py --date 2026-01-01 --force --max-scenes 8

# 跨天回顾（周记 / 月记）
python scripts/make_digest.py --from-date 2026-01-01 --to-date 2026-01-07 --title 周记
python scripts/make_digest.py --from-date 2026-01-01 --to-date 2026-01-31 --title 月记

# 单元测试
python -m unittest discover -s tests -v
```

`analysis.json` 里每个文件有 `score`（0–1）、`flags`（`dark` / `overexposed` / `blurry` / `shaky` / `static` / `duplicate`）、`dup_group`、`sharpness`、`brightness`、`motion` 等字段，自动分镜和智能体挑镜头都用它。

## 作为 Claude Code / Codex 技能使用

把 `skills/looki-daily-vlog/` 整个目录复制到你的技能目录（例如 `~/.claude/skills/` 或仓库里的 `.claude/skills/`），然后对智能体说：

> 用 looki-daily-vlog 技能把今天 Looki 记录剪成今日 Vlog，并写一篇日记。

智能体会按 `SKILL.md` 的步骤跑脚本、看拼版、写 `storyboard.json`、渲染并抽帧自查。Codex 等没有技能目录的智能体，直接让它「读 `skills/looki-daily-vlog/SKILL.md` 并照做」即可。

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
│   ├── pipeline.py         一键流水线
│   ├── doctor.py           环境自检
│   └── fonts.py            跨平台中文字体查找
├── skills/looki-daily-vlog/SKILL.md   智能体工作流说明
├── examples/storyboard.example.json   分镜文件示例
├── docs/privacy.md         隐私与发布前检查
├── tests/                  单元测试（不联网、不依赖真实数据）
├── .github/workflows/ci.yml  CI：Ubuntu / Windows × Python 3.11 / 3.13
├── CHANGELOG.md / CONTRIBUTING.md / README.en.md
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

- `title_card` / `outro_card`：片头片尾卡片。`bg` 是任意 `mNN-NN` 镜头；文本支持 `{moments} {files} {videos} {images} {t_start} {t_end} {span} {date}` 占位符，由脚本按 `manifest.json` 自动填
- `scenes[]`：
  - `type: "title" | "outro"`：卡片场景，`text` 为口播，`lead/tail/min` 控制时长
  - `type: "media"`：`items` 是镜头列表，`ref` 指向 `preview/<date>/index.json` 的键；图片可加 `kb`（`in`/`out`/`pan_r`/`pan_l`）；镜头可加 `w` 调时长权重；`label` 是左上角角标
- `voice` / `rate`：edge-tts 音色与语速（默认 `zh-CN-XiaoxiaoNeural`, `+6%`）

场景时长由该场景旁白长度自动决定；视频镜头不够长会轻微慢放，图片自动做 Ken Burns 推拉。

## 可调环境变量

| 变量 | 作用 |
| --- | --- |
| `LOOKI_CLI_BIN` | 指定 Looki CLI 路径（可执行文件或 `index.js`） |
| `LOOKI_FONT` / `LOOKI_FONT_BOLD` | 文档卡片用的中文字体文件 |
| `LOOKI_FONT_FAMILY` | ASS 字幕用的字体族名（默认按字体文件自动推断） |

## 隐私与安全

- 所有个人数据只写入本地 `data/ media/ preview/ build/ output/`，这些目录已在 `.gitignore` 中
- Looki 登录凭据由官方 CLI 保存在 `~/.looki/`；脚本不读取也不落盘任何 API key
- `analyze_media.py`、`contact_sheet.py`、`make_bgm.py`、`make_diary.py`、`make_digest.py` 完全离线；不调用任何外部视觉模型
- 旁白文案会发送到 Microsoft edge-tts 在线合成；失败时 Windows 回退到本地 SAPI。文本敏感时请改用本地 TTS
- 分享视频前，请检查画面里的电脑屏幕、聊天窗口、人脸、车牌等；细节见 [docs/privacy.md](docs/privacy.md)

## 已知限制

- 视频输出支持 16:9（1920×1080）和 9:16（1080×1920）两种固定画幅；其他比例需改 `build_video.py` 里的尺寸
- 背景音乐是程序合成的极简氛围音，不是曲库
- 字幕位置固定在底部居中，长句会按标点/15 字自动断行
- `make_digest.py` 只汇总文字，跨天视频（周回顾/月回顾）还没做
- 视频原声默认静音，只保留 TTS 旁白 + 合成配乐；`audio_summary` 只用于写文案

## 致谢

- [Looki 开放平台](https://platform.looki.tech/zh) 与其官方 CLI `@looki-ai/cli`
- `edge-tts`、`ffmpeg`、`Pillow`、`NumPy`

## License

[MIT](LICENSE)
