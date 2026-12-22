[English](CONTRIBUTING.md) | [简体中文](CONTRIBUTING.zh-CN.md)

# Contributing

Issues and PRs are welcome. A few things to check before you start:

## Local checks

```bash
pip install -r requirements.txt
python -m compileall -q scripts
python -m unittest discover -s tests -v
```

The tests are offline and don't need a Looki login; the video test in `analyze_media` needs `ffmpeg` and is skipped automatically when it's missing.

## Code conventions

- Python >= 3.10; only the third-party packages in `requirements.txt` + the standard library + system `ffmpeg`
- Keep logic in pure functions that can be imported and tested -- don't bury everything in `main()`
- Non-ASCII strings are fine; files are UTF-8 with LF line endings (`.gitattributes` handles this)
- New scripts follow the existing style: Chinese or English docstring, `argparse`, `--date` defaulting to today, `sys.stdout.reconfigure(encoding="utf-8")` in `__main__`

## Privacy

**Never put real Looki data in issues, PRs or test fixtures** (`data/`, `media/`, `manifest.json`, real screenshots, real TTS audio). Use synthetic placeholders like `sample_manifest()` in `tests/`. See [docs/privacy.md](docs/privacy.md).

## Commit messages

Conventional Commits or a plain imperative sentence both work -- say what changed and why.
