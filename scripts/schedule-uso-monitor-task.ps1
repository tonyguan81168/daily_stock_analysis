<#
.SYNOPSIS
    在 Windows 任务计划程序中注册 USO 看涨期权监控脚本，每日定时运行。

.DESCRIPTION
    调用 schtasks /create 创建每日触发的计划任务，执行
    scripts/uso_call_option_monitor.py。触发时间使用本机所在时区的本地时间，
    需自行换算为美股收盘（16:00 America/New_York）之后的时刻，并在夏令时/
    冬令时切换时手动核对一次。

.PARAMETER Time
    每日触发时间，本机本地时间，格式 HH:mm。默认 "16:35"。
    若本机时区不是 America/New_York，需自行换算美股收盘后的本地时间。

.PARAMETER TaskName
    计划任务名称，默认 "USOCallOptionMonitor"。

.PARAMETER PythonPath
    python 可执行文件路径，默认 "python"（需已在 PATH 中，且已安装 requirements.txt 依赖）。

.PARAMETER RepoPath
    仓库根目录路径，默认自动推断为本脚本所在目录的上一级。

.PARAMETER ExtraArgs
    传给 uso_call_option_monitor.py 的额外参数，例如 "--strike 200 --expiry 2027-01-15"。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\schedule-uso-monitor-task.ps1 -Time 16:35

.EXAMPLE
    # 仅打印将要注册的命令，不实际创建任务
    powershell -ExecutionPolicy Bypass -File scripts\schedule-uso-monitor-task.ps1 -DryRun
#>

param(
    [string]$Time = "16:35",
    [string]$TaskName = "USOCallOptionMonitor",
    [string]$PythonPath = "python",
    [string]$RepoPath = (Resolve-Path (Join-Path $PSScriptRoot "..")),
    [string]$ExtraArgs = "",
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

$scriptPath = Join-Path $RepoPath "scripts\uso_call_option_monitor.py"
if (-not (Test-Path $scriptPath)) {
    throw "未找到监控脚本: $scriptPath"
}

$taskRun = "`"$PythonPath`" `"$scriptPath`""
if ($ExtraArgs) {
    $taskRun = "$taskRun $ExtraArgs"
}

Write-Host "计划任务名称   : $TaskName"
Write-Host "触发时间(本地) : 每天 $Time"
Write-Host "工作目录       : $RepoPath"
Write-Host "执行命令       : $taskRun"
Write-Host ""
Write-Host "提示：Time 为本机本地时间，需自行换算为美股收盘（16:00 America/New_York）之后；" -ForegroundColor Yellow
Write-Host "      美国夏令时/冬令时切换（3 月、11 月前后）时请重新核对换算结果。" -ForegroundColor Yellow

if ($DryRun) {
    Write-Host ""
    Write-Host "[DryRun] 未实际创建计划任务，以上为将要执行的配置预览。" -ForegroundColor Cyan
    exit 0
}

schtasks /create `
    /tn $TaskName `
    /tr $taskRun `
    /sc daily `
    /st $Time `
    /f

Write-Host ""
Write-Host "已创建计划任务 '$TaskName'，可通过以下命令验证或管理："
Write-Host "  schtasks /query /tn $TaskName /v /fo list"
Write-Host "  schtasks /run /tn $TaskName        # 立即手动触发一次，验证是否可正常执行"
Write-Host "  schtasks /delete /tn $TaskName /f  # 删除该计划任务"
