[**English**](privacy.md) | [简体中文](privacy.zh-CN.md)

# Privacy and Pre-Publishing Review

Looki records a first-hand account of an entire day: images, sound, screens, conversations, and location. Treat this data as sensitive by default when using this toolkit.

## Where the data goes

| Data | Location | Notes |
| --- | --- | --- |
| Looki login credentials | `~/.looki/` (managed by the official CLI) | Scripts do not read them or write them to the repository |
| Raw JSON | `data/<date>/` | Moment descriptions, audio summaries, diary entries, and more |
| Raw media | `media/<date>/` | Downloaded images/videos (presigned URLs expire after 10 minutes) |
| Contact sheets | `preview/<date>/` | Generated locally with ffmpeg/Pillow |
| Intermediate artifacts | `build/<date>/` | TTS audio, segments, subtitles, and more |
| Finished videos and diaries | `output/<date>/` | Review the checklist below before sharing |

`.gitignore` already ignores all of these directories. **Do not** use `git add -f` to commit them to the public repository.

## Steps that connect to the internet

- Fetching data: your machine ↔ `open.looki.tech` / `*.looki.tech` media addresses (official API)
- TTS narration: narration text is sent to Microsoft edge-tts to synthesize speech. If the text includes names, companies, clients, or similar details, those details are being sent to a third party. Use local TTS or make the text less specific in that case.
- Everything else (asset quality analysis in `analyze_media.py`, automatic storyboarding in `auto_storyboard.py`, frame extraction, rendering, music synthesis, and writing daily/weekly diaries) runs locally and does not call any external vision model.

## Checklist before publicly sharing a finished video

- [ ] Screen contents: code, terminals, chat windows, email, meeting notes, passwords/accounts
- [ ] Faces and voices: have coworkers and passersby agreed to appear? Does the narration or caption mention real names?
- [ ] Location: city or campus names in corner labels and title cards, as well as signs, badges, and license plates in the footage
- [ ] Audio: original video audio is muted by default; `audio_summary` is only used to write copy and does not go directly into the finished video
- [ ] Check the diary Markdown for passages you do not want to make public

## About this repository

When contributing code or examples to the public repository:

- Use fictional dates, locations, and narration in example storyboards (see `examples/storyboard.example.json`)
- Do not include real screenshots, a real `manifest.json`, or real TTS audio
- Do not include your personal email address in commits. A GitHub noreply address is an option.
- Before posting a JSON snippet in an issue, remove `location`, `audio_summary`, and media URLs
