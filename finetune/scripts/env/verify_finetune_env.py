"""云 GPU / Linux 微调环境检查脚本。

正式 3B QLoRA 训练不建议在本机 6GB 显存上硬跑，因此这个脚本主要用于训练前
检查：依赖是否安装、LLaMA-Factory CLI 是否可用、数据和配置是否齐全、CUDA 是否
被 PyTorch 识别。失败时尽早退出，避免开始训练后才发现缺文件。
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path


REQUIRED_PACKAGES = ["torch", "transformers", "datasets", "accelerate", "peft", "trl", "llamafactory"]
REQUIRED_PATHS = [
    "finetune/data/dataset_info.json",
    "finetune/data/processed/pt_corpus.jsonl",
    "finetune/data/processed/sft_train.jsonl",
    "finetune/data/processed/dpo_train.jsonl",
    "finetune/data/processed/orpo_train.jsonl",
    "finetune/data/processed/kto_train.jsonl",
    "finetune/configs/pt/qwen25_coder_3b_pt_lora.yaml",
    "finetune/configs/sft/qwen25_coder_3b_sft_lora.yaml",
    "finetune/configs/preference/qwen25_coder_3b_dpo.yaml",
    "finetune/configs/preference/qwen25_coder_3b_orpo.yaml",
    "finetune/configs/preference/qwen25_coder_3b_kto.yaml",
]


def package_available(name: str) -> bool:
    """用 importlib 轻量检测包是否可导入，不实际初始化大模型。"""
    return importlib.util.find_spec(name) is not None


def main() -> None:
    """打印训练环境状态，并在关键依赖缺失时以非零状态退出。"""
    repo_root = Path(__file__).resolve().parents[3]
    print("CodeReview-FT 微调环境检查")
    print(f"项目根目录: {repo_root}")

    cli = shutil.which("llamafactory-cli")
    print(f"llamafactory-cli: {cli or '未找到'}")

    missing = [package for package in REQUIRED_PACKAGES if not package_available(package)]
    # Python 包和 CLI 都要检查：有时包能 import，但 llamafactory-cli 未加入 PATH。
    if missing:
        print(f"缺少 Python 包: {', '.join(missing)}")
    else:
        print("Python 微调依赖: OK")

    try:
        import torch

        # CUDA 状态只作为提示；本机可以用于格式校验，正式训练仍推荐云 GPU。
        print(f"PyTorch: {torch.__version__}")
        print(f"CUDA 可用: {torch.cuda.is_available()}")
        if torch.cuda.is_available():
            print(f"GPU: {torch.cuda.get_device_name(0)}")
            total = torch.cuda.get_device_properties(0).total_memory / 1024**3
            print(f"显存: {total:.2f} GB")
    except Exception as exc:
        print(f"PyTorch 检查失败: {exc}")

    missing_paths = []
    for relative in REQUIRED_PATHS:
        # 训练配置和数据缺一不可，特别是 PT/SFT/偏好阶段的 processed JSONL。
        path = repo_root / relative
        print(f"{relative}: {'OK' if path.exists() else '缺失'}")
        if not path.exists():
            missing_paths.append(relative)

    if cli:
        result = subprocess.run([cli, "version"], text=True, capture_output=True, check=False)
        print(result.stdout.strip() or result.stderr.strip())

    if missing or not cli or missing_paths:
        raise SystemExit("微调环境尚未就绪，请先安装依赖并生成 finetune/data/processed 数据。")


if __name__ == "__main__":
    main()
