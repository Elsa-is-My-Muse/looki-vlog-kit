# Roadmap

Ideas people have asked for, loosely ordered. Nothing here is a promise — open an issue if you want to push one forward.

## Near term

- [x] **Weekly / monthly recap video** — shipped in v0.4.0 as `scripts/make_recap.py` (best moment per day + top shots).
- [ ] **Dialogue captions from video audio** — optional Whisper pass on the audio-bearing clips to surface short quotes as on-screen captions (`audio_summary` is text-only right now).
- [ ] **macOS end-to-end verification** — CI runs the unit tests on Ubuntu and Windows; macOS is expected to work (Pillow/NumPy/ffmpeg + edge-tts) but hasn't been verified end to end.
- [ ] **More card themes** — the warm gold theme is hard-coded in `build_video.py`; a small palette/theme system in `storyboard.json` would be easy to add.

## Later / exploring

- [ ] **Portrait-first storyboards** — 9:16 currently reuses the 16:9 storyboard and crop; letting the storyboard pick different shots for each aspect would improve vertical output.
- [ ] **i18n narration** — `voice`/`rate` already work for any edge-tts voice; the skill's narration guidance is Chinese-first and could use an English variant.
- [ ] **Alternative TTS backends** — edge-tts (online) and Windows SAPI (offline fallback) are built in; a pluggable local TTS provider (Piper, Kokoro, …) would make the pipeline fully offline.
- [ ] **Plugin packaging** — ship as a Claude Code / Codex plugin in addition to the `npx skills`-compatible skill folder.

## Explicitly not planned

- A hosted web UI or cloud rendering — this tool is deliberately local-first and keeps your lifelog on your machine.
- Bundled music or stock assets — the background music is synthesized on the fly.
