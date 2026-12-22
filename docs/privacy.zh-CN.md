[English](privacy.md) | [简体中文](privacy.zh-CN.md)

# 隐私与发布前检查

Looki 记录的是一整天的一手生活数据：画面、声音、屏幕、对话、位置。用这套工具时，把这些默认当成敏感数据。

## 数据都去了哪

| 数据 | 位置 | 说明 |
| --- | --- | --- |
| Looki 登录凭据 | `~/.looki/`（由官方 CLI 管理） | 脚本不读取，不写入仓库 |
| 原始 JSON | `data/<date>/` | 时刻描述、音频摘要、日记等 |
| 原始媒体 | `media/<date>/` | 下载的图片/视频（预签名 URL 10 分钟过期） |
| 缩略图拼版 | `preview/<date>/` | 由本地 ffmpeg/Pillow 生成 |
| 中间产物 | `build/<date>/` | TTS 音频、分段、字幕等 |
| 成片与日记 | `output/<date>/` | 分享前请先过一遍下面的检查 |

`.gitignore` 已经忽略以上全部目录。**不要**用 `git add -f` 把它们提交进公开仓库。

## 会联网的环节

- 拉数据：你的本机 ↔ `open.looki.tech` / `*.looki.tech` 媒体地址（官方接口）
- TTS 旁白：旁白文案发送到 Microsoft edge-tts 服务合语音频。文案里如果写了姓名、公司、客户等，就等于发给了第三方；此时请改用本地 TTS，或把文案写得含糊一些
- 其余（素材质量分析 `analyze_media.py`、自动分镜 `auto_storyboard.py`、抽帧、渲染、配乐合成、写日记/周记）全部在本机完成，不调用任何外部视觉模型

## 公开分享成片前的检查清单

- [ ] 屏幕内容：代码、终端、聊天窗口、邮件、会议纪要、密码/账号
- [ ] 人脸与声音：同事、路人是否愿意出镜；旁白和字幕有没有提到真实姓名
- [ ] 位置：角标、标题卡片里的城市/园区名，画面里的门牌、工卡、车牌
- [ ] 音频：视频镜头原声默认静音；`audio_summary` 只用于写文案，不会直接进成片
- [ ] 日记 Markdown 里有没有不想公开的段落

## 关于仓库本身

向公开仓库贡献代码或示例时：

- 示例分镜用虚构的日期、地点、旁白（参考 `examples/storyboard.example.json`）
- 不要放真实截图、真实 `manifest.json`、真实 TTS 音频
- 不要在 commit 里带个人邮箱，可用 GitHub 的 noreply 邮箱
- 报 issue 时贴 JSON 片段前，先删掉 `location`、`audio_summary`、媒体 URL
