"""兼容入口：转发到 finetune/scripts/data/validate_dataset.py。"""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    # 训练前统一从旧入口也能执行完整 PT/SFT/DPO/ORPO/KTO 校验。
    target = Path(__file__).resolve().parent / "data" / "validate_dataset.py"
    runpy.run_path(str(target), run_name="__main__")
