# 启动本地字幕 ASR 服务（单实例）
# 用法：在 PowerShell 里执行 .\scripts\start.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$root\runtime\python.exe")) {
    Write-Error "未找到 runtime\python.exe，请先执行 scripts\install_runtime.ps1"
}
Set-Location $root
& "$root\runtime\python.exe" "$root\run.py"
