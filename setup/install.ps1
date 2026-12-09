<#
.SYNOPSIS
    Installs VoxPop on this PC.

.DESCRIPTION
    1. Checks every prerequisite first and lists all that are missing, each with its fix: WSL with the Ubuntu
       distro, uv in WSL, the 'control' Python environment (engine/run-engine.sh --version), ffmpeg and ffprobe
       in WSL, no CR byte in engine/run-engine.sh, Google Chrome, Node.js 22.12+ with npm (unless -SkipUi) and
       the .NET Framework C# compiler. Nothing is changed if any is missing.
    2. Builds the UI in ui\ (npm ci unless node_modules is newer than the manifest and lock; npm run build).
    3. Builds the launcher (launcher\build.ps1), regenerating the icon when it is missing, older than
       setup\make_icon.py, or with -Force.
    4. Creates or updates the desktop shortcut VoxPop.lnk (unless -SkipShortcut) in the Desktop folder Windows
       reports (which follows OneDrive folder redirection).
    5. Runs VoxPop.exe --selftest (unless -SkipSelfTest) and passes on exit code 0.
    Never builds a WSL environment, downloads a model, touches the GPU or runs wsl --shutdown.
    Safe to run again: every step converges on the same result. Exit code 0 on success, 1 on failure.

.PARAMETER SkipUi
    Do not build the UI (Node.js is then not required; an existing ui\dist is used as it is).

.PARAMETER SkipShortcut
    Do not create or update the desktop shortcut.

.PARAMETER SkipSelfTest
    Do not run VoxPop.exe --selftest at the end.

.PARAMETER Fake
    The shortcut starts VoxPop.exe --fake (fake engines); a later run without -Fake restores the real shortcut.

.PARAMETER Force
    Reinstall the UI's npm packages and regenerate the icon even when they look up to date.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File setup\install.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File setup\install.ps1 -SkipUi -SkipShortcut
#>
[CmdletBinding()]
param(
    [switch]$SkipUi,
    [switch]$SkipShortcut,
    [switch]$SkipSelfTest,
    [switch]$Fake,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$UiDir = Join-Path $RepoRoot 'ui'
$LauncherDir = Join-Path $RepoRoot 'launcher'
$LauncherExe = Join-Path $LauncherDir 'VoxPop.exe'
$IconPath = Join-Path $RepoRoot 'assets\generated\voxpop.ico'
$Distro = 'Ubuntu'
$Wsl = Join-Path $env:WINDIR 'System32\wsl.exe'
$Csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$MinNodeMajor = 22
$MinNodeMinor = 12

$script:Steps = New-Object 'System.Collections.Generic.List[object]'

function Add-Step {
    param([string]$Name, [string]$Status, [string]$Detail)
    $script:Steps.Add([pscustomobject]@{ Step = $Name; Status = $Status; Detail = $Detail })
}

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
    <# Runs a native command; returns its exit code and adds every output line to $Lines. Windows PowerShell 5.1
       turns redirected stderr lines into terminating errors under 'Stop', hence the relaxed preference. #>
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

function Invoke-Streamed {
    <# Runs a long native command (npm) with its output shown live; throws on a non-zero exit code. #>
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $label = (Split-Path -Leaf $FilePath) + ' ' + ($Arguments -join ' ')
    Write-Host "> $label"
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $FilePath @Arguments 2>&1 | ForEach-Object { Write-Host "  $_" }
        $code = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previous
    }
    if ($code -ne 0) {
        throw "$label failed with exit code $code (output above)."
    }
}

function Invoke-Wsl {
    <# Runs a command in the distro. Arguments must not contain double quotes: Windows PowerShell 5.1 passes
       embedded quotes to native programs incorrectly. #>
    param([Parameter(Mandatory = $true)][string[]]$Arguments)
    $lines = New-Object 'System.Collections.Generic.List[string]'
    $code = Invoke-Captured -FilePath $Wsl -Arguments (@('-d', $Distro) + $Arguments) -Lines $lines
    $text = (@($lines | Where-Object { $_.Trim() }) -join ' ').Replace([string][char]0, '').Trim()
    return [pscustomobject]@{ ExitCode = $code; Text = $text }
}

