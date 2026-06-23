#!/usr/bin/env bash
# Linux/CUDA PT 训练入口，适合云 GPU；启动前先跑数据格式门禁。
set -euo pipefail

python finetune/scripts/validate_dataset.py
llamafactory-cli train finetune/configs/pt/qwen25_coder_3b_pt_lora.yaml
