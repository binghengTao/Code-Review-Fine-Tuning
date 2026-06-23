# 注册 ORPO Adapter 元数据，用作 DPO 的轻量对照路线。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\register\register_adapter.py `
  --name "Qwen2.5-Coder-1.5B-ORPO-QLoRA" `
  --adapter-path "finetune\outputs\qwen25-coder-1.5b-orpo-lora" `
  --method orpo `
  --dataset-size 140
