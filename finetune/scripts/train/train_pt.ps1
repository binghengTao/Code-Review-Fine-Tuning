# PT 阶段：领域增量预训练，让模型先熟悉代码审核规则、风险表达和修复语境。
# 本脚本先校验数据，再调用 LLaMA-Factory；正式训练建议放到 Linux/CUDA 环境。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\validate_dataset.py
llamafactory-cli train finetune\configs\pt\qwen25_coder_3b_pt_lora.yaml
