# 注册 KTO Adapter 元数据，用于好/坏答案二分类偏好路线评测。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\register\register_adapter.py `
  --name "Qwen2.5-Coder-1.5B-KTO-QLoRA" `
  --adapter-path "finetune\outputs\qwen25-coder-1.5b-kto-lora" `
  --method kto `
  --dataset-size 280
