#!/usr/bin/env bash
# Linux/CUDA KTO 训练入口：使用 kto_tag 正负样本训练偏好。
set -euo pipefail

python finetune/scripts/validate_dataset.py
llamafactory-cli train finetune/configs/preference/qwen25_coder_3b_kto.yaml