function Find-Chrome {
    <# The launcher's own search order: App Paths (HKLM, then HKCU), then the standard install folders.
       Never Edge: the app window needs Chrome's --app mode and its own profile. #>
    $keys = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'
    )
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    foreach ($key in $keys) {
        if (Test-Path -LiteralPath $key) {
            $value = (Get-Item -LiteralPath $key).GetValue('')
            if ($value) {
                $candidates.Add([Environment]::ExpandEnvironmentVariables(([string]$value).Trim().Trim('"')))
            }
        }
    }
    foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
        if ($root) {
            $candidates.Add((Join-Path $root 'Google\Chrome\Application\chrome.exe'))
        }
    }
    foreach ($candidate in $candidates) {
        if (([System.IO.Path]::GetFileName($candidate) -ieq 'chrome.exe') -and ($candidate -notmatch '\\Microsoft\\Edge') -and
            (Test-Path -LiteralPath $candidate)) {
            return $candidate
        }
    }
    return $null
}

function Test-Prerequisites {
    <# Checks everything up front and returns the list of problems (empty when all is well). #>
    $problems = New-Object 'System.Collections.Generic.List[string]'

    if (-not (Test-Path -LiteralPath $Wsl)) {
        $problems.Add("WSL is not installed. In an administrator PowerShell run: wsl --install -d $Distro")
    }
    else {
        # Without this, wsl.exe's own messages arrive as UTF-16 and print as gibberish.
        $env:WSL_UTF8 = '1'
        $probe = Invoke-Wsl @('--exec', '/bin/true')
        if ($probe.ExitCode -ne 0) {
            $problems.Add("The WSL distro '$Distro' is not available ($($probe.Text)). Install it with: wsl --install -d $Distro")
        }
        else {
            Add-Step 'WSL' 'ok' "distro $Distro"
            $uv = Invoke-Wsl @('--exec', '/bin/bash', '-c', '$HOME/.local/bin/uv --version')
            if ($uv.ExitCode -ne 0) {
                $problems.Add('uv is missing in WSL (setup-engine.sh needs it). Install it inside WSL with: curl -LsSf https://astral.sh/uv/install.sh | sh')
            }
            else {
                Add-Step 'uv' 'ok' "$($uv.Text) (WSL)"
            }
            $runEngine = Join-Path $RepoRoot 'engine\run-engine.sh'
            $runEngineWsl = ConvertTo-WslPath $runEngine
            $control = Invoke-Wsl @('--exec', '/bin/bash', $runEngineWsl, '--version')
            if ($control.ExitCode -ne 0 -or $control.Text -notmatch '^voxpop \S+') {
                $problems.Add("The 'control' Python environment is missing or does not match its lock ($($control.Text)). " +
                    'Build it inside WSL with: bash ' + (ConvertTo-WslPath (Join-Path $RepoRoot 'setup\setup-engine.sh')))
            }
            else {
                Add-Step 'control env' 'ok' "$($control.Text) (WSL)"
            }
            foreach ($tool in @('ffmpeg', 'ffprobe')) {
                $found = Invoke-Wsl @('--exec', '/bin/bash', '-c', "command -v $tool")
                if ($found.ExitCode -ne 0) {
                    $problems.Add("$tool is missing in WSL. Install it inside WSL with: sudo apt install ffmpeg")
                }
                else {
                    Add-Step $tool 'ok' "$($found.Text) (WSL)"
                }
            }
        }
    }

    $runEnginePath = Join-Path $RepoRoot 'engine\run-engine.sh'
    if (Test-Path -LiteralPath $runEnginePath) {
        if (Test-HasCarriageReturn $runEnginePath) {
            $problems.Add('engine\run-engine.sh contains a CR byte (a CRLF checkout breaks bash). Re-checkout it with LF line endings.')
        }
        else {
            Add-Step 'run-engine.sh' 'ok' 'no CR byte'
        }
    }
    else {
        $problems.Add("engine\run-engine.sh was not found; is this a complete VoxPop checkout?")
    }

    $chrome = Find-Chrome
    if (-not $chrome) {
        $problems.Add('Google Chrome is not installed; VoxPop opens in a Chrome app window. Get it from https://www.google.com/chrome/')
    }
    else {
        Add-Step 'Chrome' 'ok' $chrome
    }

    if ($SkipUi) {
        Add-Step 'Node.js' 'skipped' 'not needed with -SkipUi'
    }
    else {
        $node = Get-Command 'node.exe' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $npm = Get-Command 'npm.cmd' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $node -or -not $npm) {
            $problems.Add("Node.js with npm is needed to build the UI. Install the LTS from https://nodejs.org/ (or run with -SkipUi).")
        }
        else {
            $lines = New-Object 'System.Collections.Generic.List[string]'
            [void](Invoke-Captured -FilePath $node.Source -Arguments @('--version') -Lines $lines)
            $version = ($lines -join '').Trim()
            $major = 0
            $minor = 0
            if (-not ($version -match '^v(\d+)\.(\d+)') -or -not [int]::TryParse($Matches[1], [ref]$major) -or
                -not [int]::TryParse($Matches[2], [ref]$minor) -or $major -lt $MinNodeMajor -or
                ($major -eq $MinNodeMajor -and $minor -lt $MinNodeMinor)) {
                $problems.Add("Node.js $MinNodeMajor.$MinNodeMinor or newer is needed to build the UI; found '$version'. Install the LTS from https://nodejs.org/")
            }
            else {
                Add-Step 'Node.js' 'ok' "$version ($($node.Source))"
            }
        }
    }

    if (-not (Test-Path -LiteralPath $Csc)) {
        $problems.Add("The .NET Framework 4.8 C# compiler is missing ($Csc). Install the .NET Framework 4.8.")
    }
    else {
        Add-Step 'C# compiler' 'ok' $Csc
    }
    return ,$problems
}

