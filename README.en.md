# looki-vlog-kit

Turn a day of Looki lifelog moments into a narrated daily vlog (1080p, burned-in subtitles, background music) and a Markdown diary — locally, driven by an AI coding agent (Claude Code / Codex / etc.).

中文文档见 [README.md](README.md)。

## What it does

- **Fetch** — `fetch_day.py` pulls one day's moments, media files, journals and daily summary through the official Looki CLI (`@looki-ai/cli`) and downloads original photos/videos while the presigned URLs are valid (10 min).
- **Scout** — `contact_sheet.py` builds numbered thumbnail sheets per moment; `analyze_media.py` scores every file locally (sharpness, brightness, over/under-exposure, video motion, near-duplicate grouping via dHash).
- **Storyboard** — an AI agent follows [`skills/looki-daily-vlog/SKILL.md`](skills/looki-daily-vlog/SKILL.md) to pick shots and write narration into `data/<date>/storyboard.json`. No agent around? `auto_storyboard.py` builds a decent fallback from the analysis scores and moment descriptions.
- **Render** — `build_video.py` produces a 1920×1080 / 30 fps video (or `--aspect 9:16` for shorts): Ken Burns on photos, crossfades, title/outro cards, edge-tts narration with word-level timed subtitles burned via libass, and procedurally synthesized background music (`make_bgm.py`, numpy only).
- **Write** — `make_diary.py` turns the manifest into a Markdown diary; `make_digest.py` merges several days into a weekly/monthly digest.
- **Check** — `doctor.py` verifies your environment; `pipeline.py` chains everything.

## Quick start

Requirements: Node.js ≥ 18, Python ≥ 3.10, `ffmpeg` + `ffprobe` on PATH.

```bash
git clone https://github.com/Elsa-is-My-Muse/looki-vlog-kit.git
cd looki-vlog-kit

npm install -g @looki-ai/cli     # or: npm install (local to the repo)
looki config set base_url "https://open.looki.tech/"
looki login                       # OAuth device flow

pip install -r requirements.txt
python scripts/doctor.py          # sanity check

# One-shot pipeline (auto storyboard when none exists):
python scripts/pipeline.py --date 2026-01-01

# or step by step, letting an AI agent write the storyboard:
python scripts/fetch_day.py --date 2026-01-01
python scripts/contact_sheet.py --date 2026-01-01
python scripts/analyze_media.py --date 2026-01-01
#   -> agent reads skills/looki-daily-vlog/SKILL.md and writes data/2026-01-01/storyboard.json
python scripts/build_video.py --date 2026-01-01              # 16:9
python scripts/build_video.py --date 2026-01-01 --aspect 9:16  # vertical
python scripts/make_diary.py  --date 2026-01-01
python scripts/make_digest.py --from-date 2026-01-01 --to-date 2026-01-07
```

Outputs land in `output/<date>/`: `今日视频_<date>.mp4` (or `今日视频竖版_<date>.mp4`), `日记_<date>.md`. Digests go to `output/digest/`.

## Using it as an agent skill

Copy `skills/looki-daily-vlog/` into your agent's skills directory (e.g. `~/.claude/skills/`), or simply tell the agent: *"read `skills/looki-daily-vlog/SKILL.md` and follow it."*

## Privacy

Everything personal stays under `data/ media/ preview/ build/ output/`, all git-ignored. Narration text is sent to Microsoft edge-tts for speech synthesis (falls back to Windows SAPI offline). See [docs/privacy.md](docs/privacy.md).

## Tests & CI

```bash
python -m unittest discover -s tests -v
```

GitHub Actions runs the suite on Ubuntu and Windows with Python 3.11 / 3.13.

## License

MIT
