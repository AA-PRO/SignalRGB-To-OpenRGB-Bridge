# Windows PowerShell 5.1, current user only. No game handles or screen capture.
param([ValidateSet('Test','Install','Watch','Remove')][string]$Mode='Test')
$ErrorActionPreference='Stop'
$dir=Join-Path $env:LOCALAPPDATA 'OpenRGBBridgeStartup\Overwatch'
$file=Join-Path $dir 'Switch.ps1'
$link=Join-Path ([Environment]::GetFolderPath('Startup')) 'Desk Overwatch Lighting.lnk'
$stop=Join-Path $dir 'disabled'
$log=Join-Path $dir 'switch.log'
[void][IO.Directory]::CreateDirectory($dir)
function Write-EventLine($message) {
    Add-Content -LiteralPath $log -Value "$(Get-Date -Format s) $message"
}
function Select-Lighting([string]$effect) {
    $encoded=[Uri]::EscapeDataString($effect)
    $launcher=Join-Path $env:LOCALAPPDATA 'VortxEngine\SignalRgbLauncher.exe'
    if (Test-Path -LiteralPath $launcher) {
        Start-Process -FilePath $launcher -ArgumentList "--url=effect/apply/$encoded?-silentlaunch-"
    } else {
        Start-Process -FilePath "signalrgb://effect/apply/$encoded"
    }
    Write-EventLine "Requested $effect"
}
function Test-Running([string]$name) {
    return ([Diagnostics.Process]::GetProcessesByName($name).Length -gt 0)
}
if ($Mode -eq 'Remove') {
    Set-Content -LiteralPath $stop -Value 'Disabled'
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    Write-Output 'Sign-in shortcut removed. Watcher stops within three seconds.'
    return
}
if ($Mode -eq 'Test') {
    if (!(Test-Running 'SignalRgb')) { throw 'Start SignalRGB first.' }
    Select-Lighting 'OverwatchEmber'
    Write-Output 'Check for OverwatchEmber in SignalRGB. Switching back in 15 seconds.'
    Start-Sleep -Seconds 15
    Select-Lighting 'Desk Ember'
    Write-Output 'Check that Desk Ember is active.'
    return
}
if ($Mode -eq 'Install') {
    if (Test-Path -LiteralPath $stop) { Remove-Item -LiteralPath $stop }
    if ($PSCommandPath -ne $file) { Copy-Item -LiteralPath $PSCommandPath -Destination $file }
    $shortcut=(New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $shortcut.TargetPath="$PSHOME\powershell.exe"
    $shortcut.Arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$file+'" -Mode Watch'
    $shortcut.Save()
    Start-Process -FilePath $link
    Write-Output "Started sign-in shortcut. Log at $log"
    return
}
$mutex=[Threading.Mutex]::new($false,'Local\AAProDeskOverwatchLighting')
try { $owned=$mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned=$true }
if (!$owned) { $mutex.Dispose(); return }
try {
    Write-EventLine 'Watcher started'
    $active=$false
    $ready=0
    $missing=0
    while (!(Test-Path -LiteralPath $stop)) {
        try {
            $game=Test-Running 'Overwatch'
            if ($game) { $missing=0 } else { $missing++ }
            if (!(Test-Running 'SignalRgb')) {
                $ready=0
            } else {
                $ready++
                if ($game -and $ready -ge 3 -and (!$active -or $ready -eq 3)) {
                    Select-Lighting 'OverwatchEmber'
                    $active=$true
                } elseif (!$game -and $active -and $missing -ge 2 -and $ready -ge 3) {
                    Select-Lighting 'Desk Ember'
                    $active=$false
                }
            }
        } catch {
            Write-EventLine $_.Exception.Message
            $ready=0
        }
        Start-Sleep -Seconds 3
    }
    if ($active -and (Test-Running 'SignalRgb')) { Select-Lighting 'Desk Ember' }
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
