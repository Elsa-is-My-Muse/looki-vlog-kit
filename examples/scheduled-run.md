# Scheduled runs

The two wrappers in this folder run the one-command pipeline for a single date and
append to a per-day log:

- `run_daily.sh` for Linux/macOS (bash)
- `run_daily.ps1` for Windows (PowerShell)

The wrappers add no dependencies. They call the existing `scripts/pipeline.py`, so the
same fetch, analysis, storyboard, render, and diary steps apply.

The shell wrapper takes an optional date first and passes any remaining arguments
to the pipeline:

```sh
examples/run_daily.sh 2026-12-21 --refresh
```

The PowerShell wrapper accepts `-Date` and `-Refresh`:

```powershell
powershell -File examples\run_daily.ps1 -Date 2026-12-21 -Refresh
```

## What the pipeline does

```sh
python scripts/pipeline.py --date YYYY-MM-DD
```

It fetches that day's Looki moments and media, builds preview sheets, analyzes
the media, creates a storyboard (an automatic fallback when you do not provide
one), renders the video, and writes the Markdown diary. See the main README for
the full description.

## Outputs

For a successful run, the date folder contains:

- `output/<date>/今日视频_<date>.mp4` (or `...竖版_<date>.mp4` with `--aspect 9:16`)
- `output/<date>/日记_<date>.md`

Working files stay local: `data/<date>`, `preview/<date>`, `build/<date>`, and
`logs/looki-<date>.log`. The wrappers do not move or clean these files.

## Linux: cron

Make the wrapper executable and test it once by hand before scheduling it:

```sh
chmod +x /path/to/looki-vlog-kit/examples/run_daily.sh
/path/to/looki-vlog-kit/examples/run_daily.sh 2026-12-21
```

Then add a crontab entry (`crontab -e`). Cron has a minimal `PATH`, so point
`PYTHON` at the interpreter that has the project requirements installed:

```cron
PYTHON=/usr/bin/python3
0 21 * * * /path/to/looki-vlog-kit/examples/run_daily.sh
```

The wrapper writes `logs/looki-<date>.log` and exits with the pipeline's exit
code, so a failed run is visible in the log and in cron's failure notification.

## Linux: systemd timer

`~/.config/systemd/user/looki-vlog.service`:

```ini
[Unit]
Description=Build the Looki vlog for today
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
WorkingDirectory=/home/you/looki-vlog-kit
Environment=PYTHON=/usr/bin/python3
ExecStart=/home/you/looki-vlog-kit/examples/run_daily.sh
```

`~/.config/systemd/user/looki-vlog.timer`:

```ini
[Unit]
Description=Daily Looki vlog at 21:00

[Timer]
OnCalendar=*-*-* 21:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable and start it:

```sh
systemctl --user daemon-reload
systemctl --user enable --now looki-vlog.timer
loginctl enable-linger "$USER"
```

`Persistent=true` runs a missed job after boot. User timers need lingering to
run when you are not logged in.

## Windows: Task Scheduler

Test the wrapper manually first:

```powershell
powershell -File C:\path\to\looki-vlog-kit\examples\run_daily.ps1 -Date 2026-12-21
```

Then create a daily task (adjust the path and time):

```powershell
schtasks /Create /TN "looki-daily-vlog" /SC DAILY /ST 21:00 /TR "powershell -NoProfile -File C:\path\to\looki-vlog-kit\examples\run_daily.ps1"
```

By default the task runs only when you are logged on. For an unattended schedule,
choose "Run whether user is logged on or not" in Task Scheduler and store the
account credentials. Do not put Looki credentials or tokens in the task command.

The PowerShell wrapper accepts `-Python` if `python` is not on the task's `PATH`:

```powershell
schtasks /Create /TN "looki-daily-vlog" /SC DAILY /ST 21:00 /TR "powershell -NoProfile -File C:\path\to\looki-vlog-kit\examples\run_daily.ps1 -Python C:\Python312\python.exe"
```

## Logs and rotation

Each run writes its own log, so old files are already separated by day. Prune them
on a schedule, for example monthly:

```sh
find /path/to/looki-vlog-kit/logs -name 'looki-*.log' -mtime +30 -delete
```

On Windows, remove logs older than 30 days from Task Scheduler or a PowerShell
job:

```powershell
Get-ChildItem C:\path\to\looki-vlog-kit\logs\looki-*.log |
  Where-Object LastWriteTime -lt (Get-Date).AddDays(-30) |
  Remove-Item
```

If you prefer one combined log instead, point a cron entry or a logrotate rule at
that file. A minimal logrotate rule:

```conf
/path/to/looki-vlog-kit/logs/looki.log {
    weekly
    rotate 8
    compress
    missingok
    notifempty
}
```

The wrappers currently use dated logs, so logrotate is optional.

## Caveats

### Looki login and tokens

Check the CLI session with `looki auth status`. If it reports that you are logged
out or the token has expired, run `looki login` (the browser device-code flow) and
then run the wrapper again. The Looki CLI refreshes its token during normal use;
when it reports an authentication error, log in again. Do not schedule
`looki login` itself, because it needs a human to complete the browser flow.

### A day with no moments

`fetch_day.py` prints `no moments found for <day>` and writes a manifest with an
empty moments list. The pipeline then stops at the render step with:

```text
data/<day>/manifest.json 里没有时刻数据，先检查 fetch_day.py 的输出
```

No video or diary is produced, and the wrapper exits non-zero. Because the empty
manifest counts as an existing artifact, a plain rerun will skip the fetch. Use
the wrapper with `--refresh` to fetch again:

```sh
/path/to/looki-vlog-kit/examples/run_daily.sh 2026-12-21 --refresh
```

On Windows:

```powershell
powershell -File C:\path\to\looki-vlog-kit\examples\run_daily.ps1 -Date 2026-12-21 -Refresh
```

A day with no moments is effectively skipped; check the log and run again with
`--refresh` when the data is available.

### Days that are already done

The pipeline skips steps whose outputs already exist. If every step is complete it
prints `所有产物都已存在，没有需要执行的步骤` and exits 0 without re-rendering.

To redo work:

- `--refresh` refetches the data and analysis and re-renders, while keeping an
  existing storyboard unless you also pass `--force-storyboard`.
- `--force-storyboard` regenerates only the storyboard (and still renders).

### Date and time zone

The date comes from `--date`, or from today's local date when the wrapper is run
without an argument. A 21:00 job therefore builds the local date of that day. If
the job starts after midnight, it builds the new day, not the previous one; pass
the date explicitly for a backfill. Cron, systemd, and Task Scheduler use the
machine's clock and time zone.

### First run, network, and disk

Install the Python requirements, the Looki CLI, and `ffmpeg`/`ffprobe`, then run
`python scripts/doctor.py` once. `edge-tts` needs internet access; Windows can
fall back to the local SAPI voice when the online service fails. The first run can
take a while, and `data/`, `preview/`, `build/`, and `output/` can grow large.
Archive or prune old dates deliberately.