#!/usr/bin/env bash
# Linux/CUDA DPO 训练入口：主偏好优化路线。
set -euo pipefail

python finetune/scripts/validate_dataset.py
llamafactory-cli train finetune/configs/preference/qwen25_coder_3b_dpo.yaml
