# Machine baseline, 2026-12-10

Read-only checks of this machine (SPEC §17.2, PLAN §5.4), made by `tools/gpu_window.py machine-baseline`: no CUDA context, no GPU lease, and nothing downloaded, installed or changed. Each check keeps its command and its raw output, through the redaction filter (SPEC §5.4.4). A check that couldn't run is `not_measurable`, with the reason (PLAN §6 Rule 3).

- Measured at 2026-12-10T11:42:15.496Z (UTC).
- 30 checks: 29 measured, 1 `not_measurable`.
- Model cache: `/home/david/.local/share/voxpop/models`.

## Summary

| # | Check | Result |
|---|---|---|
| 1 | Windows build, WSL version, `.wslconfig` | measured (3 of 3) |
| 2 | GPU and driver | measured (2 of 2) |
| 3 | Display-driver events | measured (2 of 2) |
| 4 | Live kernel reports | measured (1 of 1) |
| 5 | Disk | measured (2 of 2) |
| 6 | Ports | measured (2 of 2) |
| 7 | CUDA sysmem fallback policy | `not_measurable`: no command reads it, and the owner's reading wasn't given (machine-baseline --sysmem-fallback TEXT) |
| 8 | WSL | measured (5 of 5) |
| 9 | GPU from WSL | measured (1 of 1) |
| 10 | Toolkits | measured (5 of 5); `cuda-*` toolkits in /usr/local: cuda-12, cuda-12.8, cuda-13, cuda-13.3; `/usr/local/cuda-12.8`: present |
| 11 | Tools | measured (2 of 2) |
| 12 | Kernel log | measured (3 of 3) |
| 13 | Model cache | measured (1 of 1) |

## 1. Windows build, WSL version, `.wslconfig`

§17.2 asks for: `Get-CimInstance Win32_OperatingSystem`; `wsl.exe --version`; read `%USERPROFILE%\.wslconfig`.

### Get-CimInstance Win32_OperatingSystem

```powershell
$o = Get-CimInstance Win32_OperatingSystem
$cv = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
'Caption                : ' + $o.Caption
'Version                : ' + $o.Version
'BuildNumber            : ' + $o.BuildNumber + '.' + $cv.UBR
'DisplayVersion         : ' + $cv.DisplayVersion
'OSArchitecture         : ' + $o.OSArchitecture
'LastBootUpTime (UTC)   : ' + $o.LastBootUpTime.ToUniversalTime().ToString('s')
'TotalVisibleMemorySize : ' + $o.TotalVisibleMemorySize + ' KiB'
'FreePhysicalMemory     : ' + $o.FreePhysicalMemory + ' KiB'
```

Output:

```text
Caption                : Microsoft Windows 11 Home
Version                : 10.0.26200
BuildNumber            : 26200.9974
DisplayVersion         : 25H2
OSArchitecture         : 64-bit
LastBootUpTime (UTC)   : 2026-11-22T10:53:11
TotalVisibleMemorySize : 33167644 KiB
FreePhysicalMemory     : 10804304 KiB
```

### wsl.exe --version

```sh
wsl.exe --version
```

Output:

```text
WSL version: 2.7.8.0
Kernel version: 6.18.33.1-1
WSLg version: 1.0.73.2
MSRDC version: 1.2.6676
Direct3D version: 1.611.1-81528511
DXCore version: 10.0.26100.1-240331-1435.ge-release
Windows version: 10.0.26200.9974
```

### %USERPROFILE%\.wslconfig

```powershell
$p = Join-Path $env:USERPROFILE '.wslconfig'
if (Test-Path -LiteralPath $p) {
    '# ' + $p
    Get-Content -LiteralPath $p -Raw
} else {
    '(no file at ' + $p + ': WSL''s defaults apply)'
}
```

Output:

```text
# C:\Users\david\.wslconfig
# WSL2 resource limits.
#
# Created so vLLM can load a 23.4GB model. WSL2 defaults to roughly half of host
# RAM (15GB of the 32GB here), and vLLM stages model weights through system RAM
# on the way to the GPU -- the engine was OOM-killed mid-load at the default.
#
# 28GB, raised from 24GB after the engine pinned the VM at its 24GB ceiling
# mid-load and stopped responding. vLLM stages 23.4GB of weights through host
# RAM on the way to the GPU, so the cap has to clear that with room to work.
#
# This leaves ~4GB for Windows, which is genuinely tight: close ComfyUI, Chrome
# and anything else large while the model loads. The cap is a ceiling, not a
# reservation -- Windows gets the memory back when WSL is idle or shut down --
# but during load WSL will actually take it.
#
# If Windows starts swapping badly, drop back to 24GB and use a smaller model
# instead; a 27B at NVFP4 is close to the limit of a 32GB-RAM machine.
[wsl2]
memory=28GB
swap=16GB

# Never auto-terminate the VM. WSL2 shuts it down shortly after the last
# wsl.exe client detaches -- systemd being PID 1 does not prevent it -- which
# was killing the model server ~25s after every start, with journalctl showing
# a clean "Stopping ..." and then a fresh boot. -1 disables that timeout, so a
# service started deliberately stays up until it is stopped or `wsl --shutdown`.
vmIdleTimeout=-1

# NOTE: autoMemoryReclaim was removed -- this WSL build rejects it with
# "Unknown key 'wsl2.autoMemoryReclaim'". Memory is released when the VM is shut
# down (wsl --shutdown), which is also what releases GPU memory held by a
# crashed process.
```


## 2. GPU and driver

§17.2 asks for: `nvidia-smi.exe -q`; `nvidia-smi.exe --query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw,clocks.sm,clocks.mem --format=csv`.

### nvidia-smi.exe -q

```sh
nvidia-smi.exe -q
```

Output:

