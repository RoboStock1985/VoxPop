<#
.SYNOPSIS
  Downloads VoxPop's model weights inside WSL and keeps the PC awake until they finish.
.DESCRIPTION
  Runs setup/download-models.sh in the default WSL distro. Every model is pinned to an exact
  commit in setup/models.lock.json. Files already on this machine are copied, not downloaded.
  Every file is checked against Hugging Face's sizes and hashes. Never touches the GPU.
  Safe to re-run at any time: verified files are skipped and partial downloads resume.
  Progress is logged in WSL under ~/.local/share/voxpop/logs/ (the path is printed at the start).
.PARAMETER NoPause
  Close the window when finished instead of waiting for Enter.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\download-models.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\download-models.ps1 --check
#>
param(
    [switch]$NoPause,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest
)

$Host.UI.RawUI.WindowTitle = 'VoxPop - model download'

Add-Type -Namespace VoxPopSetup -Name Power -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("kernel32.dll")]
public static extern uint SetThreadExecutionState(uint esFlags);
'@
$keepAwake = [uint32]2147483649   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
$release = [uint32]2147483648     # ES_CONTINUOUS

$setupDir = $PSScriptRoot -replace '\\', '/'
$wslSetup = '/mnt/' + $setupDir.Substring(0, 1).ToLower() + $setupDir.Substring(2)

Write-Host 'VoxPop model download. The PC is kept awake until it finishes.'
Write-Host 'Closing this window stops the download; running the script again resumes it.'
Write-Host ''

$code = 1
[void][VoxPopSetup.Power]::SetThreadExecutionState($keepAwake)
try {
    & wsl.exe -e bash "$wslSetup/download-models.sh" @Rest
    $code = $LASTEXITCODE
}
finally {
    [void][VoxPopSetup.Power]::SetThreadExecutionState($release)
}

Write-Host ''
if ($code -eq 0) {
    Write-Host 'Done: every model is in place and verified.' -ForegroundColor Green
}
else {
    Write-Host "Finished with problems (exit code $code). Run this script again to resume." -ForegroundColor Yellow
}
if (-not $NoPause) {
    Write-Host 'Press Enter to close this window.'
    [void][Console]::ReadLine()
}
exit $code
