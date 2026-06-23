#!/usr/bin/env bash
# 兼容入口：转发到 train/run_cloud_finetune.sh，保留旧命令路径。
set -euo pipefail
bash finetune/scripts/train/run_cloud_finetune.sh "$@"
