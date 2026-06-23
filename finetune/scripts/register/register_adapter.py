"""训练完成后的 Adapter 注册脚本。

微调权重不提交仓库；后端只需要知道 Adapter 名称、路径、训练方式和指标摘要。
注册后评测接口才能把 `pt/sft/dpo/orpo/kto` 阶段解析到真实 Adapter。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib import request


def main() -> None:
    """向 FastAPI `/api/models/register` 写入一条模型版本元数据。"""
    parser = argparse.ArgumentParser(description="将训练完成的 LoRA Adapter 注册到后端模型版本表。")
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--name", required=True, help="模型版本名称，例如 Qwen2.5-Coder-1.5B-SFT")
    parser.add_argument("--adapter-path", type=Path, required=True)
    parser.add_argument("--method", choices=["pt", "sft", "dpo", "orpo", "kto"], default="sft")
    parser.add_argument("--dataset-size", type=int, default=0)
    parser.add_argument("--metrics", type=Path, default=None, help="可选 JSON 指标文件")
    args = parser.parse_args()

    metrics = json.loads(args.metrics.read_text(encoding="utf-8")) if args.metrics else None
    # metrics 可放真实 loss、评测指标或训练摘要；没有真实结果时保持为空，避免编造提升。
    payload = {
        "name": args.name,
        "base_model": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "adapter_path": str(args.adapter_path),
        "train_method": args.method,
        "dataset_size": args.dataset_size,
        "metrics": metrics,
    }
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(
        f"{args.backend.rstrip('/')}/api/models/register",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=30) as response:
        print(response.read().decode("utf-8"))


if __name__ == "__main__":
    main()
