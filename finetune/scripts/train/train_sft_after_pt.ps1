# SFT after PT 阶段：在 PT Adapter 基础上继续监督微调，是推荐主线。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\validate_dataset.py
llamafactory-cli train finetune\configs\sft\qwen25_coder_3b_sft_after_pt_lora.yaml
