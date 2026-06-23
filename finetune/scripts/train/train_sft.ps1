# SFT 阶段：训练模型稳定输出项目约定的中文结构化审核 JSON 和 diff_patch。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\validate_dataset.py
llamafactory-cli train finetune\configs\sft\qwen25_coder_3b_sft_lora.yaml