```text

==============NVSMI LOG==============

Timestamp                                              : Thu Dec 10 11:42:18 2026
Driver Version                                         : 610.62 [Deprecated; will be removed in CUDA 14.0. Use KMD Version instead]
CUDA Version                                           : 13.3 [Deprecated; will be removed in CUDA 14.0. Use CUDA UMD Version instead]
KMD Version                                            : 610.62
CUDA UMD Version                                       : 13.3

Attached GPUs                                          : 1
GPU 00000000:01:00.0
    Product Name                                       : NVIDIA GeForce RTX 5090
    Product Brand                                      : GeForce
    Product Architecture                               : Blackwell
    Display Mode                                       : Requested functionality has been deprecated
    Display Attached                                   : Yes
    Display Active                                     : Disabled
    Persistence Mode                                   : N/A
    Addressing Mode                                    : N/A
    MIG Mode
        Current                                        : N/A
        Pending                                        : N/A
    Accounting Mode                                    : Disabled
    Accounting Mode Buffer Size                        : 4000
    Driver Model
        Current                                        : WDDM
        Pending                                        : WDDM
    Serial Number                                      : 0
    GPU UUID                                           : GPU-d1526bbf-ad69-cac8-a5cd-6cdc5e2117d4
    GPU PDI                                            : 0x772024ae0b17c071
    Minor Number                                       : N/A
    VBIOS Version                                      : 98.02.2e.40.6c
    MultiGPU Board                                     : No
    Board ID                                           : 0x100
    Board Part Number                                  : N/A
    GPU Part Number                                    : 2B85-300-A1
    FRU Part Number                                    : N/A
    Platform Info
        Chassis Serial Number                          : 
        Slot Number                                    : 0
        Tray Index                                     : 0
        Host ID                                        : 1
        Peer Type                                      : Direct Connected
        Module Id                                      : 1
        GPU Fabric GUID                                : 0x0000000000000000
    Inforom Version
        Image Version                                  : G005.0000.98.01
        OEM Object                                     : 2.1
        ECC Object                                     : N/A
        Power Management Object                        : N/A
    Inforom BBX Object Flush
        Latest Timestamp                               : N/A
        Latest Duration                                : N/A
    Inforom Time Data
        Time Run                                       : N/A
    GPU Operation Mode
        Current                                        : N/A
        Pending                                        : N/A
    GPU C2C Mode                                       : Disabled
    GPU Virtualization Mode
        Virtualization Mode                            : None
        Host VGPU Mode                                 : N/A
        vGPU Heterogeneous Mode                        : N/A
    GPU Recovery Action                                : None
    GSP Firmware Version                               : N/A
    IBMNPU
        Relaxed Ordering Mode                          : N/A
    PCI
        Bus                                            : 0x01
        Device                                         : 0x00
        Domain                                         : 0x0000
        Device Id                                      : 0x2B8510DE
        Bus Id                                         : 00000000:01:00.0
        Sub System Id                                  : 0xA7611025
        GPU Link Info
            PCIe Generation
                Max                                    : 4
                Current                                : 1
                Device Current                         : 1
                Device Max                             : 5
                Host Max                               : 4
            Link Width
                Max                                    : 16x
                Current                                : 16x
        Bridge Chip
            Type                                       : N/A
            Firmware                                   : N/A
        Replays Since Reset                            : 0
        Replay Number Rollovers                        : 0
        Tx Throughput                                  : 182 KB/s
        Rx Throughput                                  : 953 KB/s
        Atomic Caps Outbound                           : N/A
        Atomic Caps Inbound                            : FETCHADD_32 FETCHADD_64 SWAP_32 SWAP_64 CAS_32 CAS_64 
    Fan Speed                                          : 30 %
    Performance State                                  : P8
    Clocks Event Reasons
        Idle                                           : Not Active
        Applications Clocks Setting                    : Not Active
        SW Power Cap                                   : Not Active
        HW Slowdown                                    : Not Active
            HW Thermal Slowdown                        : Not Active
            HW Power Brake Slowdown                    : Not Active
        Sync Boost                                     : Not Active
        SW Thermal Slowdown                            : Not Active
        Display Clock Setting                          : Not Active
    Clocks Event Reasons Counters
        SW Power Capping                               : 217643 us
        Sync Boost                                     : 0 us
        SW Thermal Slowdown                            : 0 us
        HW Thermal Slowdown                            : 0 us
        HW Power Braking                               : 0 us
    Sparse Operation Mode                              : N/A
    FB Memory Usage
        Total                                          : 32607 MiB
        Reserved                                       : 420 MiB
        Used                                           : 3387 MiB
        Free                                           : 28801 MiB
    BAR1 Memory Usage
        Total                                          : 32768 MiB
        Used                                           : 32739 MiB
        Free                                           : 29 MiB
    Conf Compute Protected Memory Usage
        Total                                          : N/A
        Used                                           : N/A
        Free                                           : N/A
    Compute Mode                                       : Default
    Utilization
        GPU                                            : 0 %
        Memory                                         : 0 %
        Encoder                                        : 0 %
        Decoder                                        : 0 %
        JPEG                                           : 0 %
        OFA                                            : 0 %
    Encoder Stats
        Active Sessions                                : 0
        Average FPS                                    : 0
        Average Latency                                : 0
    FBC Stats
        Active Sessions                                : 0
        Average FPS                                    : 0
        Average Latency                                : 0
    DRAM Encryption Mode
        Current                                        : Disabled
        Pending                                        : Disabled
    ECC Mode
        Current                                        : N/A
        Pending                                        : N/A
    ECC Errors
        Volatile
            SRAM Correctable                           : N/A
            SRAM Uncorrectable Parity                  : N/A
            SRAM Uncorrectable SEC-DED                 : N/A
            DRAM Correctable                           : N/A
            DRAM Uncorrectable                         : N/A
        Aggregate
            SRAM Correctable                           : N/A
            SRAM Uncorrectable Parity                  : N/A
            SRAM Uncorrectable SEC-DED                 : N/A
            DRAM Correctable                           : N/A
            DRAM Uncorrectable                         : N/A
            SRAM Threshold Exceeded                    : N/A
        Aggregate Uncorrectable SRAM Sources
            SRAM L2                                    : N/A
            SRAM SM                                    : N/A
            SRAM Microcontroller                       : N/A
            SRAM PCIE                                  : N/A
            SRAM Other                                 : N/A
        Channel Repair Pending                         : No
        TPC Repair Pending                             : No
        Unrepairable Memory                            : N/A
    Retired Pages
        Single Bit ECC                                 : N/A
        Double Bit ECC                                 : N/A
        Pending Page Blacklist                         : N/A
    Remapped Rows                                      : N/A
    Temperature
        GPU Current Temp                               : 24 C
        GPU Current T.Limit Temp                       : 66 C
        GPU Shutdown T.Limit Temp Specification        : -5 C
        GPU Slowdown T.Limit Temp Specification        : -2 C
        GPU Max Operating T.Limit Temp Specification   : 0 C
        GPU Target Temperature Specification           : N/A
        Memory Current Temp                            : N/A
        Memory Max Operating T.Limit Temp Specification: N/A
    GPU Power Readings
        Average Power Draw                             : 31.40 W
        Instantaneous Power Draw                       : 32.15 W
        GPU Ceiling Power Limit
            Current Power Limit                        : 575.00 W
            Requested Power Limit                      : 575.00 W
            Default Power Limit                        : 575.00 W
        GPU Base Power
            Current Base Power                         : N/A
            Requested Base Power                       : N/A
            Default Base Power                         : N/A
        Min Power Limit                                : 400.00 W
        Max Power Limit                                : 600.00 W
    GPU Memory Power Readings 
        Average Power Draw                             : N/A
        Instantaneous Power Draw                       : N/A
    Module Power Readings
        Average Power Draw                             : N/A
        Instantaneous Power Draw                       : N/A
        Current Power Limit                            : N/A
        Requested Power Limit                          : N/A
        Default Power Limit                            : N/A
        Min Power Limit                                : N/A
        Max Power Limit                                : N/A
    Power Smoothing                                    : N/A
    Workload Power Profiles
        Requested Profiles                             : N/A
        Enforced Profiles                              : N/A
    EDPp Multiplier                                    : N/A
    Clocks
        Graphics                                       : 420 MHz
        SM                                             : 420 MHz
        Memory                                         : 405 MHz
        Video                                          : 712 MHz
    Applications Clocks
        Graphics                                       : Requested functionality has been deprecated
        Memory                                         : Requested functionality has been deprecated
    Default Applications Clocks
        Graphics                                       : Requested functionality has been deprecated
        Memory                                         : Requested functionality has been deprecated
    Deferred Clocks
        Memory                                         : N/A
    Max Clocks
        Graphics                                       : 3090 MHz
        SM                                             : 3090 MHz
        Memory                                         : 14001 MHz
        Video                                          : 3090 MHz
    Max Customer Boost Clocks
        Graphics                                       : N/A
    Clock Policy
        Auto Boost                                     : N/A
        Auto Boost Default                             : N/A
    Fabric
        State                                          : N/A
        Status                                         : N/A
        CliqueId                                       : N/A
        ClusterUUID                                    : N/A
        Health
            Summary                                    : N/A
            Bandwidth                                  : N/A
            Route Recovery in progress                 : N/A
            Route Unhealthy                            : N/A
            Access Timeout Recovery                    : N/A
            Incorrect Configuration                    : N/A
            Partition Assigned                         : N/A
    Processes
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 4
            Type                          : C+G
            Name                          : 
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 1836
            Type                          : C+G
            Name                          : C:\Windows\System32\dwm.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 10476
            Type                          : C+G
            Name                          : C:\Windows\explorer.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 11584
            Type                          : C+G
            Name                          : C:\Program Files\Google\Chrome\Application\chrome.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 12584
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\MicrosoftWindows.Client.CBS_cw5n1h2txyewy\CrossDeviceResume.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 12624
            Type                          : C+G
            Name                          : C:\Program Files\Google\Chrome\Application\chrome.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 15416
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\MicrosoftWindows.Client.CBS_cw5n1h2txyewy\SearchHost.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 15432
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\Microsoft.Windows.StartMenuExperienceHost_cw5n1h2txyewy\StartMenuExperienceHost.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 17780
            Type                          : C+G
            Name                          : C:\Program Files\Common Files\microsoft shared\ink\TabTip.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 18424
            Type                          : C+G
            Name                          : C:\Program Files (x86)\Microsoft\EdgeWebView\Application\157.0.4341.60\msedgewebview2.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 21712
            Type                          : C+G
            Name                          : C:\Program Files\WindowsApps\5319275A.WhatsAppDesktop_2.2645.101.0_x64__cv1g1gvanyjgm\WhatsApp.Root.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 24692
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\MicrosoftWindows.Client.CBS_cw5n1h2txyewy\TextInputHost.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 25980
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\ShellExperienceHost_cw5n1h2txyewy\ShellExperienceHost.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 26192
            Type                          : C+G
            Name                          : C:\Users\david\AppData\Local\Programs\Microsoft VS Code\Code.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 31156
            Type                          : C+G
            Name                          : C:\Program Files (x86)\Microsoft\EdgeWebView\Application\157.0.4341.60\msedgewebview2.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 56652
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\Windows.PrintDialog_cw5n1h2txyewy\PrintDialog.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 85416
            Type                          : C+G
            Name                          : C:\Windows\SystemApps\Microsoft.Windows.AppRep.ChxApp_cw5n1h2txyewy\CHXSmartScreen.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 130328
            Type                          : C+G
            Name                          : C:\Program Files\Notepad++\notepad++.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 201152
            Type                          : C+G
            Name                          : C:\Program Files\NVIDIA Corporation\NVIDIA app\CEF\NVIDIA Overlay.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 257704
            Type                          : C+G
            Name                          : C:\Windows\System32\ShellHost.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 285936
            Type                          : C+G
            Name                          : C:\Program Files\WindowsApps\AdobeSystemsIncorporated.AdobePhotoshopExpress_6.11.11.0_x64__mtcwf2zmmt10c\PSExpressCore.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 320396
            Type                          : C+G
            Name                          : C:\Program Files\Google\Play Games Services\26.11.578.0\Service\GooglePlayGamesServices.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 402772
            Type                          : C+G
            Name                          : C:\Program Files\NVIDIA Corporation\NVIDIA app\CEF\NVIDIA Overlay.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 427372
            Type                          : C
            Name                          : C:\Users\david\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 432316
            Type                          : C+G
            Name                          : C:\Program Files\WindowsApps\Microsoft.YourPhone_1.26102.184.0_x64__8wekyb3d8bbwe\PhoneExperienceHost.exe
            Used GPU Memory               : Not available in WDDM driver model
        GPU instance ID                   : N/A
        Compute instance ID               : N/A
        Process ID                        : 432992
            Type                          : C+G
            Name                          : C:\Program Files (x86)\Dropbox\Client\Dropbox.exe
            Used GPU Memory               : Not available in WDDM driver model
    Capabilities
        EGM                                            : disabled
```

