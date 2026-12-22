# Changelog

## v0.5.0

### 新增

- **对白转写（可选）**：`scripts/transcribe.py` —— 本地 Whisper（`faster-whisper`，可选依赖）转写当天视频片段 → `data/<date>/dialogue.json`；分镜 item 可写 `"quote": "..."`，渲染时显示为强调色引用卡
- **可编辑工程导出**：`scripts/export_editable.py` —— 成片后导出 `output/<date>/editable/`：`subtitles.srt`、`shotlist.json` / `shotlist.md`、`timeline.edl`（CMX3600）
- **非 Looki 素材源**：`scripts/import_folder.py --dir <文件夹> --date <日期>` —— 任意本地照片/视频文件夹 → manifest + preview index，之后照常分析/分镜/渲染/写日记
- **字幕样式可配置**：`storyboard.json` 的 `"subtitle"`：`size` / `color` / `outline` / `margin_v` / `box`（底框字幕）/ `show_label`（隐藏角标）
- **竖屏专属镜头**：media 场景可选 `"items_916"`，`--aspect 9:16` 时优先使用
- **虚化留白**：`--fit blur` —— 素材比例不符时用虚化背景 + 完整画面，而不是裁切铺满
- **配乐风格**：`music.style`: `ambient`（默认）/ `piano` / `lofi`（`make_bgm.py --style`）
- **本地 TTS 后端**：`--tts auto|edge|sapi|piper`（`--piper-model voice.onnx` 或 `LOOKI_PIPER_MODEL`）—— Piper 离线合成
- **多日全量时间线**：`make_recap.py --mode full`（范围内所有时刻按时间顺序全量剪，长版 vlog）
- **英文 demo**：`make_demo.py --lang en`（默认，`docs/demo.gif|mp4`）/ `--lang zh`（`docs/demo.zh.gif|mp4`）
- 文档：`docs/privacy`、`docs/roadmap`、`CONTRIBUTING` 双语；新增 `docs/scheduled-run(.zh-CN).md`（cron / Windows 任务计划程序）；`skills/looki-daily-vlog/SKILL.md` 改为英文默认，中文版 `SKILL.zh-CN.md`

## v0.4.2

### 文档

- 仓库改为英文优先：`README.md` 现在为英文版（首次进入 GitHub 仓库页面默认显示英文），中文版移至 `README.zh-CN.md`；两版顶部都有语言切换链接

## v0.4.1

### 修复

- `make_bgm.py` 在 `--help` 输出中文参数说明时，Windows 非 UTF-8 控制台报 `UnicodeEncodeError`（补齐 `sys.stdout.reconfigure(encoding="utf-8")`，Windows CI 恢复全绿）

## v0.4.0

### 新增

- **周 / 月回顾视频**：`scripts/make_recap.py` —— 从一段日期范围里每天挑出最高分时刻与镜头，合成回顾分镜并渲染成片（`output/<from>_<to>/回顾视频_<from>_<to>.mp4`）；支持 `--title`、`--theme`、`--music-seed`、`--bpm`、`--aspect 9:16`、`--no-render`
- **卡片主题**：`storyboard.json` 的 `"theme"` 可选 `warm`（默认暖金）/ `cool` / `mint` / `rose` / `mono`，换掉卡片强调色、数字颜色和角标文字色
- **配乐可配置**：`make_bgm.py` 新增 `--seed`、`--bpm`、`--brightness`；`storyboard.json` 可用 `"music": {"seed": 7, "bpm": 72, "brightness": 0.6}` 传入（不同种子生成不同的和弦走向与分解和弦变化）
- `{days}` 占位符：卡片文本可用记录覆盖的天数
- `output_prefix`：分镜可自定义输出文件名前缀（回顾视频用「回顾视频」）
- SKILL.md 增加英文旁白规范（英文 TTS 音色、字数与字幕行宽建议）
- 修复 `make_bgm.py` 在极少数随机种子下首音起点为负导致的崩溃

