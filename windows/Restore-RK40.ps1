# Windows PowerShell 5.1. Run once while the working wired RK40 is active.
param([switch]$Run, [switch]$Remove)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'OpenRGBBridgeStartup\RK40\Recovery'
$store = Join-Path $root 'RK-S98.js'
$installed = Join-Path $root 'Restore-RK40.ps1'
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'RK40 Plugin Recovery.lnk'
$engine = Join-Path $env:LOCALAPPDATA 'VortxEngine'
$expected = '0036680142DED7BD9A8C004E98EF5C00D2FF3224F37B6134B53C392ECFC16DB0'
if ($Remove) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    return
}
function Confirm-Plugin($file) {
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
        throw "Different plugin at $file. No overwrite."
    }
}
function Restore-Plugin($folder) {
    $target = Join-Path $folder 'AA-PRO\RK-S98.js'
    Confirm-Plugin $store
    if (Test-Path -LiteralPath $target) {
        Confirm-Plugin $target
        return "Already verified $target"
    }
    $alt = Join-Path $folder 'AA-PRO\RK-S98.mjs'
    if (Test-Path -LiteralPath $alt) { Confirm-Plugin $alt }
    [void][IO.Directory]::CreateDirectory((Split-Path $target))
    [IO.File]::Copy($store,$target,$false)
    Confirm-Plugin $target
    return "Restored $target. If the keyboard is missing, quit and reopen SignalRGB."
}
[void][IO.Directory]::CreateDirectory($root)
$log = Join-Path $root 'recovery.log'
try {
    if (!$Run) {
        $app = Get-Process -Name SignalRgb | Select-Object -First 1
        $source = Join-Path (Split-Path $app.Path) 'Plugins\AA-PRO\RK-S98.js'
        Confirm-Plugin $source
        if (!(Test-Path -LiteralPath $store)) { [IO.File]::Copy($source,$store,$false) }
        Confirm-Plugin $store
        $test = Join-Path $root ([guid]::NewGuid().ToString())
        try {
            if ((Restore-Plugin $test) -notlike 'Restored *') { throw 'Restore test failed' }
            if ((Restore-Plugin $test) -notlike 'Already verified *') { throw 'Repeat test failed' }
        } finally {
            if (Test-Path -LiteralPath $test) { Remove-Item -LiteralPath $test -Recurse -Force }
        }
        if ($PSCommandPath -ne $installed) { Copy-Item -LiteralPath $PSCommandPath -Destination $installed }
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
        $shortcut.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $shortcut.Arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $installed + '" -Run'
        $shortcut.Save()
        Write-Output "Backup verified. Restore and repeat tests passed. Installed $link"
    }
    $version = Get-ChildItem -LiteralPath $engine -Directory -Filter 'app-*' |
        Where-Object { $_.Name -match '^app-\d+\.\d+\.\d+(\.\d+)?$' -and
            (Test-Path -LiteralPath "$($_.FullName)\Signal-x64\SignalRgb.exe") -and
            (Test-Path -LiteralPath "$($_.FullName)\Signal-x64\Plugins" -PathType Container) } |
        Sort-Object { [version]$_.Name.Substring(4) } -Descending | Select-Object -First 1
    if (!$version) { throw 'No supported SignalRGB installation found' }
    $result = Restore-Plugin "$($version.FullName)\Signal-x64\Plugins"
    Add-Content -LiteralPath $log -Value "$(Get-Date -Format s) $result"
    Write-Output $result
} catch {
    Add-Content -LiteralPath $log -Value "$(Get-Date -Format s) ERROR $_"
    throw
}