### nvidia-smi.exe --query-gpu

```sh
nvidia-smi.exe --query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw,clocks.sm,clocks.mem --format=csv
```

Output:

```text
name, driver_version, memory.total [MiB], memory.used [MiB], utilization.gpu [%], temperature.gpu, power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz]
NVIDIA GeForce RTX 5090, 610.62, 32607 MiB, 3387 MiB, 0 %, 24, 31.40 W, 420 MHz, 405 MHz
```


## 3. Display-driver events

§17.2 asks for: `Get-WinEvent` on the System log for providers `nvlddmkm` and `Display` (TDR 4101 and others), and Application `LiveKernelEvent` entries, for 180 days.

### Get-WinEvent: System log, nvlddmkm and Display

```powershell
$since = (Get-Date).AddDays(-180)
$all = @()
foreach ($p in @('nvlddmkm', 'Display')) {
    try {
        $all += @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = $p; StartTime = $since } -ErrorAction Stop)
    } catch {
        if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { 'provider ' + $p + ': ' + $_.Exception.Message }
    }
}
$all = @($all | Sort-Object TimeCreated -Descending)
'{0} events from providers nvlddmkm and Display in the System log since {1}' -f $all.Count, $since.ToUniversalTime().ToString('yyyy-MM-dd')
$all | Group-Object ProviderName, Id | Sort-Object Count -Descending | ForEach-Object { '  {0,6} x {1}' -f $_.Count, $_.Name }
$all | Select-Object -First 200 | ForEach-Object {
    $e = $_
    $m = ''
    if ($e.Message) { $m = ($e.Message -split '\r?\n')[0] }
    elseif ($e.Properties) { $m = (@($e.Properties | ForEach-Object { [string]$_.Value }) -join ' / ') -replace '\s+', ' ' }
    if (-not $m) { $m = '(no message text)' }
    if ($m.Length -gt 200) { $m = $m.Substring(0, 200) + '...' }
    '{0}Z  {1,-9} {2,5}  {3,-11} {4}' -f $e.TimeCreated.ToUniversalTime().ToString('s'), $e.ProviderName, $e.Id, $e.LevelDisplayName, $m
}
if ($all.Count -gt 200) { '(+{0} older events not listed)' -f ($all.Count - 200) }
```

Output:

```text
584 events from providers nvlddmkm and Display in the System log since 2026-06-13
     511 x nvlddmkm, 13
      72 x nvlddmkm, 153
       1 x nvlddmkm, 14
2026-09-25T11:34:22Z  nvlddmkm    153  Error       \Device\00000106 / Error occurred on GPUID: 100 / 0 0 0 0 2 0 48 0 0 0 0 0 153 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:04Z  nvlddmkm    153  Error       \Device\00000121 / Error occurred on GPUID: 100 / 0 0 0 0 2 0 48 0 0 0 0 0 153 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 6, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x55b730=0xb070020 0x55b734=0x4 0x55b728=0x1c81fb60 0x55b72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 6, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 7, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x55b7b0=0xb040020 0x55b7b4=0x4 0x55b7a8=0x1c81fb60 0x55b7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 6, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 5, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x55a730=0xb0a0020 0x55a734=0x4 0x55a728=0x1c81fb60 0x55a72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 5, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 6, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x55a7b0=0xb240020 0x55a7b4=0x4 0x55a7a8=0x1c81fb60 0x55a7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 7, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 0, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x565730=0xb050020 0x565734=0x4 0x565728=0x1c81fb60 0x56572c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 0, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 1, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5657b0=0xb070020 0x5657b4=0x4 0x5657a8=0x1c81fb60 0x5657ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 0, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 7, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x55c730=0xb010020 0x55c734=0x4 0x55c728=0x1c81fb60 0x55c72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 7, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 0, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x55c7b0=0xb010020 0x55c7b4=0x4 0x55c7a8=0x1c81fb60 0x55c7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 2, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 2, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5577b0=0xb060020 0x5577b4=0x4 0x5577a8=0x1c81fb60 0x5577ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 3, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 3, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x557730=0xb050020 0x557734=0x4 0x557728=0x1c81fb60 0x55772c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 1, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 1, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5567b0=0xb070020 0x5567b4=0x4 0x5567a8=0x1c81fb60 0x5567ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 2, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 2, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x558730=0xb040020 0x558734=0x4 0x558728=0x1c81fb60 0x55872c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 4, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 4, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5597b0=0xb050020 0x5597b4=0x4 0x5597a8=0x1c81fb60 0x5597ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 5, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 5, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x559730=0xb040020 0x559734=0x4 0x559728=0x1c81fb60 0x55972c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 3, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 3, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5587b0=0xb040020 0x5587b4=0x4 0x5587a8=0x1c81fb60 0x5587ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 4, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 4, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 1, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x56b730=0xb030020 0x56b734=0x4 0x56b728=0x1c81fb60 0x56b72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 6, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 6, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x56b7b0=0xb010020 0x56b7b4=0x4 0x56b7a8=0x1c81fb60 0x56b7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 6, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 6, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x56a730=0xb050020 0x56a734=0x4 0x56a728=0x1c81fb60 0x56a72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 5, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 5, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x56a7b0=0xb050020 0x56a7b4=0x4 0x56a7a8=0x1c81fb60 0x56a7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 5, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 7, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x575730=0xb0b0020 0x575734=0x4 0x575728=0x1c81fb60 0x57572c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 7, TPC 0, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 7, TPC 0, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5757b0=0xb0a0020 0x5757b4=0x4 0x5757a8=0x1c81fb60 0x5757ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 7, TPC 0, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 7, TPC 0, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x56c730=0xb050020 0x56c734=0x4 0x56c728=0x1c81fb60 0x56c72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 7, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 7, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x56c7b0=0xb020020 0x56c7b4=0x4 0x56c7a8=0x1c81fb60 0x56c7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 7, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 2, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x567730=0xb030020 0x567734=0x4 0x567728=0x1c81fb60 0x56772c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 2, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 3, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5677b0=0xb000020 0x5677b4=0x4 0x5677a8=0x1c81fb60 0x5677ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 2, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 1, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x566730=0xb050020 0x566734=0x4 0x566728=0x1c81fb60 0x56672c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 1, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 2, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5667b0=0xb050020 0x5667b4=0x4 0x5667a8=0x1c81fb60 0x5667ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 3, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 4, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x569730=0xb010020 0x569734=0x4 0x569728=0x1c81fb60 0x56972c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 4, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 5, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5697b0=0xb020020 0x5697b4=0x4 0x5697a8=0x1c81fb60 0x5697ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 4, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 3, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x568730=0xb060020 0x568734=0x4 0x568728=0x1c81fb60 0x56872c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 6, TPC 3, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 6, TPC 4, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5687b0=0xb070020 0x5687b4=0x4 0x5687a8=0x1c81fb60 0x5687ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 7, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x53b7b0=0xb020020 0x53b7b4=0x4 0x53b7a8=0x1c81fb60 0x53b7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 7, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 7, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x53c730=0xb060020 0x53c734=0x4 0x53c728=0x1c81fb60 0x53c72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 6, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 6, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x53a7b0=0xb040020 0x53a7b4=0x4 0x53a7a8=0x1c81fb60 0x53a7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 6, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 6, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x53b730=0xb020020 0x53b734=0x4 0x53b728=0x1c81fb60 0x53b72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 7, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 1, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5457b0=0xb0b0020 0x5457b4=0x4 0x5457a8=0x1c81fb60 0x5457ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 1, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 1, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x546730=0xb010020 0x546734=0x4 0x546728=0x1c81fb60 0x54672c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 0, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 0, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x53c7b0=0xb0a0020 0x53c7b4=0x4 0x53c7a8=0x1c81fb60 0x53c7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 0, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 0, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x545730=0xb080020 0x545734=0x4 0x545728=0x1c81fb60 0x54572c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 3, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 3, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x538730=0xb020020 0x538734=0x4 0x538728=0x1c81fb60 0x53872c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 3, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 3, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5377b0=0xb020020 0x5377b4=0x4 0x5377a8=0x1c81fb60 0x5377ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 2, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 2, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x537730=0xb020020 0x537734=0x4 0x537728=0x1c81fb60 0x53772c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 2, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 2, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5387b0=0xb000020 0x5387b4=0x4 0x5387a8=0x1c81fb60 0x5387ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 5, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 5, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x53a730=0xb060020 0x53a734=0x4 0x53a728=0x1c81fb60 0x53a72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 5, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 5, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5397b0=0xb030020 0x5397b4=0x4 0x5397a8=0x1c81fb60 0x5397ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 4, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 4, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x539730=0xb030020 0x539734=0x4 0x539728=0x1c81fb60 0x53972c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 3, TPC 4, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 3, TPC 4, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 1, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x54b7b0=0xb060020 0x54b7b4=0x4 0x54b7a8=0x1c81fb60 0x54b7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 6, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 7, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x54c730=0xb000020 0x54c734=0x4 0x54c728=0x1c81fb60 0x54c72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 7, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 6, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x54a7b0=0xb010020 0x54a7b4=0x4 0x54a7a8=0x1c81fb60 0x54a7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 5, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 6, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x54b730=0xb040020 0x54b734=0x4 0x54b728=0x1c81fb60 0x54b72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 6, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 7, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5557b0=0xb050020 0x5557b4=0x4 0x5557a8=0x1c81fb60 0x5557ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 0, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 1, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x556730=0xb050020 0x556734=0x4 0x556728=0x1c81fb60 0x55672c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 1, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 0, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x54c7b0=0xb000020 0x54c7b4=0x4 0x54c7a8=0x1c81fb60 0x54c7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 7, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 5, TPC 0, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x555730=0xb070020 0x555734=0x4 0x555728=0x1c81fb60 0x55572c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 5, TPC 0, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 3, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5477b0=0xb070020 0x5477b4=0x4 0x5477a8=0x1c81fb60 0x5477ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 3, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 3, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x548730=0xb010020 0x548734=0x4 0x548728=0x1c81fb60 0x54872c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 2, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 2, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5467b0=0xb000020 0x5467b4=0x4 0x5467a8=0x1c81fb60 0x5467ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 2, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 2, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x547730=0xb070020 0x547734=0x4 0x547728=0x1c81fb60 0x54772c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 3, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 5, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5497b0=0xb020020 0x5497b4=0x4 0x5497a8=0x1c81fb60 0x5497ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 5, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 5, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x54a730=0xb000020 0x54a734=0x4 0x54a728=0x1c81fb60 0x54a72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 4, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 4, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5487b0=0xb030020 0x5487b4=0x4 0x5487a8=0x1c81fb60 0x5487ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 4, TPC 4, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 4, TPC 4, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x549730=0xb030020 0x549734=0x4 0x549728=0x1c81fb60 0x54972c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 9, TPC 5, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x59a730=0xb060020 0x59a734=0x4 0x59a728=0x1c81fb60 0x59a72c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 9, TPC 5, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 9, TPC 6, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x59a7b0=0xb060020 0x59a7b4=0x4 0x59a7a8=0x1c81fb60 0x59a7ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 9, TPC 5, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 9, TPC 4, SM 1): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x599730=0xb020020 0x599734=0x4 0x599728=0x1c81fb60 0x59972c=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 9, TPC 4, SM 1): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Warp Exception on (GPC 9, TPC 5, SM 0): MMU NACK Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics Exception: ESR 0x5997b0=0xb000020 0x5997b4=0x4 0x5997a8=0x1c81fb60 0x5997ac=0x1174 / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
2026-07-11T18:10:03Z  nvlddmkm     13  Error       \Device\00000121 / Graphics SM Global Exception on (GPC 9, TPC 6, SM 0): Multiple Warp Errors / 0 0 0 0 2 0 48 0 0 0 0 0 13 0 170 192 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
(+384 older events not listed)
```

