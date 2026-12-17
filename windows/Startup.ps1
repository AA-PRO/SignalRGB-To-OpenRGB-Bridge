# Windows PowerShell 5.1. Install with OpenRGB running and its SDK server online.
# -Remove removes the sign-in shortcut. -Run tests the installed configuration.
param([switch]$Run, [switch]$Remove, [string]$SignalPath)
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:LOCALAPPDATA 'OpenRGBBridgeStartup'
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'OpenRGB Bridge Startup.lnk'
$scriptFile = Join-Path $dir 'Startup.ps1'
$helper = Join-Path $dir 'OpenRGBBridgeHelper.ps1'
$config = Join-Path $dir 'apps.json'
$log = Join-Path $dir 'startup.log'
$exe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$hashes = @(
 '15c7c0a20d2e6b4d9b930e2f27a46e7ef92da0ed671dbfa7770251d0ed6b0918'
 '9e76d25792a1e30f80e6f7787ddfe12a3c5aef61f59470d7185a80680b2574c3'
)
function Test-Sdk {
    $client = New-Object Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1',6742); return $true }
    catch { return $false }
    finally { $client.Dispose() }
}
function Test-Bridge {
    try { return ((Invoke-RestMethod 'http://localhost:6748/ping' -TimeoutSec 2).Trim() -eq 'ok') }
    catch { return $false }
}
function Test-HelperFile($path) {
    return ($hashes -contains (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash)
}
if ($Remove) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    Write-Output 'Sign-in shortcut removed. Existing processes and local files left intact.'
    return
}
if (!$Run) {
    $rgb = Get-Process -Name OpenRGB -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Path
    if (!$rgb -or !(Test-Sdk)) { throw 'Start OpenRGB and enable its SDK server on 127.0.0.1 port 6742 first.' }
    if (!$SignalPath) {
        $SignalPath = @(
            "$env:LOCALAPPDATA\VortxEngine\SignalRgbLauncher.exe"
            "$env:LOCALAPPDATA\WhirlwindFX\SignalRgb\SignalRgbLauncher.exe"
            "$env:LOCALAPPDATA\WhirlwindFX\SignalRgb\SignalRgb.exe"
        ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    }
    if (!$SignalPath -or !(Test-Path -LiteralPath $SignalPath -PathType Leaf)) { throw 'Supply -SignalPath with the full path to the SignalRGB launcher.' }
    $source = Get-ChildItem "$env:LOCALAPPDATA\WhirlwindFX\SignalRgb\cache\addons" -Filter OpenRGBBridgeHelper.ps1 -File -Recurse |
        Where-Object { Test-HelperFile $_.FullName } | Select-Object -First 1
    if (!$source) { throw 'No matching verified helper in the addon cache.' }
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    Copy-Item -LiteralPath $source.FullName -Destination $helper -Force
    if ($PSCommandPath -ne $scriptFile) { Copy-Item -LiteralPath $PSCommandPath -Destination $scriptFile -Force }
    @{rgb=$rgb; signal=$SignalPath} | ConvertTo-Json | Set-Content -LiteralPath $config -Encoding UTF8
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $shortcut.TargetPath = $exe
    $shortcut.Arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $scriptFile + '" -Run'
    $shortcut.WorkingDirectory = $dir
    $shortcut.WindowStyle = 7
    $shortcut.Save()
    Write-Output "Installed $link. Log: $log"
    return
}
try {
    "Starting $(Get-Date)" | Set-Content -LiteralPath $log
    $apps = Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    $rgbProcess = $null
    if (!(Get-Process -Name OpenRGB -ErrorAction SilentlyContinue)) {
        $rgbProcess = Start-Process -PassThru -FilePath $apps.rgb -ArgumentList '--server --startminimized' -WorkingDirectory (Split-Path $apps.rgb) -WindowStyle Minimized
    }
    $deadline = (Get-Date).AddSeconds(90)
    while (!(Test-Sdk)) {
        if ((Get-Date) -gt $deadline) { throw 'SDK timeout. Check OpenRGB SDK Server status and localhost port 6742.' }
        Start-Sleep -Seconds 1
    }
    'SDK port ready' | Add-Content $log
    if (!(Test-Bridge)) {
        if (!(Test-HelperFile $helper)) { throw 'Unexpected helper hash.' }
        Start-Process -FilePath $exe -ArgumentList ('-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "' + $helper + '"') -WindowStyle Hidden
        $deadline = (Get-Date).AddSeconds(20)
        while (!(Test-Bridge)) {
            if ((Get-Date) -gt $deadline) { throw 'Helper ping timed out.' }
            Start-Sleep -Milliseconds 500
        }
    }
    'Helper ping OK' | Add-Content $log
    if (!(Get-Process -Name SignalRgb -ErrorAction SilentlyContinue)) {
        Start-Process -FilePath $apps.signal -WorkingDirectory (Split-Path $apps.signal)
    }
    'SignalRGB already running or launch requested' | Add-Content $log
    # OpenRGB can attach to the launching console. Keep it alive without polling.
    if ($null -ne $rgbProcess) {
        "Keeping launcher open for OpenRGB PID $($rgbProcess.Id)" | Add-Content $log
        $rgbProcess.WaitForExit()
        "OpenRGB exited at $(Get-Date) with code $($rgbProcess.ExitCode)" | Add-Content $log
    } else {
        'Using an existing OpenRGB process. Its original console may still be required.' | Add-Content $log
    }
} catch {
    $_.Exception.Message | Add-Content $log
    throw
}
