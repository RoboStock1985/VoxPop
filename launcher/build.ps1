<#
.SYNOPSIS
    Builds launcher\VoxPop.exe, the VoxPop tray launcher.

.DESCRIPTION
    Compiles launcher\VoxPop.cs with the .NET Framework 4.8 C# compiler (C# 5 only) and embeds the
    icon twice: as the Win32 icon (Explorer, the desktop shortcut, the taskbar) and as a managed
    resource, from which the launcher picks the exact frame it needs at run time (tray size, splash art).

    The icon (assets\generated\voxpop.ico) is generated first with setup\make_icon.py, run by the WSL
    venv python, when it is missing or when -RegenerateIcon is given.

    Any compiler error stops the build with the full compiler output and exit code 1.

.PARAMETER RegenerateIcon
    Regenerate the icon even if it already exists.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File launcher\build.ps1
#>
[CmdletBinding()]
param(
    [switch]$RegenerateIcon
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Pinned on purpose: this is the compiler every Windows 10/11 machine has, and the source is kept to the
# C# 5 it understands, so the launcher builds without Visual Studio or the .NET SDK.
$Csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$LauncherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $LauncherDir
$Source = Join-Path $LauncherDir 'VoxPop.cs'
$Output = Join-Path $LauncherDir 'VoxPop.exe'
$IconDir = Join-Path $RepoRoot 'assets\generated'
$Icon = Join-Path $IconDir 'voxpop.ico'
$IconResourceName = 'VoxPop.voxpop.ico'   # must match IconResource.Name in VoxPop.cs

function ConvertTo-WslPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $full = [System.IO.Path]::GetFullPath($Path)
    if ($full -notmatch '^([A-Za-z]):\\(.*)$') {
        throw "WSL can only reach paths on a drive letter, not $full"
    }
    $rest = $Matches[2].Replace('\', '/').TrimEnd('/')
    $drive = '/mnt/' + $Matches[1].ToLowerInvariant()
    if ($rest) { return "$drive/$rest" }
    return $drive
}

function Invoke-Captured {
    <# Runs a native command and returns its exit code; every stdout/stderr line goes to $Lines.
       ErrorActionPreference is relaxed inside, because Windows PowerShell 5.1 turns redirected stderr
       lines into terminating errors under 'Stop'. #>
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][AllowEmptyCollection()][System.Collections.Generic.List[string]]$Lines
    )
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $FilePath @Arguments 2>&1 | ForEach-Object { $Lines.Add([string]$_) }
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previous
    }
}

function New-LauncherIcon {
    $wsl = Join-Path $env:WINDIR 'System32\wsl.exe'
    if (-not (Test-Path -LiteralPath $wsl)) {
        throw "WSL is not installed ($wsl is missing); it runs setup\make_icon.py."
    }
    $pySh = ConvertTo-WslPath (Join-Path $RepoRoot 'engine\py.sh')
    $makeIcon = ConvertTo-WslPath (Join-Path $RepoRoot 'setup\make_icon.py')
    $outDir = ConvertTo-WslPath $IconDir
    Write-Host "Generating the icon (setup\make_icon.py with the WSL venv python)..."
    # Without this, wsl.exe's own error messages arrive as UTF-16 and print as gibberish.
    $env:WSL_UTF8 = '1'
    $lines = New-Object 'System.Collections.Generic.List[string]'
    $code = Invoke-Captured -FilePath $wsl -Arguments @('-d', 'Ubuntu', '--exec', '/bin/bash', $pySh, $makeIcon, $outDir) -Lines $lines
    foreach ($line in $lines) { Write-Host "  $line" }
    if ($code -ne 0) {
        throw "make_icon.py failed with exit code $code (output above)."
    }
    if (-not (Test-Path -LiteralPath $Icon)) {
        throw "make_icon.py reported success, but $Icon does not exist."
    }
}

function Assert-NotRunning {
    # csc cannot replace an exe that is running; say so plainly instead of failing with an I/O error.
    $running = @(Get-Process -Name 'VoxPop' -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and ([string]::Equals($_.Path, $Output, [System.StringComparison]::OrdinalIgnoreCase)) })
    if ($running.Count -gt 0) {
        throw "VoxPop is running from $Output (pid $($running[0].Id)). Quit it from its tray icon, then build again."
    }
}

function Invoke-Build {
    if (-not (Test-Path -LiteralPath $Csc)) {
        throw "The C# compiler was not found at $Csc. VoxPop's launcher needs the .NET Framework 4.8."
    }
    if (-not (Test-Path -LiteralPath $Source)) {
        throw "Launcher source not found: $Source"
    }
    if ($RegenerateIcon -or -not (Test-Path -LiteralPath $Icon)) {
        New-LauncherIcon
    }
    Assert-NotRunning

    $arguments = @(
        '/nologo',
        '/target:winexe',
        '/platform:anycpu',
        '/optimize+',
        '/debug-',
        '/warn:4',
        '/codepage:65001',
        "/win32icon:$Icon",
        "/resource:$Icon,$IconResourceName",
        '/reference:System.dll',
        '/reference:System.Core.dll',
        '/reference:System.Drawing.dll',
        '/reference:System.Windows.Forms.dll',
        '/reference:System.Web.Extensions.dll',
        '/reference:System.Net.Http.dll',
        "/out:$Output",
        $Source
    )
    Write-Host "Compiling $Source ..."
    $lines = New-Object 'System.Collections.Generic.List[string]'
    $code = Invoke-Captured -FilePath $Csc -Arguments $arguments -Lines $lines
    foreach ($line in $lines) { Write-Host "  $line" }
    $warnings = @($lines | Where-Object { $_ -match ': warning CS\d+' }).Count
    $errors = @($lines | Where-Object { $_ -match ': error CS\d+' }).Count
    if ($code -ne 0) {
        throw "csc failed with exit code $code ($errors error(s), $warnings warning(s); compiler output above)."
    }
    if (-not (Test-Path -LiteralPath $Output)) {
        throw "csc reported success, but $Output does not exist."
    }
    $sizeKb = [math]::Round((Get-Item -LiteralPath $Output).Length / 1KB)
    Write-Host "Built $Output ($sizeKb KB, $warnings warning(s))."
}

try {
    Invoke-Build
}
catch {
    Write-Host ''
    Write-Host "BUILD FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
exit 0
