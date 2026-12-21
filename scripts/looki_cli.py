"""官方 Looki CLI (@looki-ai/cli) 的薄封装：找到可执行文件、跑 --json、自动翻页。

查找顺序:
    1. 环境变量 LOOKI_CLI_BIN（可执行文件或 index.js 的路径）
    2. PATH 里的 looki
    3. 仓库根目录 node_modules/@looki-ai/cli/dist/index.js（npm install 本地安装）
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class LookiCLIError(RuntimeError):
    pass


def cli_command() -> list[str]:
    env = os.environ.get("LOOKI_CLI_BIN")
    if env:
        if env.endswith(".js"):
            node = shutil.which("node")
            if not node:
                raise LookiCLIError("node not found in PATH (needed to run LOOKI_CLI_BIN .js)")
            return [node, env]
        return [env]
    exe = shutil.which("looki") or shutil.which("looki.cmd")
    if exe:
        return [exe]
    local = os.path.join(ROOT, "node_modules", "@looki-ai", "cli", "dist", "index.js")
    if os.path.exists(local):
        node = shutil.which("node")
        if not node:
            raise LookiCLIError("node not found in PATH")
        return [node, local]
    raise LookiCLIError(
        "Looki CLI not found. Install it with: npm install -g @looki-ai/cli "
        "(or run `npm install` in the repo root), then run `looki login`."
    )


def run_cli(*args: str, timeout: int = 120) -> dict:
    cmd = cli_command() + list(args) + ["--json"]
    try:
        p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as e:
        raise LookiCLIError(f"cannot run Looki CLI: {e}") from e
    if p.returncode != 0:
        raise LookiCLIError(f"`looki {' '.join(args)}` failed: {p.stderr.strip()[:400]}")
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise LookiCLIError(f"`looki {' '.join(args)}` returned non-JSON: {p.stdout[:200]}") from e


def paged(*args: str, timeout: int = 120) -> list[dict]:
    """跟随 data.has_more / data.next_cursor 取完所有分页。"""
    items: list[dict] = []
    cursor = None
    while True:
        a = list(args)
        if cursor:
            a += ["--cursor", cursor]
        d = run_cli(*a, timeout=timeout)
        data = d.get("data") or {}
        items.extend(data.get("items") or [])
        if data.get("has_more") and data.get("next_cursor"):
            cursor = data["next_cursor"]
        else:
            break
    return items
