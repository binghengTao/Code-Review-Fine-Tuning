"""兼容入口：转发到 finetune/scripts/data/build_sft_dataset.py。"""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    # 保持旧路径可用，方便文档、历史命令和 Windows PowerShell 习惯继续工作。
    target = Path(__file__).resolve().parent / "data" / "build_sft_dataset.py"
    runpy.run_path(str(target), run_name="__main__")