## v0.3.0

### 新增

- **合成 Demo**：`scripts/make_demo.py` —— 用 PIL 画虚构插画 → 构造 demo manifest/分镜 → 跑完整管线 → 导出 `docs/demo.gif`（3.4 MB）与 `docs/demo.mp4`。不接 Looki 设备也能 30 秒看到成片效果；README 首屏展示
- **README 重构**：首屏定位 + badges + 演示；「30 秒先看效果（无需设备）」「接入真实 Looki 数据」「作为 Agent Skill 安装」三条路径；支持矩阵与 FAQ；`README.en.md` 同步到同等完整度
- 验证 `npx skills add Elsa-is-My-Muse/looki-vlog-kit --skill looki-daily-vlog` 可从本仓库直接发现并安装技能
- `.github/`：bug / feature issue 模板、PR 模板；`docs/roadmap.md`

## v0.2.1

### 画质

- 图片 Ken Burns 不再用 ffmpeg `zoompan`（其内部缩放偏软）：改为逐帧 `scale`（lanczos, `eval=frame`）+ 逐帧 `crop` 窗口。同一帧清晰度实测 469 → 556（理论参考值 552）
- 减少多代重编码损失：分镜段与场景合成 `-preset fast -crf 14`（原 veryfast/18），最终压制 `-preset slow -crf 17`（原 medium/19）

## v0.2.0

### 新增

- `scripts/pipeline.py` —— 一键流水线：拉取 → 缩略图 → 素材分析 → 分镜 → 视频 → 日记
- `scripts/analyze_media.py` —— 本地素材质量分析（清晰度、亮度、过暗/过曝、视频晃动/静止、近似重复分组、综合评分），输出 `data/<date>/analysis.json`
- `scripts/auto_storyboard.py` —— 没有 AI 时的兜底自动分镜：按分析分挑镜头，旁白取自时刻描述/音频摘要
- `scripts/make_digest.py` —— 跨天汇总（周记/月记），合并多天 manifest 输出 Markdown
- `scripts/doctor.py` —— 环境自检（Python、依赖、ffmpeg 滤镜、Node、Looki CLI 与登录状态、字体）
- `build_video.py --aspect 9:16` —— 竖屏 1080×1920 输出（竖屏卡片布局、独立 build 目录、与横屏共享 TTS 缓存）
- `build_video.py --reuse-scenes` —— 只重做字幕/音频/混音，复用已渲染的镜头
- 字幕断行优化：短半句不单独成行，句中保留逗号/顿号
- `tests/` 单元测试与 GitHub Actions CI（Ubuntu / Windows × Python 3.11 / 3.13）
- `README.en.md`、`CONTRIBUTING.md`、`CHANGELOG.md`

### 修复

- 片尾统计数字在长文本时互相重叠（按列宽自动缩放字号）
- 片头/片尾旁白字幕与卡片页脚重叠（新增 `NarrationCard` 样式）
- 空 manifest 时脚本崩溃（给出明确报错）
- `make_bgm.py` 输出目录不存在时失败
- SKILL.md 抽帧示例缺 `mkdir -p build/check`

## v0.1.0

首次发布。

- `fetch_day.py`：通过官方 Looki CLI 拉取某天时刻/文件/日记/总结并下载原始媒体，生成 `manifest.json`
- `contact_sheet.py`：带编号的缩略图拼版，供 AI 或人挑镜头
- `build_video.py`：分镜 → 1080p 成片（Ken Burns、交叉淡化、TTS 旁白、词级 ASS 字幕、片头片尾卡片、混音）
- `make_bgm.py`：numpy 合成的背景音乐
- `make_diary.py`：每日 Markdown 日记
- `skills/looki-daily-vlog/SKILL.md`：给 Claude Code / Codex 等智能体的工作流
- `docs/privacy.md`：隐私与分享前检查
