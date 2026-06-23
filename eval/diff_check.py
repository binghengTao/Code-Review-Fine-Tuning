"""离线 diff 格式检查工具。

训练数据、模型输出或修复接口产出的补丁都可以用它做快速门禁，确保至少满足
unified diff 的基本结构，再进入前端展示或人工复核。
"""

from __future__ import annotations

import argparse
from pathlib import Path


def is_valid_unified_diff(text: str) -> bool:
    """轻量判断补丁是否包含 header、hunk 和增删行。"""
    return (
        text.startswith("--- ")
        and "\n+++ " in text
        and "\n@@" in text
        and any(line.startswith(("+", "-")) for line in text.splitlines()[2:])
    )


def main() -> None:
    """读取指定文件并在格式不合格时返回非零退出码。"""
    parser = argparse.ArgumentParser(description="Validate unified diff format.")
    parser.add_argument("--file", type=Path, required=True)
    args = parser.parse_args()
    text = args.file.read_text(encoding="utf-8")
    if not is_valid_unified_diff(text):
        raise SystemExit("Invalid unified diff")
    print("OK")


if __name__ == "__main__":
    main()
