"""兼容入口：转发到 finetune/scripts/data/build_preference_dataset.py。"""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    # DPO/ORPO 共用 preference 数据构建逻辑，旧命令名保留为薄包装。
    target = Path(__file__).resolve().parent / "data" / "build_preference_dataset.py"
    runpy.run_path(str(target), run_name="__main__")
