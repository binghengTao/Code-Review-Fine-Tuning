"""调用后端评测接口并保存结果。

这个脚本用于训练后复现实验：同一数据集分别跑 base、RAG、PT、SFT、DPO/ORPO/KTO
阶段，并把后端返回的真实指标落到 eval/results。它不生成指标，只转发并保存。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib import request


DEFAULT_SUITE = ["base", "rag", "pt", "sft", "sft_rag", "dpo_rag", "orpo_rag", "kto_rag"]


def post_json(url: str, payload: dict) -> dict | list[dict]:
    """用标准库发送 JSON，减少评测脚本对 requests 等额外依赖的要求。"""
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with request.urlopen(req, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    """命令行入口：运行单模型评测或完整微调链路 suite。"""
    parser = argparse.ArgumentParser(description="Run CodeReview-FT backend eval.")
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--dataset", default="code_review_eval")
    parser.add_argument("--model-version", default="base")
    parser.add_argument("--suite", action="store_true", help="Run base/rag/sft/sft_rag/dpo_rag together.")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output", type=Path, default=Path("eval/results/latest.json"))
    args = parser.parse_args()

    backend = args.backend.rstrip("/")
    if args.suite:
        # suite 固定跑微调主线，方便生成前端评测面板的对比数据。
        endpoint = f"{backend}/api/eval/run-suite"
        payload = {
            "model_versions": DEFAULT_SUITE,
            "dataset_name": args.dataset,
            "limit": args.limit,
        }
    else:
        # 单阶段评测用于单独验证某个 Adapter 注册后的效果。
        endpoint = f"{backend}/api/eval/run"
        payload = {
            "model_version": args.model_version,
            "dataset_name": args.dataset,
            "limit": args.limit,
        }
    result = post_json(endpoint, payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 只保存后端返回的真实结果；loss 截图和人工结论应在文档中按实际实验填写。
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
