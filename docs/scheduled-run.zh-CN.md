[English](scheduled-run.md) | [简体中文](scheduled-run.zh-CN.md)

# 定时每日运行

本指南设置 `looki-vlog-kit` 每晚自动处理当天数据，包括抓取数据、运行流水线并生成视频和日记。

## 设置定时任务前

先在仓库目录中手动运行以下命令，并确认可以成功完成：

```bash
python scripts/doctor.py
python scripts/pipeline.py --date <today>
```

将 `<today>` 替换为脚本接受格式的当天日期。流水线会抓取当天数据，并将视频和日记生成到 `output/<date>/`。

`looki login` 的凭据保存在 `~/.looki/`。如果 token 过期，请先重新运行 `looki login` 登录，再执行定时任务。

## Linux 和 macOS 使用 cron

先确保日志目录已存在：

```bash
mkdir -p /path/to/looki-vlog-kit/logs
```

运行 `crontab -e` 打开 crontab，添加以下内容即可每天 22:30 运行：

```cron
30 22 * * * cd /path/to/looki-vlog-kit && /usr/bin/python3 scripts/pipeline.py >> logs/pipeline.log 2>&1
```

请将 `/path/to/looki-vlog-kit` 和 `/usr/bin/python3` 替换为本机上的实际仓库路径和 Python 路径。

Cron 启动时的 `PATH` 很短。如果找不到 `ffmpeg` 或 `node`，请使用它们的绝对路径，或在 crontab 中设置 `PATH`，例如：

```cron
PATH=/usr/local/bin:/usr/bin:/bin
```

省略 `--date` 时，流水线默认处理今天的数据。

## Windows 使用任务计划程序

创建任务前先创建日志目录：

```powershell
New-Item -ItemType Directory -Force -Path C:\path\to\looki-vlog-kit\logs
```

在命令提示符或 PowerShell 中运行以下命令，设置每天 22:30 执行：

```text
schtasks /Create /TN "looki-vlog daily" /SC DAILY /ST 22:30 /TR "cmd /c cd /d C:\path\to\looki-vlog-kit && python scripts\pipeline.py >> logs\pipeline.log 2>&1"
```

请将示例路径替换为仓库的实际位置。`logs` 目录必须事先存在。若需要设置环境变量或指定 Python 可执行文件，也可以让任务计划程序调用 PowerShell 包装脚本。

## 注意事项

- 某天没有时刻数据时，`fetch_day` 会输出 `no moments found`。随后 pipeline 或 `auto_storyboard` 会报错并以非零退出码结束。可以在定时任务日志中查看错误。
- 重跑已处理过的日期时，会复用 `build/<date>/` 下的 TTS 缓存。
- 媒体文件会占用较多磁盘空间。`media/` 中每 100 个文件约占 0.5–1 GB。不再需要时可定期清理旧日期目录。
- 结果保存在 `output/<date>/`。
- 不要将 manifest 内容打印到定时任务日志中。`.gitignore` 已列出 `media/`、`data/` 和 `output/`。
