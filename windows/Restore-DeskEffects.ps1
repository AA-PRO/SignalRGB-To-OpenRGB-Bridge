# Windows PowerShell 5.1. Install once with the current effects present.
param([switch]$Run,[switch]$Remove)
$ErrorActionPreference='Stop'
$root=Join-Path $env:LOCALAPPDATA 'OpenRGBBridgeStartup\DeskEffects'
$link=Join-Path ([Environment]::GetFolderPath('Startup')) 'Desk Effects Recovery.lnk'
if ($Remove) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    return
}
$manifest=@{
    'Desk Aurora.html' = 'e2342b26bcd6d142c3639eebfe657584ffb5814772e73bf2021fa5868bfbddd9'
    'Desk Aurora.png' = 'b7c121a4cb954575812c4c27758435e8e5a193a38a81c57ee82adf9c6d9b0e10'
    'Desk Cosmic.html' = 'e6279ce5a125ab69828c52c1669839247405d6635e80f811942adbd04e97b245'
    'Desk Cosmic.png' = 'ce98538602d788665c13acfbbf10b6335a83e37de7d4b334bf2603d4952dd7d8'
    'Desk Ember.html' = 'f46ece5dc9379c559c81da2af13505104ceaf7e21680eb61657649a416f850ef'
    'Desk Ember.png' = '76da585b0b893fe248aecf0b3f46eef5f23e71683c05a66c11ad62882a7aa13f'
    'Desk Spatial Check.html' = '4d7f13a6d75435030058f3735b8e58422f4d594c3a34b0e91a99671cca57bbfc'
    'Desk Spatial Check.png' = '5d5938b55fa768496bc720485e61ad917759637e892b72d2cd742fde4f83eec6'
    'OverwatchEmber.html' = 'a657161f9c45627db65137d9005c3b696b0684b8f8db7daa7b475e268325aade'
    'OverwatchEmber.png' = 'd9984ad27af1b97174bbc8c9782c34fe90d3d9af5365882486fdcb0db5b84e3c'
}
[void][IO.Directory]::CreateDirectory($root)
$log=Join-Path $root 'restore.log'
function Write-Status($message) {
    Add-Content -LiteralPath $log -Value "$(Get-Date -Format s) $message"
    Write-Output $message
}
function Confirm-Asset($path,$name) {
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $manifest[$name]) {
        throw "Unexpected file contents at $path"
    }
}
function Restore-Assets($dest) {
    $count=0
    foreach ($name in $manifest.Keys) {
        $target=Join-Path $dest $name
        if (Test-Path -LiteralPath $target) { continue }
        $src=Join-Path $root $name
        Confirm-Asset $src $name
        [IO.File]::Copy($src,$target,$false)
        Confirm-Asset $target $name
        $count++
    }
    return $count
}
try {
    $engine=Join-Path $env:LOCALAPPDATA 'VortxEngine'
    $versions=@(Get-ChildItem -LiteralPath $engine -Directory -Filter 'app-*' |
        Where-Object { $_.Name -match '^app-\d+\.\d+\.\d+(\.\d+)?$' -and
            (Test-Path "$($_.FullName)\Signal-x64\SignalRgb.exe") -and
            (Test-Path "$($_.FullName)\Signal-x64\Effects\Dynamic" -PathType Container) } |
        Sort-Object { [version]$_.Name.Substring(4) } -Descending)
    if (!$versions.Count) { throw 'No supported SignalRGB installation found' }
    $dest=Join-Path $versions[0].FullName 'Signal-x64\Effects\Dynamic'
    if (!$Run) {
        foreach ($name in $manifest.Keys) {
            $saved=Join-Path $root $name
            if (!(Test-Path -LiteralPath $saved)) {
                $source=Join-Path $dest $name
                Confirm-Asset $source $name
                [IO.File]::Copy($source,$saved,$false)
            }
            Confirm-Asset $saved $name
        }
        $test=Join-Path $root ([guid]::NewGuid().ToString())
        [void][IO.Directory]::CreateDirectory($test)
        try {
            if ((Restore-Assets $test) -ne 10) { throw 'Restore test failed' }
            if ((Restore-Assets $test) -ne 0) { throw 'Repeat test failed' }
        } finally { Remove-Item -LiteralPath $test -Recurse -Force }
        $scriptPath=Join-Path $root 'Restore-DeskEffects.ps1'
        if ($scriptPath -ne $PSCommandPath) { Copy-Item -LiteralPath $PSCommandPath -Destination $scriptPath }
        $s=(New-Object -ComObject WScript.Shell).CreateShortcut($link)
        $s.TargetPath="$PSHOME\powershell.exe"
        $s.Arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$scriptPath+'" -Run'
        $s.Save()
        Write-Status '10 files verified. Restore tests passed. Sign-in recovery installed.'
    }
    $count=Restore-Assets $dest
    Write-Status "Restored $count missing files in $dest"
} catch {
    Write-Status $_.Exception.Message
    throw
}