function Test-HasCarriageReturn {
    param([Parameter(Mandatory = $true)][string]$Path)
    return ([System.IO.File]::ReadAllBytes($Path) -contains 13)
}

function Test-NewerThan {
    param([string]$Path, [string]$Reference)
    return (Get-Item -LiteralPath $Path).LastWriteTimeUtc -gt (Get-Item -LiteralPath $Reference).LastWriteTimeUtc
}

function Build-Ui {
    $manifest = Join-Path $UiDir 'package.json'
    if (-not (Test-Path -LiteralPath $manifest)) {
        throw "ui\package.json was not found; is this a complete VoxPop checkout?"
    }
    $npm = (Get-Command 'npm.cmd' -CommandType Application | Select-Object -First 1).Source
    $lock = Join-Path $UiDir 'package-lock.json'
    # npm writes node_modules\.package-lock.json after every successful install.
    $stamp = Join-Path $UiDir 'node_modules\.package-lock.json'
    Push-Location -LiteralPath $UiDir
    try {
        if (Test-Path -LiteralPath $lock) {
            $stale = $Force -or -not (Test-Path -LiteralPath $stamp) -or (Test-NewerThan $lock $stamp) -or (Test-NewerThan $manifest $stamp)
            if ($stale) {
                Invoke-Streamed -FilePath $npm -Arguments @('ci', '--no-audit', '--no-fund')
                $packages = 'npm ci'
            }
            else {
                Write-Host 'UI packages are up to date (node_modules is newer than package.json and package-lock.json).'
                $packages = 'packages up to date'
            }
        }
        else {
            Invoke-Streamed -FilePath $npm -Arguments @('install', '--no-audit', '--no-fund')
            $packages = 'npm install (no package-lock.json)'
        }
        Invoke-Streamed -FilePath $npm -Arguments @('run', 'build')
    }
    finally {
        Pop-Location
    }
    if (-not (Test-Path -LiteralPath (Join-Path $UiDir 'dist\index.html'))) {
        throw 'npm run build finished, but ui\dist\index.html does not exist.'
    }
    Add-Step 'UI' 'built' "$packages; npm run build -> ui\dist"
}

function Build-Launcher {
    <# The icon is generated by launcher\build.ps1 (single source of the make_icon.py call and compiler flags). #>
    $makeIcon = Join-Path $RepoRoot 'setup\make_icon.py'
    $regenerate = $Force -or -not (Test-Path -LiteralPath $IconPath) -or (Test-NewerThan $makeIcon $IconPath)
    $buildArgs = @{}
    if ($regenerate) {
        $buildArgs['RegenerateIcon'] = $true
    }
    & (Join-Path $LauncherDir 'build.ps1') @buildArgs
    if ($LASTEXITCODE -ne 0) {
        throw 'launcher\build.ps1 failed (output above).'
    }
    if ($regenerate) {
        Add-Step 'Icon' 'generated' $IconPath
    }
    else {
        Add-Step 'Icon' 'up to date' $IconPath
    }
    Add-Step 'Launcher' 'built' $LauncherExe
}

