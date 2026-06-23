# 兼容入口：转发到 train/train_dpo.ps1。
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\train\train_dpo.ps1" @args
