#!/usr/bin/env bash
# 云 GPU 一键训练顺序：先生成/校验数据，再按 PT -> SFT(after PT) -> DPO/ORPO/KTO 依次训练。
# 每一步都会读取仓库内配置，但模型权重和 Adapter 输出应留在 finetune/outputs 或外部目录，不提交代码仓库。
set -euo pipefail

python finetune/scripts/generate_training_corpus.py
python finetune/scripts/validate_dataset.py
python finetune/scripts/verify_finetune_env.py
bash finetune/scripts/train/train_pt_linux.sh
bash finetune/scripts/train/train_sft_after_pt_linux.sh
bash finetune/scripts/train/train_dpo_linux.sh
bash finetune/scripts/train/train_orpo_linux.sh
bash finetune/scripts/train/train_kto_linux.sh
