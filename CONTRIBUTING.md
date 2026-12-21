# Contributing

欢迎 issue 和 PR。改动前先看一眼这几条：

## 本地检查

```bash
pip install -r requirements.txt
python -m compileall -q scripts
python -m unittest discover -s tests -v
```

测试不联网，也不需要 Looki 登录；`analyze_media` 的视频测试需要 `ffmpeg`，没有会自动 skip。

## 代码约定

- Python ≥ 3.10，只用 `requirements.txt` 里的第三方包 + 标准库 + 系统 `ffmpeg`
- 脚本保持 `--json` 式纯函数可测试：能单独 import 测试的逻辑别塞进 `main()`
- 中文字符串没问题；文件统一 UTF-8、LF 换行（`.gitattributes` 已处理）
- 新脚本请沿用现有风格：中文 docstring、`argparse`、`--date` 默认今天、`sys.stdout.reconfigure(encoding="utf-8")`

## 隐私

**不要在 issue、PR、测试夹具里放任何真实的 Looki 数据**（`data/`、`media/`、`manifest.json`、真实截图、真实 TTS 音频）。示例一律用合成的占位内容，参考 `tests/` 里的 `sample_manifest()`。详见 [docs/privacy.md](docs/privacy.md)。

## 提交信息

用 Conventional Commits 或简单的祈使句都行，说明「改了什么、为什么」即可。
