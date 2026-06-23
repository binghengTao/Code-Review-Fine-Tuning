"""兼容入口：转发到 finetune/scripts/env/verify_finetune_env.py。"""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    # 环境检查逻辑放在 env 子目录，顶层入口仅负责兼容旧命令。
    target = Path(__file__).resolve().parent / "env" / "verify_finetune_env.py"
    runpy.run_path(str(target), run_name="__main__")
