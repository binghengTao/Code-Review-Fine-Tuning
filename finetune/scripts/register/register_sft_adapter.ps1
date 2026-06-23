# 注册 SFT Adapter 元数据，供后端 eval 阶段解析到真实微调模型。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\register\register_adapter.py `
  --name "Qwen2.5-Coder-1.5B-SFT-QLoRA" `
  --adapter-path "finetune\outputs\qwen25-coder-1.5b-sft-lora" `
  --method sft `
  --dataset-size 420
