"""diff 工具函数。

修复接口和评测指标都使用 unified diff 作为标准补丁格式，方便前端 Monaco diff
展示，也方便后续接入 git apply/patch 校验。
"""

from __future__ import annotations

import difflib


def unified_diff(file_path: str, original: str, fixed: str) -> str:
    """生成带 a/、b/ 前缀的 unified diff；无变化时 difflib 会返回空字符串。"""
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            fixed.splitlines(keepends=True),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}",
        )
    )


def is_valid_unified_diff(diff_patch: str) -> bool:
    """做轻量格式校验，避免把普通文本误当作可应用补丁。"""
    return (
        diff_patch.startswith("--- ")
        and "\n+++ " in diff_patch
        and "\n@@" in diff_patch
        and any(line.startswith(("+", "-")) for line in diff_patch.splitlines()[2:])
    )
