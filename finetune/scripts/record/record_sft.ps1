# SFT 实验记录：微调前后评测对比
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\record_experiment.py `
  --stage sft `
  --config finetune\configs\sft\qwen25_coder_3b_sft_lora.yaml `
  --output-dir finetune\outputs\qwen25-coder-1.5b-sft-lora `
  --base-eval-model base
