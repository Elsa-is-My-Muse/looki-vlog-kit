# looki-vlog-kit

把 Looki 穿戴设备记录的一天，自动剪成一条带旁白、字幕、配乐的「今日 Vlog」，再生成一篇 Markdown 日记。

一套给 AI 智能体（Claude Code / Codex / 其他 coding agent）用的工作流 + 一组在本机跑的 Python 脚本：数据从官方 Looki CLI 取，剪辑用 ffmpeg，旁白用 edge-tts，素材全程留在本地。

> Turn a day of Looki moments into a narrated daily vlog (1080p, subtitles, music) and a Markdown diary — locally, driven by an AI agent skill.

## 它做什么

- **取数**：`fetch_day.py` 通过官方 Looki CLI (`@looki-ai/cli`) 拉取某天的时刻、媒体文件、日记、每日总结，并在 10 分钟有效期内把原始图片/视频下载到 `media/<date>/`
- **选镜头**：`contact_sheet.py` 给每个时刻生成带编号的缩略图拼版，AI（或人）看图挑镜头
- **写分镜**：智能体按 [`skills/looki-daily-vlog/SKILL.md`](skills/looki-daily-vlog/SKILL.md) 阅读素材，写出 `data/<date>/storyboard.json`（场景、镜头、旁白文案）
- **出片**：`build_video.py` 用 ffmpeg 渲染 1920×1080 / 30fps 视频——图片 Ken Burns 推拉、镜头交叉淡化、片头片尾卡片、TTS 旁白、词级同步字幕（ASS 烧录）、numpy 合成的轻音乐
- **写日记**：`make_diary.py` 把时刻描述、音频摘要、Looki 日记和每日总结整理成 Markdown

## 工作流

```
Looki 设备 ──▶ 官方 Looki CLI / 开放平台 API
                     │  looki login (OAuth 设备码)
                     ▼
          scripts/fetch_day.py         ──▶ data/<date>/manifest.json + media/<date>/
                     ▼
          scripts/contact_sheet.py     ──▶ preview/<date>/m*.jpg + index.json
                     ▼
          AI 智能体读 SKILL.md 挑镜头写旁白 ──▶ data/<date>/storyboard.json
                     ▼
          scripts/build_video.py       ──▶ output/<date>/今日视频_<date>.mp4
          scripts/make_diary.py        ──▶ output/<date>/日记_<date>.md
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

# 2. Python 依赖
pip install -r requirements.txt

# 3. 拉取某一天的数据并下载媒体
python scripts/fetch_day.py --date 2026-01-01

# 4. 生成缩略图拼版
python scripts/contact_sheet.py --date 2026-01-01

# 5. 让智能体按 skills/looki-daily-vlog/SKILL.md 写分镜:
#    data/2026-01-01/storyboard.json（结构见 examples/storyboard.example.json）

# 6. 渲染视频 + 生成日记
python scripts/build_video.py --date 2026-01-01
python scripts/make_diary.py  --date 2026-01-01
```

产物：

- `output/<date>/今日视频_<date>.mp4`
- `output/<date>/日记_<date>.md`

## 作为 Claude Code / Codex 技能使用

把 `skills/looki-daily-vlog/` 整个目录复制到你的技能目录（例如 `~/.claude/skills/` 或仓库里的 `.claude/skills/`），然后对智能体说：

> 用 looki-daily-vlog 技能把今天 Looki 记录剪成今日 Vlog，并写一篇日记。

智能体会按 `SKILL.md` 的步骤跑脚本、看拼版、写 `storyboard.json`、渲染并抽帧自查。Codex 等没有技能目录的智能体，直接让它「读 `skills/looki-daily-vlog/SKILL.md` 并照做」即可。

## 目录结构

```
looki-vlog-kit/
├── scripts/
│   ├── looki_cli.py       Looki CLI 封装（定位可执行文件、--json、自动翻页）
│   ├── fetch_day.py       拉取某天数据 + 下载媒体 + 生成 manifest
│   ├── contact_sheet.py   生成带编号的缩略图拼版
│   ├── build_video.py     分镜 → 成片（TTS、字幕、卡片、转场、混音）
│   ├── make_bgm.py        numpy 合成背景音乐（无外部素材）
│   ├── make_diary.py      生成 Markdown 日记
│   └── fonts.py           跨平台中文字体查找
├── skills/looki-daily-vlog/SKILL.md   智能体工作流说明
├── examples/storyboard.example.json   分镜文件示例
├── docs/privacy.md        隐私与发布前检查
├── requirements.txt
└── LICENSE (MIT)
```

本地运行后会出现（已在 `.gitignore` 里，不要提交）：

```
data/<date>/      原始 JSON、manifest.json、storyboard.json
media/<date>/     下载的原始图片/视频
preview/<date>/   缩略图拼版
build/<date>/     TTS 音频、分镜段、场景、字幕、中间文件
output/<date>/    成片与日记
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
- 旁白文案会发送到 Microsoft edge-tts 在线合成；失败时 Windows 回退到本地 SAPI。文本敏感时请改用本地 TTS
- 分享视频前，请检查画面里的电脑屏幕、聊天窗口、人脸、车牌等；细节见 [docs/privacy.md](docs/privacy.md)

## 已知限制

- 视频输出固定 16:9 1080p；竖屏（抖音/小红书）版本自行改 `build_video.py` 里的 `W, H`
- 背景音乐是程序合成的极简氛围音，不是曲库
- 字幕位置固定在底部居中，长句会按标点/15 字自动断行
- 仅支持单日；跨天/周回顾可把多天的数据分别拉取后自行改写分镜

## 致谢

- [Looki 开放平台](https://platform.looki.tech/zh) 与其官方 CLI `@looki-ai/cli`
- `edge-tts`、`ffmpeg`、`Pillow`、`NumPy`

## License

[MIT](LICENSE)