### Get-WinEvent: Application log, LiveKernelEvent

```powershell
$since = (Get-Date).AddDays(-180)
$ev = @()
try {
    $ev = @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'Windows Error Reporting'; StartTime = $since } -ErrorAction Stop | Where-Object { $_.Message -match 'LiveKernelEvent' })
} catch {
    if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$rows = @(foreach ($e in $ev) {
    $code = '?'
    if ($e.Message -match 'P1:\s*(\S+)') { $code = $Matches[1] }
    [pscustomobject]@{ Time = $e.TimeCreated.ToUniversalTime(); Code = $code; Id = $e.Id }
})
'{0} LiveKernelEvent entries from Windows Error Reporting in the Application log since {1}' -f $rows.Count, $since.ToUniversalTime().ToString('yyyy-MM-dd')
$rows | Group-Object Code | Sort-Object Count -Descending | ForEach-Object {
    $times = @($_.Group | ForEach-Object { $_.Time } | Sort-Object)
    '  P1 {0,-8} {1,6} x  first {2}Z  last {3}Z' -f $_.Name, $_.Count, $times[0].ToString('s'), $times[-1].ToString('s')
}
$rows | Sort-Object Time -Descending | Select-Object -First 200 | ForEach-Object {
    '{0}Z  event {1}  P1 {2}' -f $_.Time.ToString('s'), $_.Id, $_.Code
}
if ($rows.Count -gt 200) { '(+{0} older entries not listed)' -f ($rows.Count - 200) }
```

Output:

