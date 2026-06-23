#!/usr/bin/env bash
# Linux/CUDA SFT-after-PT 训练入口：推荐在 PT Adapter 之后执行。
set -euo pipefail

python finetune/scripts/validate_dataset.py
llamafactory-cli train finetune/configs/sft/qwen25_coder_3b_sft_after_pt_lora.yaml
