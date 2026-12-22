[**English**](scheduled-run.md) | [简体中文](scheduled-run.zh-CN.md)

# Schedule a Daily Run

This guide runs `looki-vlog-kit` every evening to fetch that day's data, run the pipeline, and create a video and diary.

## Before scheduling

Run these commands manually from the repository directory and confirm they complete successfully:

```bash
python scripts/doctor.py
python scripts/pipeline.py --date <today>
```

Replace `<today>` with today's date in the format accepted by the script. The pipeline fetches the day's data and creates the video and diary under `output/<date>/`.

`looki login` credentials are stored under `~/.looki/`. If the token expires, sign in again with `looki login` before the scheduled run.

## Linux and macOS with cron

Make sure the log directory exists first:

```bash
mkdir -p /path/to/looki-vlog-kit/logs
```

Open your crontab with `crontab -e` and add this line to run every day at 22:30:

```cron
30 22 * * * cd /path/to/looki-vlog-kit && /usr/bin/python3 scripts/pipeline.py >> logs/pipeline.log 2>&1
```

Replace `/path/to/looki-vlog-kit` and `/usr/bin/python3` with the actual repository and Python paths on your machine.

Cron starts with a short `PATH`. If it cannot find `ffmpeg` or `node`, use their absolute paths or define `PATH` in the crontab, for example:

```cron
PATH=/usr/local/bin:/usr/bin:/bin
```

When `--date` is omitted, the pipeline defaults to today.

## Windows with Task Scheduler

Create the log directory before adding the task:

```powershell
New-Item -ItemType Directory -Force -Path C:\path\to\looki-vlog-kit\logs
```

Run this command in Command Prompt or PowerShell to schedule a daily run at 22:30:

```text
schtasks /Create /TN "looki-vlog daily" /SC DAILY /ST 22:30 /TR "cmd /c cd /d C:\path\to\looki-vlog-kit && python scripts\pipeline.py >> logs\pipeline.log 2>&1"
```

Replace the example path with the repository's actual location. The `logs` directory must already exist. You can also call a PowerShell wrapper script from Task Scheduler if you need to set environment variables or use a specific Python executable.

## Notes

- If there are no moments for a date, `fetch_day` reports `no moments found`. The pipeline or `auto_storyboard` then exits with a non-zero status. The scheduler log will show the error.
- Rerunning a date that was already processed reuses the TTS cache under `build/<date>/`.
- Media can use significant disk space. Every 100 files in `media/` take roughly 0.5–1 GB. Periodically remove old date directories if you no longer need them.
- Results are written to `output/<date>/`.
- Do not print manifest contents into scheduler logs. `media/`, `data/`, and `output/` are already listed in `.gitignore`.
