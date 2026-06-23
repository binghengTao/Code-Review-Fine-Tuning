$ErrorActionPreference = "Continue"

Write-Host "CodeReview-FT environment check"
Write-Host "Python:"
& "D:\code\Anaconda\envs\LLaMA\python.exe" --version

Write-Host "Node:"
node --version
npm --version

Write-Host "Ports:"
Test-NetConnection -ComputerName 127.0.0.1 -Port 3306 | Select-Object ComputerName,RemotePort,TcpTestSucceeded
Test-NetConnection -ComputerName 127.0.0.1 -Port 6379 | Select-Object ComputerName,RemotePort,TcpTestSucceeded
Test-NetConnection -ComputerName 127.0.0.1 -Port 11434 | Select-Object ComputerName,RemotePort,TcpTestSucceeded