```text
5471 LiveKernelEvent entries from Windows Error Reporting in the Application log since 2026-06-13
  P1 193        3695 x  first 2026-08-06T12:21:21Z  last 2026-12-10T08:28:14Z
  P1 117         888 x  first 2026-08-06T12:21:21Z  last 2026-12-10T08:28:13Z
  P1 41a2        888 x  first 2026-08-06T12:21:21Z  last 2026-12-10T08:28:13Z
2026-12-10T08:28:14Z  event 1001  P1 193
2026-12-10T08:28:14Z  event 1001  P1 193
2026-12-10T08:28:13Z  event 1001  P1 41a2
2026-12-10T08:28:13Z  event 1001  P1 193
2026-12-10T08:28:13Z  event 1001  P1 117
2026-12-10T08:28:13Z  event 1001  P1 193
2026-12-10T08:28:13Z  event 1001  P1 193
2026-12-10T04:40:01Z  event 1001  P1 193
2026-12-10T04:40:01Z  event 1001  P1 193
2026-12-10T04:40:00Z  event 1001  P1 41a2
2026-12-10T04:40:00Z  event 1001  P1 193
2026-12-10T04:40:00Z  event 1001  P1 117
2026-12-10T04:40:00Z  event 1001  P1 193
2026-12-10T04:40:00Z  event 1001  P1 193
2026-12-10T00:10:52Z  event 1001  P1 193
2026-12-10T00:10:52Z  event 1001  P1 193
2026-12-10T00:10:52Z  event 1001  P1 41a2
2026-12-10T00:10:52Z  event 1001  P1 193
2026-12-10T00:10:51Z  event 1001  P1 117
2026-12-10T00:10:51Z  event 1001  P1 193
2026-12-10T00:10:51Z  event 1001  P1 193
2026-12-09T20:48:50Z  event 1001  P1 193
2026-12-09T20:48:49Z  event 1001  P1 193
2026-12-09T20:48:49Z  event 1001  P1 41a2
2026-12-09T20:48:49Z  event 1001  P1 193
2026-12-09T20:48:49Z  event 1001  P1 117
2026-12-09T20:48:49Z  event 1001  P1 193
2026-12-09T20:48:49Z  event 1001  P1 193
2026-12-09T20:38:10Z  event 1001  P1 193
2026-12-09T20:38:09Z  event 1001  P1 193
2026-12-09T20:38:09Z  event 1001  P1 41a2
2026-12-09T20:38:09Z  event 1001  P1 193
2026-12-09T20:38:09Z  event 1001  P1 117
2026-12-09T20:38:09Z  event 1001  P1 193
2026-12-09T20:38:09Z  event 1001  P1 193
2026-12-09T20:38:06Z  event 1001  P1 193
2026-12-09T20:38:06Z  event 1001  P1 193
2026-12-09T20:38:06Z  event 1001  P1 41a2
2026-12-09T20:38:06Z  event 1001  P1 193
2026-12-09T20:38:06Z  event 1001  P1 117
2026-12-09T20:38:06Z  event 1001  P1 193
2026-12-09T20:38:06Z  event 1001  P1 193
2026-12-09T20:37:57Z  event 1001  P1 193
2026-12-09T20:37:57Z  event 1001  P1 193
2026-12-09T20:37:57Z  event 1001  P1 41a2
2026-12-09T20:37:56Z  event 1001  P1 193
2026-12-09T20:37:56Z  event 1001  P1 117
2026-12-09T20:37:56Z  event 1001  P1 193
2026-12-09T20:37:56Z  event 1001  P1 193
2026-12-09T16:35:05Z  event 1001  P1 193
2026-12-09T16:35:05Z  event 1001  P1 193
2026-12-09T16:35:05Z  event 1001  P1 41a2
2026-12-09T16:35:05Z  event 1001  P1 193
2026-12-09T16:35:05Z  event 1001  P1 117
2026-12-09T16:35:05Z  event 1001  P1 193
2026-12-09T16:35:05Z  event 1001  P1 193
2026-12-09T12:38:40Z  event 1001  P1 193
2026-12-09T12:38:40Z  event 1001  P1 193
2026-12-09T12:38:40Z  event 1001  P1 41a2
2026-12-09T12:38:40Z  event 1001  P1 193
2026-12-09T12:38:40Z  event 1001  P1 117
2026-12-09T12:38:40Z  event 1001  P1 193
2026-12-09T12:38:40Z  event 1001  P1 193
2026-12-09T08:42:11Z  event 1001  P1 193
2026-12-09T08:42:11Z  event 1001  P1 193
2026-12-09T08:42:11Z  event 1001  P1 41a2
2026-12-09T08:42:11Z  event 1001  P1 193
2026-12-09T08:42:11Z  event 1001  P1 117
2026-12-09T08:42:11Z  event 1001  P1 193
2026-12-09T08:42:11Z  event 1001  P1 193
2026-12-09T04:51:28Z  event 1001  P1 193
2026-12-09T04:51:28Z  event 1001  P1 193
2026-12-09T04:51:28Z  event 1001  P1 41a2
2026-12-09T04:51:28Z  event 1001  P1 193
2026-12-09T04:51:28Z  event 1001  P1 117
2026-12-09T04:51:28Z  event 1001  P1 193
2026-12-09T04:51:28Z  event 1001  P1 193
2026-12-09T00:59:45Z  event 1001  P1 193
2026-12-09T00:59:45Z  event 1001  P1 193
2026-12-09T00:59:45Z  event 1001  P1 41a2
2026-12-09T00:59:45Z  event 1001  P1 193
2026-12-09T00:59:45Z  event 1001  P1 117
2026-12-09T00:59:45Z  event 1001  P1 193
2026-12-09T00:59:45Z  event 1001  P1 193
2026-12-08T20:41:39Z  event 1001  P1 193
2026-12-08T20:41:39Z  event 1001  P1 193
2026-12-08T20:41:39Z  event 1001  P1 41a2
2026-12-08T20:41:39Z  event 1001  P1 193
2026-12-08T20:41:39Z  event 1001  P1 117
2026-12-08T20:41:39Z  event 1001  P1 193
2026-12-08T20:41:39Z  event 1001  P1 193
2026-12-08T20:38:19Z  event 1001  P1 193
2026-12-08T20:38:19Z  event 1001  P1 193
2026-12-08T20:38:19Z  event 1001  P1 41a2
2026-12-08T20:38:19Z  event 1001  P1 193
2026-12-08T20:38:19Z  event 1001  P1 117
2026-12-08T20:38:19Z  event 1001  P1 193
2026-12-08T20:38:19Z  event 1001  P1 193
2026-12-08T20:38:16Z  event 1001  P1 193
2026-12-08T20:38:16Z  event 1001  P1 193
2026-12-08T20:38:16Z  event 1001  P1 41a2
2026-12-08T20:38:16Z  event 1001  P1 193
2026-12-08T20:38:16Z  event 1001  P1 117
2026-12-08T20:38:16Z  event 1001  P1 193
2026-12-08T20:38:16Z  event 1001  P1 193
2026-12-08T20:38:13Z  event 1001  P1 193
2026-12-08T20:38:13Z  event 1001  P1 193
2026-12-08T20:38:13Z  event 1001  P1 41a2
2026-12-08T20:38:13Z  event 1001  P1 193
2026-12-08T20:38:13Z  event 1001  P1 117
2026-12-08T20:38:13Z  event 1001  P1 193
2026-12-08T20:38:13Z  event 1001  P1 193
2026-12-08T20:05:53Z  event 1001  P1 193
2026-12-08T20:05:53Z  event 1001  P1 193
2026-12-08T20:05:53Z  event 1001  P1 41a2
2026-12-08T20:05:53Z  event 1001  P1 193
2026-12-08T20:05:53Z  event 1001  P1 117
2026-12-08T20:05:53Z  event 1001  P1 193
2026-12-08T20:05:53Z  event 1001  P1 193
2026-12-08T16:55:02Z  event 1001  P1 193
2026-12-08T16:55:02Z  event 1001  P1 193
2026-12-08T16:55:02Z  event 1001  P1 41a2
2026-12-08T16:55:02Z  event 1001  P1 193
2026-12-08T16:55:02Z  event 1001  P1 117
2026-12-08T16:55:02Z  event 1001  P1 193
2026-12-08T16:55:02Z  event 1001  P1 193
2026-12-08T12:21:08Z  event 1001  P1 193
2026-12-08T12:21:08Z  event 1001  P1 193
2026-12-08T12:21:08Z  event 1001  P1 41a2
2026-12-08T12:21:08Z  event 1001  P1 193
2026-12-08T12:21:08Z  event 1001  P1 117
2026-12-08T12:21:08Z  event 1001  P1 193
2026-12-08T12:21:08Z  event 1001  P1 193
2026-12-08T08:33:40Z  event 1001  P1 193
2026-12-08T08:33:40Z  event 1001  P1 193
2026-12-08T08:33:40Z  event 1001  P1 41a2
2026-12-08T08:33:40Z  event 1001  P1 193
2026-12-08T08:33:40Z  event 1001  P1 117
2026-12-08T08:33:40Z  event 1001  P1 193
2026-12-08T08:33:40Z  event 1001  P1 193
2026-12-08T04:57:02Z  event 1001  P1 193
2026-12-08T04:57:02Z  event 1001  P1 193
2026-12-08T04:57:02Z  event 1001  P1 41a2
2026-12-08T04:57:02Z  event 1001  P1 193
2026-12-08T04:57:02Z  event 1001  P1 117
2026-12-08T04:57:02Z  event 1001  P1 193
2026-12-08T04:57:01Z  event 1001  P1 193
2026-12-08T00:46:59Z  event 1001  P1 193
2026-12-08T00:46:59Z  event 1001  P1 193
2026-12-08T00:46:59Z  event 1001  P1 41a2
2026-12-08T00:46:59Z  event 1001  P1 193
2026-12-08T00:46:59Z  event 1001  P1 117
2026-12-08T00:46:59Z  event 1001  P1 193
2026-12-08T00:46:59Z  event 1001  P1 193
2026-12-07T20:49:25Z  event 1001  P1 193
2026-12-07T20:49:25Z  event 1001  P1 193
2026-12-07T20:49:25Z  event 1001  P1 41a2
2026-12-07T20:49:25Z  event 1001  P1 193
2026-12-07T20:49:25Z  event 1001  P1 117
2026-12-07T20:49:24Z  event 1001  P1 193
2026-12-07T20:49:24Z  event 1001  P1 193
2026-12-07T20:20:50Z  event 1001  P1 193
2026-12-07T20:20:50Z  event 1001  P1 193
2026-12-07T20:20:50Z  event 1001  P1 41a2
2026-12-07T20:20:50Z  event 1001  P1 193
2026-12-07T20:20:49Z  event 1001  P1 117
2026-12-07T20:20:49Z  event 1001  P1 193
2026-12-07T20:20:49Z  event 1001  P1 193
2026-12-07T20:20:45Z  event 1001  P1 193
2026-12-07T20:20:45Z  event 1001  P1 193
2026-12-07T20:20:45Z  event 1001  P1 41a2
2026-12-07T20:20:45Z  event 1001  P1 193
2026-12-07T20:20:45Z  event 1001  P1 117
2026-12-07T20:20:44Z  event 1001  P1 193
2026-12-07T20:20:44Z  event 1001  P1 193
2026-12-07T16:05:08Z  event 1001  P1 193
2026-12-07T16:05:08Z  event 1001  P1 193
2026-12-07T16:05:08Z  event 1001  P1 41a2
2026-12-07T16:05:08Z  event 1001  P1 193
2026-12-07T16:05:08Z  event 1001  P1 117
2026-12-07T16:05:07Z  event 1001  P1 193
2026-12-07T16:05:07Z  event 1001  P1 193
2026-12-07T12:07:16Z  event 1001  P1 193
2026-12-07T12:07:16Z  event 1001  P1 193
2026-12-07T12:07:16Z  event 1001  P1 41a2
2026-12-07T12:07:16Z  event 1001  P1 193
2026-12-07T12:07:16Z  event 1001  P1 117
2026-12-07T12:07:16Z  event 1001  P1 193
2026-12-07T12:07:15Z  event 1001  P1 193
2026-12-07T08:48:47Z  event 1001  P1 193
2026-12-07T08:48:47Z  event 1001  P1 193
2026-12-07T08:48:47Z  event 1001  P1 41a2
2026-12-07T08:48:47Z  event 1001  P1 193
2026-12-07T08:48:47Z  event 1001  P1 117
2026-12-07T08:48:47Z  event 1001  P1 193
2026-12-07T08:48:46Z  event 1001  P1 193
2026-12-07T04:09:48Z  event 1001  P1 193
2026-12-07T04:09:48Z  event 1001  P1 193
2026-12-07T04:09:48Z  event 1001  P1 41a2
2026-12-07T04:09:48Z  event 1001  P1 193
(+5271 older entries not listed)
```


