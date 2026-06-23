# 注册 DPO Adapter 元数据，用于偏好优化主路线评测。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\register\register_adapter.py `
  --name "Qwen2.5-Coder-1.5B-DPO-QLoRA" `
  --adapter-path "finetune\outputs\qwen25-coder-1.5b-dpo-lora" `
  --method dpo `
  --dataset-size 140
