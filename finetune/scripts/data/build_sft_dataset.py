"""把人工/外部标注数据转换为 LLaMA-Factory SFT JSONL。

输入格式只要求 instruction + answer，输出为 ShareGPT conversations。这个脚本用于
后续接入真实代码审查记录时复用，避免只依赖模板生成数据。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    """读取原始 JSONL 并写出 SFT 训练集。"""
    parser = argparse.ArgumentParser(description="Build LLaMA-Factory ShareGPT SFT JSONL data.")
    parser.add_argument("--input", type=Path, required=True, help="JSONL with instruction and answer fields.")
    parser.add_argument("--output", type=Path, default=Path("finetune/data/processed/sft_train.jsonl"))
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with args.input.open("r", encoding="utf-8") as src, args.output.open("w", encoding="utf-8") as dst:
        for line in src:
            if not line.strip():
                continue
            item = json.loads(line)
            # LLaMA-Factory 的 ShareGPT 格式需要 human/gpt 两轮对话字段。
            record = {
                "conversations": [
                    {"from": "human", "value": item["instruction"]},
                    {"from": "gpt", "value": item["answer"]},
                ]
            }
            dst.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    print(f"Wrote {count} SFT records to {args.output}")


if __name__ == "__main__":
    main()
