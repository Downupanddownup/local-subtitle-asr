# 安装运行时与模型：从本机已装好的 GPT-SoVITS 整包复制。
# 这两样都不进 Git（.gitignore 已排除），换机器时跑一次这个脚本即可。
#
# 用法：.\scripts\install_runtime.ps1
# 可选：.\scripts\install_runtime.ps1 -Source "D:\GPT-SoVITS-v2pro-20250604"
param(
    [string]$Source = "C:\NotSystem\project\GPT-Sovits-ReferAudioSelect\GPT-SoVITS-v2pro-20250604"
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path "$Source\runtime\python.exe")) {
    throw "源目录里没有 runtime\python.exe：$Source"
}

Write-Host "[1/2] 复制 runtime（约 6.5 GB / 5.7 万文件，需要几分钟）"
robocopy "$Source\runtime" "$root\runtime" /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null

Write-Host "[2/2] 复制三个模型（约 1.1 GB）"
$models = @(
    'speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch',
    'punc_ct-transformer_zh-cn-common-vocab272727-pytorch',
    'speech_fsmn_vad_zh-cn-16k-common-pytorch'
)
foreach ($name in $models) {
    robocopy "$Source\tools\asr\models\$name" "$root\models\$name" /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null
}

Write-Host "完成。自检："
Write-Host "  .\runtime\python.exe -c `"from funasr import AutoModel; print('ok')`""
