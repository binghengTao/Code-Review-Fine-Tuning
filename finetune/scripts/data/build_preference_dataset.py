"""把偏好标注数据转换为 DPO/ORPO 可用 JSONL。

DPO 和 ORPO 都需要同一 prompt 下的 chosen/rejected 对。脚本保留 input 字段，方便
后续把检索片段、规则上下文或人工备注拼进训练样本。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    """读取 prompt/chosen/rejected 数据并标准化字段名。"""
    parser = argparse.ArgumentParser(description="Build LLaMA-Factory preference JSONL data.")
    parser.add_argument("--input", type=Path, required=True, help="JSONL with prompt/chosen/rejected fields.")
    parser.add_argument("--output", type=Path, default=Path("finetune/data/processed/dpo_train.jsonl"))
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with args.input.open("r", encoding="utf-8") as src, args.output.open("w", encoding="utf-8") as dst:
        for line in src:
            if not line.strip():
                continue
            item = json.loads(line)
            # 兼容 prompt 或 instruction 两种上游字段，方便和不同标注工具对接。
            record = {
                "instruction": item.get("instruction") or item["prompt"],
                "input": item.get("input", ""),
                "chosen": item["chosen"],
                "rejected": item["rejected"],
            }
            dst.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    print(f"Wrote {count} preference records to {args.output}")


if __name__ == "__main__":
    main()
