---
name: looki-daily-vlog
description: Turn a day of Looki wearable lifelog data (moments, photos, videos, diary, summaries) into a narrated daily vlog (16:9 or 9:16, subtitles, music) plus a Markdown diary / weekly digest / recap video. Use when the user asks to turn Looki moments / recordings / lifelog into a daily vlog, recap video, or diary, or asks to run the looki-vlog-kit workflow. Also works on a plain folder of photos and videos via scripts/import_folder.py.
---

# Looki daily vlog workflow

中文版见 [SKILL.zh-CN.md](SKILL.zh-CN.md)。

Turn one day of Looki data into two things:

1. `output/<date>/今日视频_<date>.mp4` (portrait: `今日视频竖版_<date>.mp4`) — 1080p, ~1.5–2.5 min, TTS narration + word-timed subtitles + synthesized music + title/outro cards
2. `output/<date>/日记_<date>.md` — a Markdown diary built on the day's timeline

The whole flow runs on the user's machine. **Personal data (`data/` `media/` `preview/` `build/` `output/`) stays local — never commit it, never publish it.**

## Prerequisites

- `scripts/` in the repo root: `fetch_day.py`, `contact_sheet.py`, `analyze_media.py`, `auto_storyboard.py`, `build_video.py`, `make_bgm.py`, `make_diary.py`, `make_digest.py`, `make_recap.py`, `export_editable.py`, `pipeline.py`, `doctor.py`, `looki_cli.py`, `fonts.py` (optional: `transcribe.py`, `import_folder.py`, `make_demo.py`)
- Node.js ≥ 18, Python ≥ 3.10, `ffmpeg` / `ffprobe` on PATH; `pip install -r requirements.txt`
- Looki CLI installed and logged in (`looki auth status` prints your user):
  - `npm install -g @looki-ai/cli` (or `npm install` inside the repo)
  - `looki config set base_url "https://open.looki.tech/"`
  - `looki login`
- Deps: `requests pillow numpy edge-tts` (edge-tts is online; on Windows a failure falls back to SAPI)
- Run `python scripts/doctor.py` first if unsure

## Two ways to run

- **Agent mode (recommended, better quality):** follow steps 1–7 below — look at the contact sheets, read the analysis, pick shots and write the narration yourself.
- **Fallback mode:** `python scripts/pipeline.py --date <D>` does everything; when `storyboard.json` is missing, `auto_storyboard.py` picks shots from the analysis scores and uses moment descriptions as narration. Use this when the user just wants a video quickly.
- **No Looki device?** `python scripts/make_demo.py` renders a synthetic demo, and `python scripts/import_folder.py --dir <folder> --date <D>` imports any local photo/video folder as a manifest — then run `analyze_media.py` → `auto_storyboard.py` → `build_video.py` as usual.

## Process

