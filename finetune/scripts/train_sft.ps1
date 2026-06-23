# 兼容入口：转发到 train/train_sft.ps1。
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\train\train_sft.ps1" @args