function New-VoxPopShortcut {
    <# Creates or updates a shortcut to the launcher. The icon comes from the exe itself (build.ps1 embeds the
       full multi-size .ico), so the shortcut keeps its icon even if assets\generated is cleaned. #>
    param([Parameter(Mandatory = $true)][string]$Path)
    $shell = New-Object -ComObject 'WScript.Shell'
    try {
        $link = $shell.CreateShortcut($Path)
        $link.TargetPath = $LauncherExe
        $link.Arguments = $(if ($Fake) { '--fake' } else { '' })
        $link.WorkingDirectory = $LauncherDir
        $link.IconLocation = "$LauncherExe,0"
        $link.Description = 'VoxPop: audiobooks and voice-model testing on your GPU'
        if ($Fake) { $link.Description += ' (fake engines)' }
        $link.WindowStyle = 1
        $link.Save()
    }
    finally {
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell)
    }
}

function Install-Shortcut {
    $desktop = [Environment]::GetFolderPath('Desktop')
    if (-not $desktop) {
        throw 'Windows did not report a Desktop folder for this user.'
    }
    $path = Join-Path $desktop 'VoxPop.lnk'
    $existed = Test-Path -LiteralPath $path
    New-VoxPopShortcut -Path $path
    if ($existed) {
        Add-Step 'Shortcut' 'updated' $path
    }
    else {
        Add-Step 'Shortcut' 'created' $path
    }
}

function Invoke-SelfTest {
    <# Runs VoxPop.exe --selftest (a winexe: Start-Process -Wait gives its exit code). #>
    $process = Start-Process -FilePath $LauncherExe -ArgumentList '--selftest' -Wait -PassThru
    if ($process.ExitCode -ne 0) {
        throw "VoxPop.exe --selftest failed with exit code $($process.ExitCode)."
    }
    Add-Step 'Self-test' 'passed' 'VoxPop.exe --selftest'
}

function Show-Summary {
    Write-Host ''
    Write-Host 'Summary'
    $script:Steps | Format-Table -AutoSize -Wrap | Out-String -Width 200 | ForEach-Object { Write-Host $_.TrimEnd() }
}

function Invoke-Install {
    Write-Host "VoxPop installer - $RepoRoot"
    Write-Host ''
    Write-Host 'Checking prerequisites...'
    $problems = Test-Prerequisites
    if ($problems.Count -gt 0) {
        Write-Host ''
        Write-Host 'Missing prerequisites:' -ForegroundColor Red
        foreach ($problem in $problems) {
            Write-Host "  - $problem" -ForegroundColor Red
        }
        throw "$($problems.Count) prerequisite(s) missing; nothing was changed."
    }

    if ($SkipUi) {
        if (Test-Path -LiteralPath (Join-Path $UiDir 'dist\index.html')) {
            Add-Step 'UI' 'skipped' 'using the existing ui\dist'
        }
        else {
            Add-Step 'UI' 'skipped' 'ui\dist is missing: the app will say "UI not built" until you run this without -SkipUi'
        }
    }
    else {
        Write-Host ''
        Write-Host 'Building the UI...'
        Build-Ui
    }

    Write-Host ''
    Write-Host 'Building the launcher...'
    Build-Launcher

    if ($SkipShortcut) {
        Add-Step 'Shortcut' 'skipped' '-SkipShortcut'
    }
    else {
        Install-Shortcut
    }

    if ($SkipSelfTest) {
        Add-Step 'Self-test' 'skipped' '-SkipSelfTest'
    }
    else {
        Write-Host ''
        Write-Host 'Running the launcher self-test...'
        Invoke-SelfTest
    }
}

# Dot-sourcing (". .\install.ps1") only defines the functions, so they can be exercised on their own.
if ($MyInvocation.InvocationName -eq '.') {
    return
}

try {
    Invoke-Install
}
catch {
    Add-Step 'FAILED' 'error' $_.Exception.Message
    Show-Summary
    Write-Host ''
    Write-Host "INSTALL FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
Show-Summary
Write-Host ''
if ($SkipShortcut) {
    Write-Host "VoxPop is installed. Start it with $LauncherExe"
}
else {
    Write-Host 'VoxPop is installed. Start it from the VoxPop icon on your desktop.'
}
exit 0
