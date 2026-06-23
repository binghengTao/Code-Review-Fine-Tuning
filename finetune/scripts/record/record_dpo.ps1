# DPO 实验记录
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\record_experiment.py `
  --stage dpo `
  --config finetune\configs\preference\qwen25_coder_3b_dpo.yaml `
  --output-dir finetune\outputs\qwen25-coder-1.5b-dpo-lora `
  --base-eval-model sft
