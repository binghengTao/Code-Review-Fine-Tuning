# 兼容入口：转发到 register/register_dpo_adapter.ps1。
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\register\register_dpo_adapter.ps1" @args
