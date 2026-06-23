# DPO 阶段：基于 chosen/rejected 偏好对，让模型偏向可定位、可解释、可修复的答案。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\validate_dataset.py
llamafactory-cli train finetune\configs\preference\qwen25_coder_3b_dpo.yaml
