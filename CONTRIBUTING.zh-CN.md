[English](CONTRIBUTING.md) | [简体中文](CONTRIBUTING.zh-CN.md)

# 贡献指南

欢迎提交 issue 和 PR。修改前请先看一下以下约定：

## 本地检查

```bash
pip install -r requirements.txt
python -m compileall -q scripts
python -m unittest discover -s tests -v
```

测试不联网，也不需要 Looki 登录；`analyze_media` 的视频测试需要 `ffmpeg`，未安装时会自动跳过。

## 代码约定

- Python ≥ 3.10，只使用 `requirements.txt` 中的第三方包、标准库和系统 `ffmpeg`
- 脚本保持 `--json` 风格的纯函数可测试：能单独 import 测试的逻辑不要塞进 `main()`
- 可以使用中文字符串；文件统一采用 UTF-8 和 LF 换行（`.gitattributes` 已处理）
- 新脚本请沿用现有风格：中文 docstring、`argparse`、`--date` 默认今天、`sys.stdout.reconfigure(encoding="utf-8")`

## 隐私

**不要在 issue、PR 或测试夹具里放任何真实的 Looki 数据**（`data/`、`media/`、`manifest.json`、真实截图、真实 TTS 音频）。示例一律使用合成的占位内容，可参考 `tests/` 中的 `sample_manifest()`。详见 [docs/privacy.md](docs/privacy.md)。

## 提交信息

使用 Conventional Commits 或简单的祈使句都可以，说明“改了什么、为什么”即可。
