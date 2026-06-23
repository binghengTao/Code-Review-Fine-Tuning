#!/usr/bin/env bash
# Linux/CUDA ORPO 训练入口：DPO 的轻量偏好优化对照。
set -euo pipefail

python finetune/scripts/validate_dataset.py
llamafactory-cli train finetune/configs/preference/qwen25_coder_3b_orpo.yaml
