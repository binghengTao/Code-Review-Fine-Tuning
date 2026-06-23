#!/usr/bin/env bash
# 兼容入口：转发到 train/train_sft_linux.sh。
set -euo pipefail
bash finetune/scripts/train/train_sft_linux.sh "$@"
