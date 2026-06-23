# 安装 LLaMA-Factory 相关依赖，并立即执行环境检查。
# 真实 3B QLoRA 训练推荐在 Linux/CUDA 云 GPU 上执行；Windows 本机主要用于校验数据和命令。
$ErrorActionPreference = "Stop"

$Python = $env:PYTHON_EXE
if (-not $Python) {
  $Python = "D:\code\Anaconda\envs\LLaMA\python.exe"
}

Write-Host "Installing LLaMA-Factory dependencies with: $Python"
& $Python -m pip install -r finetune\requirements.txt
& $Python finetune\scripts\env\verify_finetune_env.py