`D` is the target date (`YYYY-MM-DD`; today if the user didn't say).

### Step 1 — fetch the day

```bash
python scripts/fetch_day.py --date <D>
```

Outputs:
- `data/<D>/manifest.json` — per moment: title, description, start/end time, location, `audio_summary`, `search_context`, file list (local path, type, duration/size, created time)
- `data/<D>/journals.json` / `summary_daily.json` / `memory_overview.json` (may be empty)
- `media/<D>/<NN>/<file_id>.<ext>` — original photos/videos

Media URLs are presigned and expire in 10 minutes; the script downloads everything in one run. If some entries show `failed`, just run it again.

### Step 2 — thumbnail contact sheets

```bash
python scripts/contact_sheet.py --date <D>
```

Outputs `preview/<D>/m<NN>_p<k>.jpg` (4×4 sheets; top-left of each cell is the shot number, bottom shows type/duration/time) plus `preview/<D>/index.json` (`"m07-14"` → file path).

**Open the sheets with an image viewer** — pick shots by eye, don't guess from titles.

### Step 2.5 — local media analysis (offline)

```bash
python scripts/analyze_media.py --date <D>
```

Writes `data/<D>/analysis.json`: per file `score` (0–1), `flags` (`dark` / `overexposed` / `blurry` / `shaky` / `static` / `duplicate`), `dup_group`, `sharpness`, `brightness`, `motion`; `ref` matches the sheet numbering (`m07-14`).

Check it first when choosing shots: skip anything flagged `duplicate` / `blurry` / `dark` / `overexposed` / `shaky`; on ties prefer the image with higher `sharpness`. Still confirm by eye.

### Step 2.75 — (optional) dialogue transcription

```bash
python scripts/transcribe.py --date <D> --limit 40 [--model base] [--lang auto]
```

Runs local Whisper (`pip install faster-whisper`, optional; the model downloads on first use) over the day's video clips and writes `data/<D>/dialogue.json` with short quotable lines (`quotes`: `ref`, `text`, `start`, `end`). Use a good line as `"quote"` on a storyboard item — it is rendered as an accent-box quote card above the narration while that shot is on screen.

### Step 3 — write the storyboard `data/<D>/storyboard.json`

See `examples/storyboard.example.json`. Shape:

```json
{
  "voice": "en-US-AriaNeural",
  "rate": "+0%",
  "title_card":  { "bg": "m02-11", "kicker": "LOOKI · DAILY RECAP", "title": "January 1, 2026",
                   "subtitle": "Thursday · City", "footer": "{moments} moments · {files} files · {t_start}—{t_end}" },
  "outro_card":  { "bg": "m07-06", "kicker": "TODAY IN NUMBERS", "title": "A day, faithfully recorded.",
                   "subtitle": "Picked from {t_start} to {t_end}, the camera kept these:",
                   "stats": [["{moments}","moments"],["{files}","files"],["{videos} / {images}","videos / images"],["{span}","recorded"]],
                   "footer": "Looki × looki-vlog-kit · {date}" },
  "scenes": [
    { "type": "title", "text": "Opening line…", "lead": 0.8, "tail": 1.2, "min": 5.5 },
    { "type": "media", "label": "10:02 · Meeting room｜Tech review", "text": "Narration…",
      "items": [ {"ref": "m01-30"}, {"ref": "m01-35", "kb": "out", "quote": "Try it again after the reboot"}, {"ref": "m01-09", "w": 1.2} ] },
    { "type": "outro", "text": "Closing line…", "lead": 0.9, "tail": 1.8, "min": 6.0 }
  ]
}
```

Fields:
- `items[].ref`: `m<two-digit moment>-<two-digit shot>`, from `preview/<D>/index.json`
- `items[].kb` (images only): `in` push in / `out` pull out / `pan_r` right / `pan_l` left; cycled automatically if omitted
- `items[].w`: duration weight inside the scene (default 1)
- `items[].quote` (optional): short line shown as a quote card on that shot (see `transcribe.py`)
- `label`: top-left corner tag, suggested `HH:MM · Place｜Topic`
- Card placeholders filled automatically: `{moments} {files} {videos} {images} {t_start} {t_end} {span} {days} {date}`
- Optional top-level fields: `"theme"` (`warm` default / `cool` / `mint` / `rose` / `mono`), `"music"` (`{"style": "ambient|piano|lofi", "seed": 7, "bpm": 72, "brightness": 0.6}` — all optional), `"subtitle"` (`{"size": 1.0, "color": "#FFFFFF", "outline": 3.4, "margin_v": 72, "box": false, "show_label": true}` — all optional), `"output_prefix"` (default `今日视频`)
- Optional per media scene: `"items_916"` — a different shot list used only for `--aspect 9:16` (otherwise the 16:9 items are center-cropped)
- Aim for 2–4 shots per media scene, 7–10 scenes, total 1.5–2.5 min

**Picking shots (first-person wearable footage)**
- Prefer: shots that show what you're doing — hands on a keyboard, screens, colleagues, a lunch box, equipment, a window
- Avoid: ceilings / under-desk / clothing blocking the lens / black frames / motion blur, and near-identical bursts (keep the sharpest or latest)
- A video clip beats a still from the same moment, but a 4:3 1600×1200 clip cropped to 16:9 loses top and bottom — check the subject is centered
- For shots with company code, customer info, chat logs or faces, remind the user to decide whether they belong in the video
- Cross-check facts against `manifest.json` (`description` / `audio_summary`) and what you see

**Narration guidelines (Chinese)**
- Spoken Chinese, 30–70 characters per scene, diary-like rather than newsy; short sentences, concrete details
- Only facts visible/heard in the material (titles, descriptions, audio_summary, frames); don't invent weather, feelings or dialogue
- Use colloquial 24-hour time ("上午十点", "傍晚六点半") matching `start_time`/`end_time`
- The ending can naturally carry the numbers: moments, files, start/end time (match `outro_card.stats`)
- Avoid robotic phrasing like "Looki 记录显示"; first person or neutral narration both fine

**English narration (for `en-US-*` voices)**
- 2–3 short sentences per scene (~15–30 words). Read it aloud in your head; if it drags, cut
- Subtitles wrap around 15 characters per line in `words_to_cues`, so keep clauses short and use commas
- Pick `voice` like `en-US-AriaNeural` or `en-US-GuyNeural`, `rate` around `+0%`–`+8%`
- Card copy (`title_card`, `outro_card`) and `label`s should be in the same language as the narration

### Step 4 — render

```bash
python scripts/build_video.py --date <D>
```

- First run calls edge-tts per scene (word timestamps included; cached in `build/<D>/tts/`); re-runs reuse the cache, `--force-tts` forces re-synthesis
- Intermediates (segments, scenes, cards, `subs.ass`, `bgm.wav`) in `build/<D>/`; final video in `output/<D>/`
- Useful flags: `--bgm-volume 0.2`, `--skip-tts`, `--aspect 9:16` (→ `今日视频竖版_<D>.mp4`, `build/<D>_9x16/`, shares the TTS cache), `--fit blur` (blurred background + uncropped image instead of cover-crop), `--tts auto|edge|sapi|piper` (+ `--piper-model <voice.onnx>` or `LOOKI_PIPER_MODEL` for offline Piper)
- Changed narration text only? Add `--reuse-scenes` to reuse the rendered `video_only.mp4` and redo subtitles/audio/mix only

### Step 5 — frame self-check

```bash
mkdir -p build/check
ffmpeg -y -ss <seconds> -i "output/<D>/今日视频_<D>.mp4" -frames:v 1 -vf scale=960:540 build/check/f.jpg
```

At least check: the title card, the first subtitle of each scene (punctuation, overflow), the outro card (number layout). Fix and re-run if needed.

### Step 6 — diary, digest, recap, editable export

```bash
python scripts/make_diary.py --date <D>
```

Output `output/<D>/日记_<D>.md`: overview, timeline, Looki diary entries, daily summary, media stats (`--out` to override path).

Weekly/monthly text digest (after fetching each day):

```bash
python scripts/make_digest.py --from-date <start> --to-date <end> --title "Weekly recap"
```

Output `output/digest/<start>_<end>.md`.

Recap video (best moment per day + up to 2 shots), or a long chronological cut with `--mode full`:

```bash
python scripts/make_recap.py --from-date <start> --to-date <end> --title "Weekly recap" --theme cool
python scripts/make_recap.py --from-date <start> --to-date <end> --mode full --shots 2      # every moment, in order
```

Generates `data/<start>_<end>/` (manifest + storyboard) and renders `output/<start>_<end>/回顾视频_<start>_<end>.mp4`. Flags: `--no-render`, `--aspect 9:16`, `--shots N`, `--music-seed`, `--bpm`.

Editable export (after a render so `subs.ass` exists):

```bash
python scripts/export_editable.py --date <D>
```

Writes `output/<D>/editable/`: `subtitles.srt`, `shotlist.json` + `shotlist.md` (timeline positions, source in/out, refs), `timeline.edl` (CMX3600) for importing into an NLE.

### Step 7 — deliver & privacy check

- Report the paths, duration and size of the video and diary
- **Don't** commit `data/ media/ preview/ build/ output/` to git, and never upload/publish a video without the user's explicit go-ahead
- Remind the user: check screens, chats, faces and plates before sharing
- Narration text goes to Microsoft edge-tts online; for sensitive text use `--tts sapi` (Windows) or `--tts piper` (offline)

## FAQ

| Problem | Fix |
| --- | --- |
| `Looki CLI not found` | `npm install -g @looki-ai/cli`, or `npm install` in the repo root; or set `LOOKI_CLI_BIN` |
| `looki login` waits for approval | Open the `https://web.looki.tech/oauth/device?user_code=...` URL printed in the terminal |
| A moment has no files | It may only have text/audio summaries — skip it |
| Not enough material for a scene | `allocate()` raises "素材总时长不足" — shorten the narration or add shots |
| Chinese shows as boxes | Set `LOOKI_FONT` / `LOOKI_FONT_BOLD` (font files) and `LOOKI_FONT_FAMILY` (ASS family name) |
| edge-tts 403 / timeout | `pip install -U edge-tts`; on Windows it falls back to SAPI; or `--tts piper` offline |
| Environment check | `python scripts/doctor.py` reports each item with a hint |
| Just want a quick video | `python scripts/pipeline.py --date <D>` (`--aspect 9:16` for portrait) |
| No Looki device | `python scripts/make_demo.py` (synthetic demo) or `python scripts/import_folder.py --dir <folder>` |
