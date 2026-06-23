# 兼容入口：转发到 env/install_llamafactory.ps1，避免旧文档里的命令失效。
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\env\install_llamafactory.ps1" @args
