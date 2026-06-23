"""自动实验记录：微调前后评测对比 + 超参数归档。

训练完成后运行本脚本，自动：
1. 读取 LLaMA-Factory 训练日志（loss 曲线、超参数）
2. 读取 YAML 配置提取训练参数
3. 调用后端 eval API 跑微调前后对比
4. 生成结构化实验记录到 experiments/ 目录

用法：
    python finetune/scripts/record_experiment.py \
        --stage sft \
        --config finetune/configs/sft/qwen25_coder_3b_sft_lora.yaml \
        --output-dir finetune/outputs/qwen25-coder-1.5b-sft-lora \
        --dataset codereview_sft \
        --base-eval-model base \
        --eval-backend http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import httpx
    import yaml
except ImportError:
    sys.exit("需要 httpx 和 PyYAML。运行: pip install httpx pyyaml")


EXPERIMENTS_DIR = Path("experiments")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="自动记录微调实验")
    parser.add_argument("--stage", required=True, choices=["pt", "sft", "dpo", "orpo", "kto"])
    parser.add_argument("--config", required=True, help="YAML 配置文件路径")
    parser.add_argument("--output-dir", required=True, help="训练输出目录")
    parser.add_argument("--dataset", default="codereview_sft")
    parser.add_argument("--base-eval-model", default="base", help="微调前对应的 eval stage")
    parser.add_argument("--eval-backend", default="http://127.0.0.1:8000")
    parser.add_argument("--eval-dataset", default="code_review_eval")
    return parser.parse_args()


def load_trainer_state(output_dir: Path) -> dict:
    path = output_dir / "trainer_state.json"
    if not path.exists():
        print(f"[WARN] trainer_state.json not found at {path}")
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_yaml_config(config_path: Path) -> dict:
    with open(config_path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def extract_hyperparams(config: dict) -> dict:
    return {
        "base_model": config.get("model_name_or_path", "unknown"),
        "cutoff_len": config.get("cutoff_len"),
        "lora_rank": config.get("lora_rank"),
        "lora_alpha": config.get("lora_alpha"),
        "lora_dropout": config.get("lora_dropout"),
        "learning_rate": config.get("learning_rate"),
        "num_train_epochs": config.get("num_train_epochs"),
        "per_device_train_batch_size": config.get("per_device_train_batch_size"),
        "gradient_accumulation_steps": config.get("gradient_accumulation_steps"),
        "quantization_bit": config.get("quantization_bit"),
        "lora_target": config.get("lora_target"),
        "warmup_ratio": config.get("warmup_ratio"),
        "lr_scheduler_type": config.get("lr_scheduler_type"),
        "fp16": config.get("fp16"),
        "bf16": config.get("bf16"),
        "val_size": config.get("val_size"),
    }


def extract_loss_summary(state: dict) -> dict | None:
    logs = state.get("log_history", [])
    losses = [e["loss"] for e in logs if "loss" in e]
    eval_losses = [e["eval_loss"] for e in logs if "eval_loss" in e]
    if not losses:
        return None
    return {
        "total_steps": len(logs),
        "steps_with_loss": len(losses),
        "initial_loss": round(losses[0], 4),
        "final_loss": round(losses[-1], 4),
        "best_loss": round(min(losses), 4),
        "eval_loss": round(eval_losses[-1], 4) if eval_losses else None,
    }


def run_eval(backend: str, model_version: str, dataset: str) -> dict:
    """调用后端 run_eval API，返回 metrics dict。"""
    try:
        with httpx.Client(timeout=180) as client:
            resp = client.post(
                f"{backend}/api/eval/run",
                json={"model_version": model_version, "dataset_name": dataset},
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("metrics", data)
    except Exception as exc:
        return {"error": str(exc), "model_version": model_version}


def build_record(
    stage: str,
    config: dict,
    state: dict,
    output_dir: Path,
    dataset: str,
    eval_before: dict,
    eval_after: dict,
    timestamp: str,
) -> dict[str, Any]:
    hparams = extract_hyperparams(config)
    loss = extract_loss_summary(state)

    delta = {}
    for key in ["matched_type_rate", "risk_match_rate", "diff_format_rate", "miss_count", "false_positive_count"]:
        before_val = eval_before.get(key)
        after_val = eval_after.get(key)
        if isinstance(before_val, (int, float)) and isinstance(after_val, (int, float)):
            delta[key] = round(after_val - before_val, 4)

    return {
        "experiment_id": f"{timestamp}-{stage}",
        "timestamp": timestamp,
        "stage": stage,
        "dataset": dataset,
        "output_dir": str(output_dir),
        "hyperparameters": hparams,
        "training_loss": loss,
        "eval_before": {
            "model_version": eval_before.get("model_version", eval_before.get("requested_model_version", "base")),
            "matched_type_rate": eval_before.get("matched_type_rate"),
            "risk_match_rate": eval_before.get("risk_match_rate"),
            "diff_format_rate": eval_before.get("diff_format_rate"),
            "miss_count": eval_before.get("miss_count"),
            "false_positive_count": eval_before.get("false_positive_count"),
        },
        "eval_after": {
            "model_version": eval_after.get("model_version", eval_after.get("requested_model_version", stage)),
            "matched_type_rate": eval_after.get("matched_type_rate"),
            "risk_match_rate": eval_after.get("risk_match_rate"),
            "diff_format_rate": eval_after.get("diff_format_rate"),
            "miss_count": eval_after.get("miss_count"),
            "false_positive_count": eval_after.get("false_positive_count"),
        },
        "delta": delta,
    }


def save_record(record: dict, experiments_dir: Path) -> Path:
    experiments_dir.mkdir(parents=True, exist_ok=True)

    # 按阶段存单文件
    stage_file = experiments_dir / f"{record['stage']}_records.jsonl"
    with open(stage_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # 按时间戳存完整快照
    snapshot = experiments_dir / "snapshots" / f"{record['experiment_id']}.json"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    with open(snapshot, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    # 汇总所有实验到 summary
    summary_file = experiments_dir / "summary.jsonl"
    summary_entry = {
        "experiment_id": record["experiment_id"],
        "timestamp": record["timestamp"],
        "stage": record["stage"],
        "base_model": record["hyperparameters"]["base_model"],
        "initial_loss": record["training_loss"]["initial_loss"] if record["training_loss"] else None,
        "final_loss": record["training_loss"]["final_loss"] if record["training_loss"] else None,
        "delta_type_rate": record["delta"].get("matched_type_rate"),
        "delta_risk_rate": record["delta"].get("risk_match_rate"),
        "delta_miss_count": record["delta"].get("miss_count"),
    }
    with open(summary_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(summary_entry, ensure_ascii=False) + "\n")

    return snapshot


def print_summary(record: dict):
    print(f"\n{'='*60}")
    print(f"  实验记录: {record['experiment_id']}")
    print(f"{'='*60}")
    print(f"  阶段: {record['stage']}")
    print(f"  模型: {record['hyperparameters']['base_model']}")
    print(f"  数据: {record['dataset']}")
    if record["training_loss"]:
        ls = record["training_loss"]
        print(f"  Loss: {ls['initial_loss']} → {ls['final_loss']} (best: {ls['best_loss']})")
    print(f"\n  {'指标':<25} {'微调前':>10} {'微调后':>10} {'变化':>10}")
    print(f"  {'-'*55}")
    before = record["eval_before"]
    after = record["eval_after"]
    delta = record["delta"]
    for key, label in [
        ("matched_type_rate", "Type 命中率"),
        ("risk_match_rate", "Risk 匹配率"),
        ("diff_format_rate", "Diff 格式率"),
        ("miss_count", "漏报数"),
        ("false_positive_count", "误报数"),
    ]:
        b = before.get(key, "-")
        a = after.get(key, "-")
        d = delta.get(key, "-")
        if isinstance(b, float):
            b_str = f"{b*100:.1f}%"
        else:
            b_str = str(b)
        if isinstance(a, float):
            a_str = f"{a*100:.1f}%"
        else:
            a_str = str(a)
        if isinstance(d, float):
            sign = "+" if d > 0 else ""
            d_str = f"{sign}{d*100:.1f}%" if key.endswith("rate") else f"{sign}{d:.0f}"
        else:
            d_str = str(d)
        print(f"  {label:<25} {b_str:>10} {a_str:>10} {d_str:>10}")

    conclusion = []
    if delta.get("matched_type_rate", 0) > 0:
        conclusion.append(f"type 命中率 +{delta['matched_type_rate']*100:.1f}%")
    if delta.get("miss_count", 0) < 0:
        conclusion.append(f"漏报减少 {abs(int(delta['miss_count']))} 条")
    print(f"\n  结论: {'，'.join(conclusion) if conclusion else '指标无明显变化'}")
    print(f"{'='*60}\n")


def main() -> None:
    args = parse_args()
    config_path = Path(args.config)
    output_dir = Path(args.output_dir)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")

    if not config_path.exists():
        sys.exit(f"配置文件不存在: {config_path}")
    if not output_dir.exists():
        sys.exit(f"输出目录不存在: {output_dir}")

    print(f"[1/4] 读取配置: {config_path}")
    config = load_yaml_config(config_path)

    print(f"[2/4] 读取训练日志: {output_dir}")
    state = load_trainer_state(output_dir)

    print(f"[3/4] 跑微调前评测: model_version={args.base_eval_model}")
    print("  (需要 backend 在运行)")
    eval_before = run_eval(args.eval_backend, args.base_eval_model, args.eval_dataset)

    print(f"[4/4] 跑微调后评测: model_version={args.stage}")
    eval_after = run_eval(args.eval_backend, args.stage, args.eval_dataset)

    record = build_record(
        stage=args.stage,
        config=config,
        state=state,
        output_dir=output_dir,
        dataset=args.dataset,
        eval_before=eval_before,
        eval_after=eval_after,
        timestamp=timestamp,
    )

    saved_path = save_record(record, EXPERIMENTS_DIR)
    print(f"\n实验记录已保存: {saved_path}")

    print_summary(record)


if __name__ == "__main__":
    main()
