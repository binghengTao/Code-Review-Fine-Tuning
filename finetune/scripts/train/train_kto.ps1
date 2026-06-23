# KTO 阶段：使用好/坏答案二分类标签，强调“哪些回答不应该学”。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\validate_dataset.py
llamafactory-cli train finetune\configs\preference\qwen25_coder_3b_kto.yaml
