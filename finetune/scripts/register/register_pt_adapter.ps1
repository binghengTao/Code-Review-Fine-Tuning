# 注册 PT Adapter 元数据；只登记路径和样本数，不复制权重文件。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\register\register_adapter.py `
  --name "Qwen2.5-Coder-1.5B-PT-QLoRA" `
  --adapter-path "finetune\outputs\qwen25-coder-1.5b-pt-lora" `
  --method pt `
  --dataset-size 420
