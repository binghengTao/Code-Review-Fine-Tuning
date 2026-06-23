# ORPO 阶段：复用偏好对，作为比 DPO 更轻量的偏好优化对照路线。
$ErrorActionPreference = "Stop"
$Python = $env:PYTHON_EXE
if (-not $Python) { $Python = "D:\code\Anaconda\envs\LLaMA\python.exe" }

& $Python finetune\scripts\validate_dataset.py
llamafactory-cli train finetune\configs\preference\qwen25_coder_3b_orpo.yaml
