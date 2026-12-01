param([switch]$Run)

$ErrorActionPreference = 'Stop'
$taskName = 'Mapa-em-Pistas-YouTube'
$project = $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
$state = if ($env:DARK_CHANNEL_STATE_DIR) {
    $env:DARK_CHANNEL_STATE_DIR
} else {
    Join-Path $env:LOCALAPPDATA 'QuizGeografia'
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Ambiente Python do projeto ausente. Consulte o README.'
}

if ($Run) {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $null = New-Item -ItemType Directory -Path $state -Force
    $log = Join-Path $state 'scheduler.log'
    Add-Content -LiteralPath $log -Encoding UTF8 -Value "[$([DateTimeOffset]::Now.ToString('o'))]"
    $ErrorActionPreference = 'Continue'
    & $python -X utf8 (Join-Path $project 'channel.py') run 2>&1 |
        ForEach-Object { Add-Content -LiteralPath $log -Encoding UTF8 -Value $_.ToString() }
    $uploadResult = $LASTEXITCODE
    & $python -X utf8 (Join-Path $project 'channel_metrics.py') 2>&1 |
        ForEach-Object { Add-Content -LiteralPath $log -Encoding UTF8 -Value $_.ToString() }
    exit $uploadResult
}

$account = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$shell = Join-Path $PSHOME 'powershell.exe'
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -Run' -f $PSCommandPath
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and $existing.Actions[0].Arguments -ne $arguments) {
    throw 'Ja existe uma tarefa de mesmo nome com outra acao.'
}

$action = New-ScheduledTaskAction -Execute $shell -Argument $arguments -WorkingDirectory $project
$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At '10:15')
    (New-ScheduledTaskTrigger -Daily -At '16:15')
    (New-ScheduledTaskTrigger -Daily -At '22:45')
    (New-ScheduledTaskTrigger -AtLogOn -User $account)
)
$principal = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Principal $principal -Settings $settings -Force |
    Select-Object TaskName, State
