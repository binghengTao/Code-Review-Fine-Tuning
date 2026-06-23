#!/usr/bin/env bash
# Linux/CUDA SFT 训练入口：直接从 SFT 配置训练 LoRA Adapter。
set -euo pipefail

python finetune/scripts/validate_dataset.py
llamafactory-cli train finetune/configs/sft/qwen25_coder_3b_sft_lora.yaml
