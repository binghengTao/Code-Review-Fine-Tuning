"""兼容入口：转发到 finetune/scripts/data/generate_training_corpus.py。

保留这个薄包装是为了让旧命令不失效；新工程结构下实际逻辑集中在 data 子目录。
"""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    # runpy 让参数仍由目标脚本的 argparse 处理，包装层不复制任何业务逻辑。
    target = Path(__file__).resolve().parent / "data" / "generate_training_corpus.py"
    runpy.run_path(str(target), run_name="__main__")
