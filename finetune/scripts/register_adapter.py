"""兼容入口：转发到 finetune/scripts/register/register_adapter.py。"""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    # Adapter 注册的真实实现位于 register 子目录，顶层脚本只保留旧路径。
    target = Path(__file__).resolve().parent / "register" / "register_adapter.py"
    runpy.run_path(str(target), run_name="__main__")