## 4. Live kernel reports

§17.2 asks for: the names, dates and sizes in `C:\Windows\LiveKernelReports`.

### C:\Windows\LiveKernelReports

```powershell
$d = 'C:\Windows\LiveKernelReports'
if (-not (Test-Path -LiteralPath $d)) {
    'no folder ' + $d
} else {
    $errs = @()
    $files = @(Get-ChildItem -LiteralPath $d -Recurse -File -Force -ErrorAction SilentlyContinue -ErrorVariable errs)
    '{0} files under {1}' -f $files.Count, $d
    $files | Sort-Object LastWriteTime -Descending | ForEach-Object {
        '{0}Z  {1,15} bytes  {2}' -f $_.LastWriteTime.ToUniversalTime().ToString('s'), $_.Length, $_.FullName.Substring($d.Length + 1)
    }
    foreach ($e in $errs) { 'unreadable: ' + $e.TargetObject + ' (' + $e.Exception.Message + ')' }
}
```

Output:

```text
1 files under C:\Windows\LiveKernelReports
2026-06-18T19:04:58Z       2108846080 bytes  WATCHDOG-20260618-2004.dmp
```


## 5. Disk

§17.2 asks for: C:'s free space; the WSL disk's path (the distro's `BasePath` under `HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss`) and the size of its `ext4.vhdx`.

### C: free space

```powershell
$c = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
'C: free {0:N1} GiB of {1:N1} GiB ({2} of {3} bytes)' -f ($c.FreeSpace / 1GB), ($c.Size / 1GB), $c.FreeSpace, $c.Size
```

Output:

```text
C: free 481.1 GiB of 1,906.1 GiB (516525146112 of 2046705004544 bytes)
```

### The WSL disks: BasePath and .vhdx size

```powershell
$k = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
$default = (Get-ItemProperty -LiteralPath $k).DefaultDistribution
foreach ($s in @(Get-ChildItem -LiteralPath $k)) {
    $p = Get-ItemProperty -LiteralPath $s.PSPath
    if (-not $p.DistributionName) { continue }
    $mark = ''
    if ($s.PSChildName -eq $default) { $mark += ' (default)' }
    if ($p.DistributionName -eq 'Ubuntu') { $mark += ' (this distro)' }
    'DistributionName: ' + $p.DistributionName + $mark
    '  BasePath: ' + $p.BasePath
    '  Version:  ' + $p.Version
    $base = ([string]$p.BasePath) -replace '^\\\\\?\\', ''
    $disks = @()
    if ($base) { $disks = @(Get-ChildItem -LiteralPath $base -Filter '*.vhdx' -File -ErrorAction SilentlyContinue) }
    if ($disks.Count -eq 0) { '  no .vhdx file in BasePath' }
    foreach ($v in $disks) { '  {0}: {1} bytes ({2:N1} GiB)' -f $v.Name, $v.Length, ($v.Length / 1GB) }
}
```

Output:

```text
DistributionName: Ubuntu (default) (this distro)
  BasePath: C:\Users\david\AppData\Local\wsl\{2ba5932c-24b1-4a8d-a519-2af5a84a5cd0}
  Version:  2
  ext4.vhdx: 329168977920 bytes (306.6 GiB)
```


## 6. Ports

§17.2 asks for: `Get-NetTCPConnection -State Listen`; `ss -ltn` in WSL (listing only, §1.7.2).

### Get-NetTCPConnection -State Listen

```powershell
$names = @{}
foreach ($p in Get-Process) { $names[[int]$p.Id] = $p.ProcessName }
'{0,-40} {1,6} {2,8}  {3}' -f 'LocalAddress', 'Port', 'PID', 'Process'
Get-NetTCPConnection -State Listen | Sort-Object LocalPort, LocalAddress | ForEach-Object {
    '{0,-40} {1,6} {2,8}  {3}' -f $_.LocalAddress, $_.LocalPort, $_.OwningProcess, $names[[int]$_.OwningProcess]
}
```

Output:

```text
LocalAddress                               Port      PID  Process
::                                          135     1176  svchost
0.0.0.0                                     135     1176  svchost
172.29.128.1                                139        4  System
192.168.86.121                              139        4  System
::                                          445        4  System
127.0.0.1                                   843   447116  Dropbox
::                                         3000   413480  node
127.0.0.1                                  3100   431948  node
0.0.0.0                                    5040    12216  svchost
127.0.0.1                                  5433   434184  postgres
0.0.0.0                                    6742    13252  OpenRGB
::                                         7680    24844  svchost
0.0.0.0                                    8000   431860  python
127.0.0.1                                  8100   435740  python
127.0.0.1                                  9993    12728  PredatorSense
::                                        15150    12728  PredatorSense
0.0.0.0                                   17500   447116  Dropbox
127.0.0.1                                 17600   447116  Dropbox
127.0.0.1                                 25957    31852  Code
127.0.0.1                                 41640   410732  Code
::1                                       42050   443088  OneDrive.Sync.Service
127.0.0.1                                 44801   413688  Code
127.0.0.1                                 46933     5972  AcerAgentService
127.0.0.1                                 49188    92304  postgres
127.0.0.1                                 49635    23804  postgres
::                                        49664     1708  lsass
0.0.0.0                                   49664     1708  lsass
::                                        49665     1604  wininit
0.0.0.0                                   49665     1604  wininit
::                                        49666     2408  svchost
0.0.0.0                                   49666     2408  svchost
::                                        49667     3336  svchost
0.0.0.0                                   49667     3336  svchost
::                                        49668     4596  spoolsv
0.0.0.0                                   49668     4596  spoolsv
::                                        49682     1680  services
0.0.0.0                                   49682     1680  services
127.0.0.1                                 50073   303660  postgres
127.0.0.1                                 50326   253976  postgres
127.0.0.1                                 51779     5152  ADESv2Svc
127.0.0.1                                 51780     5152  ADESv2Svc
127.0.0.1                                 51781     5152  ADESv2Svc
127.0.0.1                                 51782     5152  ADESv2Svc
127.0.0.1                                 52123   263196  postgres
127.0.0.1                                 52768   117284  postgres
127.0.0.1                                 53468   434780  postgres
127.0.0.1                                 54601   287120  postgres
127.0.0.1                                 54947   409988  Code
127.0.0.1                                 55303    88168  postgres
127.0.0.1                                 56611    58220  postgres
127.0.0.1                                 57616    63648  postgres
127.0.0.1                                 58238   239460  postgres
127.0.0.1                                 58793   419636  postgres
127.0.0.1                                 60479   281832  postgres
127.0.0.1                                 62925   298752  postgres
127.0.0.1                                 63652   134572  Code
127.0.0.1                                 64336   413688  Code
127.0.0.1                                 64397   308100  postgres
127.0.0.1                                 64779   410732  Code
```

### ss -ltn

```sh
ss -ltn
```

Output:

```text
State  Recv-Q Send-Q  Local Address:Port Peer Address:Port
LISTEN 0      4096    127.0.0.53%lo:53        0.0.0.0:*   
LISTEN 0      4096       127.0.0.54:53        0.0.0.0:*   
LISTEN 0      1000   10.255.255.254:53        0.0.0.0:*   
```


## 7. CUDA sysmem fallback policy

§17.2 asks for: no command reads it: the owner reads NVIDIA Control Panel, Manage 3D settings, "CUDA - Sysmem Fallback Policy", globally and for any program entry. Recorded as reported, or `not_measurable` (PLAN §6 Rule 3). Never provoked.

### NVIDIA Control Panel: CUDA - Sysmem Fallback Policy

```text
(no command reads it) The owner reads NVIDIA Control Panel, Manage 3D settings, "CUDA - Sysmem Fallback Policy", globally and for any program entry. It is never provoked.
```

**not_measurable**: no command reads it, and the owner's reading wasn't given (machine-baseline --sysmem-fallback TEXT)


## 8. WSL

§17.2 asks for: `uname -a`; `/etc/os-release`; `nproc`; `/proc/meminfo` (MemTotal, MemAvailable, SwapTotal); CPU model.

### uname -a

```sh
uname -a
```

Output:

```text
Linux Bob 6.18.33.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Fri Jun  5 01:12:21 UTC 2026 x86_64 GNU/Linux
```

### /etc/os-release

```sh
cat /etc/os-release
```

Output:

```text
PRETTY_NAME="Ubuntu 26.04 LTS"
NAME="Ubuntu"
VERSION_ID="26.04"
VERSION="26.04 (Resolute Raccoon)"
VERSION_CODENAME=resolute
ID=ubuntu
ID_LIKE=debian
HOME_URL="https://www.ubuntu.com/"
SUPPORT_URL="https://help.ubuntu.com/"
BUG_REPORT_URL="https://bugs.launchpad.net/ubuntu/"
PRIVACY_POLICY_URL="https://www.ubuntu.com/legal/terms-and-policies/privacy-policy"
UBUNTU_CODENAME=resolute
LOGO=ubuntu-logo
```

### nproc

```sh
nproc
```

Output:

```text
20
```

### /proc/meminfo

```sh
grep -E '^(MemTotal|MemAvailable|SwapTotal):' /proc/meminfo
```

Output:

```text
MemTotal:       28736156 kB
MemAvailable:   27733620 kB
SwapTotal:      16777216 kB
```

### CPU model

```sh
grep -m1 '^model name' /proc/cpuinfo
```

Output:

```text
model name	: Intel(R) Core(TM) Ultra 7 265KF
```


## 9. GPU from WSL

§17.2 asks for: `/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.total,memory.used --format=csv`.

### WSL nvidia-smi --query-gpu

```sh
/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.total,memory.used --format=csv
```

Output:

```text
memory.total [MiB], memory.used [MiB]
32607 MiB, 3387 MiB
```


## 10. Toolkits

§17.2 asks for: `ls /usr/local` for `cuda-*`; `nvcc --version` of each.

- `cuda-*` toolkits in /usr/local: cuda-12, cuda-12.8, cuda-13, cuda-13.3
- `/usr/local/cuda-12.8`: present

### ls /usr/local

```sh
ls /usr/local
```

Output:

```text
bin
cuda
cuda-12
cuda-12.8
cuda-13
cuda-13.3
etc
games
include
lib
libexec
man
sbin
share
src
```

### cuda-12: nvcc --version

```sh
/usr/local/cuda-12/bin/nvcc --version
```

Output:

```text
no compiler: /usr/local/cuda-12/bin/nvcc doesn't exist (this toolkit has no nvcc)
```

### cuda-12.8: nvcc --version

```sh
/usr/local/cuda-12.8/bin/nvcc --version
```

Output:

```text
no compiler: /usr/local/cuda-12.8/bin/nvcc doesn't exist (this toolkit has no nvcc)
```

### cuda-13: nvcc --version

```sh
/usr/local/cuda-13/bin/nvcc --version
```

Output:

```text
nvcc: NVIDIA (R) Cuda compiler driver
Copyright (c) 2005-2026 NVIDIA Corporation
Built on Fri_Apr_24_07:22:02_PM_PDT_2026
Cuda compilation tools, release 13.3, V13.3.33
Build cuda_13.3.r13.3/compiler.37862127_0
```

### cuda-13.3: nvcc --version

```sh
/usr/local/cuda-13.3/bin/nvcc --version
```

Output:

```text
nvcc: NVIDIA (R) Cuda compiler driver
Copyright (c) 2005-2026 NVIDIA Corporation
Built on Fri_Apr_24_07:22:02_PM_PDT_2026
Cuda compilation tools, release 13.3, V13.3.33
Build cuda_13.3.r13.3/compiler.37862127_0
```


## 11. Tools

§17.2 asks for: `ffmpeg -version`; `uv --version`.

### ffmpeg -version

```sh
ffmpeg -version
```

Output:

```text
ffmpeg version 8.0.1-3ubuntu2 Copyright (c) 2000-2025 the FFmpeg developers
built with gcc 15 (Ubuntu 15.2.0-13ubuntu3)
configuration: --prefix=/usr --extra-version=3ubuntu2 --toolchain=hardened --libdir=/usr/lib/x86_64-linux-gnu --incdir=/usr/include/x86_64-linux-gnu --arch=amd64 --enable-gpl --disable-stripping --disable-pocketsphinx --disable-libcaca --disable-libmfx --disable-omx --enable-gnutls --enable-libaom --enable-libass --enable-libbs2b --enable-libcdio --enable-libcodec2 --enable-libdav1d --enable-libflite --enable-libfontconfig --enable-libfreetype --enable-libfribidi --enable-libglslang --enable-libgme --enable-libgsm --enable-libharfbuzz --enable-libmp3lame --enable-libmysofa --enable-libopenjpeg --enable-libopenmpt --enable-libopus --enable-librubberband --enable-libshine --enable-libsnappy --enable-libsoxr --enable-libspeex --enable-libtheora --enable-libtwolame --enable-libvidstab --enable-libvorbis --enable-libvpx --enable-libwebp --enable-libx265 --enable-libxml2 --enable-libxvid --enable-libzimg --enable-openal --enable-opencl --enable-opengl --disable-sndio --enable-libvpl --enable-libdc1394 --enable-libdrm --enable-libiec61883 --enable-chromaprint --enable-frei0r --enable-ladspa --enable-libbluray --enable-libdvdnav --enable-libdvdread --enable-libjack --enable-libjxl --enable-libpulse --enable-librabbitmq --enable-librist --enable-libsrt --enable-libssh --enable-libsvtav1 --enable-libx264 --enable-libzmq --enable-libzvbi --enable-lv2 --enable-sdl2 --enable-libplacebo --enable-librav1e --enable-librsvg --enable-shared
libavutil      60.  8.100 / 60.  8.100
libavcodec     62. 11.100 / 62. 11.100
libavformat    62.  3.100 / 62.  3.100
libavdevice    62.  1.100 / 62.  1.100
libavfilter    11.  4.100 / 11.  4.100
libswscale      9.  1.100 /  9.  1.100
libswresample   6.  1.100 /  6.  1.100

Exiting with exit code 0
```

### uv --version

```sh
uv --version
```

Output:

```text
uv 0.11.21 (x86_64-unknown-linux-gnu)
```


## 12. Kernel log

§17.2 asks for: whether `dmesg` and `/dev/kmsg` are readable, and `/proc/sys/kernel/dmesg_restrict`.

### dmesg: readable?

```sh
dmesg   # kept: the exit code and the line count, not the log
```

Output:

```text
readable: exit code 0, 3346 lines (the log itself isn't kept here)
```

### /dev/kmsg: readable?

```sh
open /dev/kmsg read-only and non-blocking; read one record
```

Output:

```text
readable: /dev/kmsg opened read-only; one record read (115 bytes, not kept)
```

### /proc/sys/kernel/dmesg_restrict

```sh
cat /proc/sys/kernel/dmesg_restrict
```

Output:

```text
0
```


## 13. Model cache

§17.2 asks for: the summary of `<models>/MANIFEST.json`, read; nothing is downloaded.

### MANIFEST.json

```sh
read /home/david/.local/share/voxpop/models/MANIFEST.json (summary)
```

Output:

```text
updated 2026-12-08T13:42:59Z: 9 models, 9 verified, 59.8 GB in all; 193 file records
  chatterbox                   verified  ResembleAI/chatterbox@5bb1f6ee  14 files  10.66 GB  verified 2026-12-08T12:51:00Z
  faster-whisper-large-v3      verified  Systran/faster-whisper-large-v3@edaa852e  5 files  3.09 GB  verified 2026-12-08T12:53:20Z
  faster-whisper-large-v3-turbo verified  mobiuslabsgmbh/faster-whisper-large-v3-turbo@0a363e91  5 files  1.62 GB  verified 2026-12-08T12:54:27Z
  qwen3-tts-base               verified  Qwen/Qwen3-TTS-12Hz-1.7B-Base@fd4b2543  13 files  4.54 GB  verified 2026-12-08T13:03:31Z
  qwen3-tts-customvoice        verified  Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice@0c0e3051  13 files  4.52 GB  verified 2026-12-08T13:07:18Z
  qwen3-tts-tokenizer          verified  Qwen/Qwen3-TTS-Tokenizer-12Hz@7dd38ad4  6 files  0.68 GB  verified 2026-12-08T12:59:39Z
  qwen3-tts-voicedesign        verified  Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign@5ecdb673  13 files  4.52 GB  verified 2026-12-08T13:11:14Z
  voxcpm2                      verified  openbmb/VoxCPM2@7936080b  9 files  4.96 GB  verified 2026-12-08T12:59:39Z
  zonos3-mini                  verified  Zyphra/ZONOS3-Mini@2921b882  115 files  25.23 GB  verified 2026-12-08T13:42:59Z
```


## Reading (added by hand, not tool output)

Unit `machine-baseline` (M0) wrote this section from the record above, plus the extra read-only
commands at its end, run at about 11:45Z. Re-running `machine-baseline --force` on the same UTC
day rewrites the whole note, this section included.

Compared with PLAN §5.4 (measured 2026-12-04):

- **Unchanged.**
  - Windows 11 Home 26200, now build 26200.9974 (25H2), with WSL 2.7.8.0 and Ubuntu 26.04 LTS.
  - RTX 5090, 32,607 MiB, driver 610.62 (CUDA UMD 13.3).
  - Intel Core Ultra 7 265KF, 20 threads in WSL.
  - ffmpeg 8.0.1.
  - The model cache: 9 models, all verified, 59.8 GB.
- **Memory.** Windows sees 31.6 GiB. WSL's `MemTotal` is 27.4 GiB, set by `.wslconfig`
  (`memory=28GB`, `swap=16GB`, `vmIdleTimeout=-1`).
- **Disk.** C: has 516.5 GB (481.1 GiB) free. PLAN §5.4 had 557 GB on 2026-12-08, without saying
  whether that's GB or GiB. Ubuntu's `ext4.vhdx` is 306.6 GiB and sits on C:.
- **CUDA toolkits: a correction.**
  - `/usr/local/cuda-12.8` exists, which is what M0-PLAN asked to record. But it has **no
    `nvcc`**, and the `cuda-nvcc-12-8` package isn't installed.
  - It holds the 12.x runtime libraries (`libcudart.so.12`, `libcublas.so.12`,
    `libcublasLt.so.12`, `libnvrtc.so.12`), `nvvm/bin/cicc`, and the debugging and profiling
    tools. `/usr/local/cuda-12` points to it.
  - The only compiler is nvcc 13.3.33, in `/usr/local/cuda-13.3` (package `cuda-toolkit-13-3`).
    `/usr/local/cuda` and `/usr/local/cuda-13` point there.
  - So PLAN §5.4's "12.8 and 13.3 already at `/usr/local`, so ZONOS3 needs no system change"
    holds only if whatever ZONOS3 builds works with nvcc 13.3.
- **Display-driver resets: none.**
  - No event from the `Display` provider in 180 days, so no TDR 4101, as PLAN §5.4 says.
  - The 584 `nvlddmkm` events are Id 13 ×511 (lines such as "Graphics SM Warp Exception …
    MMU NACK Errors"), Id 153 ×72 and Id 14 ×1.
  - The newest Id 13 events came in one burst at 2026-07-11T18:10Z (198 of them are listed),
    with an Id 153. Since then there has been one event: Id 153 on 2026-09-25T11:34Z.
- **The `LiveKernelEvent` entries are re-sends, not new resets.**
  - There are 5,471 since 2026-08-06; the newest was today at 08:28Z.
  - The 200 listed (2026-12-07T04:09Z to today) come in bursts, mostly 3.2–4.7 hours apart, with
    one or two extra bursts each evening between 20:00 and 21:00Z.
  - Every listed burst is the same bundle: P1 `193` five times, `117` once and `41a2` once. A few
    bursts hold the bundle two or three times. (The oldest listed burst is cut short by the 200-entry
    limit.)
  - `C:\Windows\LiveKernelReports` still holds a single dump, `WATCHDOG-20260618-2004.dmp`, from
    18 June.
  - An identical bundle every four hours, with no new dump and no 4101, reads as Windows Error
    Reporting re-sending its queued reports. That is PLAN §5.4's reading. It corrects the
    window-baseline-kit done file, which read these entries as frequent display-driver trouble.
- **The GPU at 11:42Z.**
  - P8, 0 % utilisation, 3,387 MiB used (Windows and WSL agree), 24 °C, 31 W.
  - One process held a compute (`C`) context: a Windows `python.exe` from uv's
    `cpython-3.12.13` (PID 427372). Every other process listed is the desktop's (`C+G`).
  - Who runs that Python wasn't checked here. Window 1's preflight names the card's users.
- **Ports.**
  - Nothing listens on VoxPop's ports (8680–8685 and 8690–8696, SPEC §1.7.1) on either side.
  - WSL listens only for DNS (port 53).
  - Windows listeners include `node` on 3000 and 3100, `python` on 8000 (all interfaces) and
    8100, and `postgres` on 5433.
- **Kernel log.** `dmesg` and `/dev/kmsg` are readable from WSL as the normal user, and
  `dmesg_restrict` is 0.
- **Not measured: the CUDA sysmem fallback policy.** No command reads it, and the owner was away,
  so their reading of NVIDIA Control Panel wasn't available. Window 1's preflight re-runs §17.2
  and can record it with `--sysmem-fallback "<reading>"`.

### Extra read-only commands: what `/usr/local/cuda-12.8` holds

```sh
for l in /usr/local/cuda /usr/local/cuda-12 /usr/local/cuda-13; do echo "$ readlink -f $l"; readlink -f "$l"; done
ls /usr/local/cuda-12.8/bin
ls /usr/local/cuda-12.8/lib64 | grep -E '^lib(cudart|cublas|cublasLt|nvrtc)\.so\.[0-9]+$'
ls /usr/local/cuda-12.8/nvvm/bin
dpkg-query -W -f='${Package} ${Version} ${Status}\n' 'cuda-nvcc-*' 'cuda-toolkit-*' | grep -v not-installed
```

Output (each command echoed before its output):

```text
$ readlink -f /usr/local/cuda
/usr/local/cuda-13.3
$ readlink -f /usr/local/cuda-12
/usr/local/cuda-12.8
$ readlink -f /usr/local/cuda-13
/usr/local/cuda-13.3
$ ls /usr/local/cuda-12.8/bin
compute-sanitizer
computeprof
cu++filt
cuda-gdb
cuda-gdb-minimal
cuda-gdb-python3.10-tui
cuda-gdb-python3.11-tui
cuda-gdb-python3.12-tui
cuda-gdb-python3.8-tui
cuda-gdb-python3.9-tui
cuda-gdbserver
cuobjdump
ncu
ncu-ui
nsight-sys
nsight_ee_plugins_manage.sh
nsys
nsys-ui
nvdisasm
nvprof
nvprune
nvvp
$ ls /usr/local/cuda-12.8/lib64 | grep -E '^lib(cudart|cublas|cublasLt|nvrtc)\.so\.[0-9]+$'
libcublas.so.12
libcublasLt.so.12
libcudart.so.12
libnvrtc.so.12
$ ls /usr/local/cuda-12.8/nvvm/bin
cicc
$ dpkg-query -W -f='${Package} ${Version} ${Status}\n' 'cuda-nvcc-*' 'cuda-toolkit-*' | grep -v not-installed
cuda-nvcc-13-3 13.3.33-1 install ok installed
cuda-toolkit-12-8-config-common 12.8.90-1 install ok installed
cuda-toolkit-12-config-common 12.9.79-1 install ok installed
cuda-toolkit-13-3 13.3.0-1 install ok installed
cuda-toolkit-13-3-config-common 13.3.29-1 install ok installed
cuda-toolkit-13-config-common 13.3.29-1 install ok installed
cuda-toolkit-config-common 13.3.29-1 install ok installed
```
