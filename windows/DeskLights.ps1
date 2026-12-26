param([ValidateSet('Install','Night','Day','Remove')][string]$Mode='Install')
$ErrorActionPreference='Stop'
$dir=Join-Path $env:LOCALAPPDATA 'OpenRGBBridgeStartup\DeskLights'
[void][IO.Directory]::CreateDirectory($dir)
$scriptFile=Join-Path $dir 'DeskLights.ps1'
$config=Join-Path $dir 'settings.json'
$state=Join-Path $dir 'night.json'
$desk=[Environment]::GetFolderPath('DesktopDirectory')
$log=Join-Path $dir 'lights.log'
$shell=New-Object -ComObject WScript.Shell
function Note($message) { Add-Content -LiteralPath $log -Value "$(Get-Date -Format s) $message" }
function DisplayApps {
    $session=(Get-Process -Id $PID).SessionId
    Get-Process | Where-Object { $_.SessionId -eq $session -and $_.Path -and
        $_.Path -match 'DeepCool|DeepCreative|Deep Cool|AK620' -and
        $_.ProcessName -notmatch 'service|update|unins|crash|webview|helper|fancontrol|setup' } |
        Select-Object -ExpandProperty Path -Unique
}
# Opt in with a local file containing the absolute Python executable path.
function Send-BoardBlackout {
    $pyFile=Join-Path $dir 'blackout-python.txt'
    if (!(Test-Path -LiteralPath $pyFile)) { return }
    $python=(Get-Content -LiteralPath $pyFile -Raw -Encoding UTF8).Trim()
    if (!(Test-Path -LiteralPath $python -PathType Leaf) -or (Split-Path $python -Leaf) -ine 'python.exe') { throw 'Check blackout-python.txt' }
    Start-Sleep -Milliseconds 1500
    $code=@'
import sys, time, threading, os
def timeout():
    os._exit(124)
timer = threading.Timer(10, timeout)
timer.daemon = True
timer.start()
from openrgb import OpenRGBClient
from openrgb.utils import RGBColor
client = OpenRGBClient('127.0.0.1', 6742)
boards = [d for d in client.devices if 'B850 MAX GAMING' in d.name.upper()]
if len(boards) != 1:
    sys.exit('Expected exactly one ASUS B850 MAX GAMING controller')
mb = boards[0]
if len(mb.leds) != 49 or [len(z.leds) for z in mb.zones] != [24, 0, 25]:
    sys.exit('Unexpected LED layout, expected 24/0/25')
mb.set_custom_mode()
for i in range(5):
    mb.set_colors([RGBColor(0, 0, 0)] * 49)
    time.sleep(0.3)
timer.cancel()
print('OpenRGB: sent 5 black frames to 49 motherboard LEDs')
'@
    $result=$code | & $python -P '-' 2>&1
    if ($LASTEXITCODE -ne 0) { throw "OpenRGB blackout failed ($LASTEXITCODE): $result" }
    Note "$result"
}
function Switch-Effect($name) {
    $uri=[Uri]::EscapeDataString($name)
    Start-Process -FilePath ("signalrgb://effect/apply/" + $uri)
    Note "Effect requested: $name"
}
function Set-Lighting([bool]$on) {
    $body=ConvertTo-Json -InputObject @{enabled=$on} -Compress
    $r=Invoke-RestMethod -Uri 'http://127.0.0.1:16038/api/v1/lighting/enabled' -Method Patch -Body $body -ContentType 'application/json' -TimeoutSec 3
    if ($r.data.attributes.enabled -ne $on) { throw 'Lighting change unconfirmed' }
    Note "SignalRGB enabled: $on"
}
function Save-State { $data | ConvertTo-Json | Set-Content -LiteralPath $state -Encoding UTF8 }
function Get-Dynamic {
    $app=Get-Process -Name SignalRgb -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$app -or !$app.Path) { throw 'Open SignalRGB first.' }
    $folder=Join-Path (Split-Path $app.Path) 'Effects\Dynamic'
    if (!(Test-Path -LiteralPath $folder -PathType Container)) { throw "Missing $folder" }
    return $folder
}
$black=@'
<!DOCTYPE html>
<html>
<head>
<title>DeskBlackout</title>
<meta description="All black for overnight use.">
<meta publisher="AA-PRO">
</head>
<body style="margin:0;background:#000">
<canvas id="sky" width="320" height="200"></canvas>
<script>
(function(){
var ctx=document.getElementById("sky").getContext("2d");
function draw(){
 ctx.fillStyle="#000000";
 ctx.fillRect(0,0,320,200);
 window.requestAnimationFrame(draw);
}
draw();
})();
</script>
</body>
</html>
'@
function Install-Black($folder) {
    $target=Join-Path $folder 'DeskBlackout.html'
    if (!(Test-Path -LiteralPath $target)) {
        [IO.File]::WriteAllText($target,$black)
        return $true
    }
    return $false
}
try {
    if ($Mode -eq 'Remove') {
        if (Test-Path $state) { throw 'Run Day before removing.' }
        foreach ($n in 'Night','Day') {
            $ln=Join-Path $desk "Desk $n.lnk"
            if ((Test-Path $ln) -and $shell.CreateShortcut($ln).Arguments.Contains($scriptFile)) { Remove-Item -LiteralPath $ln }
        }
        $target=Join-Path (Get-Dynamic) 'DeskBlackout.html'
        if ((Test-Path $target) -and ([IO.File]::ReadAllText($target) -eq $black)) { Remove-Item -LiteralPath $target }
        return
    }
    if ($Mode -eq 'Install') {
        if (Test-Path $state) { throw 'Run Day first.' }
        $folder=Get-Dynamic
        $apps=@(DisplayApps)
        $display=''
        if ($apps.Count) {
            Write-Host 'Choose ONLY the AK620 display app. Skip if it controls cooling or you are unsure.'
            for ($i=0;$i -lt $apps.Count;$i++) { Write-Host "$($i+1)  $($apps[$i])" }
            $answer=Read-Host 'Number of display app, or Enter to skip'
            if ($answer -match '^[1-9][0-9]*$' -and [int]$answer -le $apps.Count) {
                $display=$apps[([int]$answer-1)]
                Write-Host 'Night will close this app and may force it to exit. Day will restart it.'
                if ((Read-Host 'Type YES to enable display control') -ne 'YES') { $display='' }
            }
        } else { Write-Host 'No matching DeepCool user app found. Display control skipped.' }
        $null=Install-Black $folder
        $hash=''
        if ($display) { $hash=(Get-FileHash -LiteralPath $display).Hash }
        @{display=$display;hash=$hash;fallback='Desk Ember'} | ConvertTo-Json | Set-Content -LiteralPath $config -Encoding UTF8
        if ($PSCommandPath -ne $scriptFile) { Copy-Item -LiteralPath $PSCommandPath -Destination $scriptFile -Force }
        foreach ($n in 'Night','Day') {
            $ln=Join-Path $desk "Desk $n.lnk"
            $s=$shell.CreateShortcut($ln)
            if ((Test-Path $ln) -and !$s.Arguments.Contains($scriptFile)) { throw "Existing unrelated shortcut: $ln" }
            $s.TargetPath="$PSHOME\powershell.exe"
            $s.Arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$scriptFile+'" -Mode '+$n
            $s.IconLocation=if($n -eq 'Night'){"$env:SystemRoot\System32\shell32.dll,131"}else{"$env:SystemRoot\System32\shell32.dll,25"}
            $s.Save()
        }
        Write-Host "Installed Desk Night and Desk Day. Display app: $display"
        Write-Host 'Restart SignalRGB once to load DeskBlackout.'
        return
    }
    $lock=[Threading.Mutex]::new($false,'Local\AAProDeskLightsSwitch')
    try { $held=$lock.WaitOne(20000) } catch [Threading.AbandonedMutexException] { $held=$true }
    if (!$held) { throw 'Previous lighting switch still busy. Try again.' }
    $cfg=Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    $data=[pscustomobject]@{fallback=$false;closed=$false}
    if (Test-Path $state) { $data=Get-Content -LiteralPath $state -Raw | ConvertFrom-Json }
    $issues=@()
    try {
        $folder=Get-Dynamic
        if ($Mode -eq 'Night') {
            try { Set-Lighting $false }
            catch {
                Note $_.Exception.Message
                if (Install-Black $folder) { throw 'New SignalRGB install detected. Restart SignalRGB and click Night again.' }
                $data.fallback=$true
                Save-State
                Switch-Effect 'DeskBlackout'
            }
        } else {
            try { Set-Lighting $true }
            catch { Note $_.Exception.Message; $data.fallback=$true }
            if ($data.fallback) { Switch-Effect $cfg.fallback }
        }
    } catch { $issues+=$_.Exception.Message }
    if ($cfg.display) {
        try {
            if ((Get-FileHash -LiteralPath $cfg.display).Hash -ne $cfg.hash) { if ($Mode -eq 'Day') { $data.closed=$false }; throw 'Display app changed. Start the display app manually and reinstall Desk Lights.' }
            $session=(Get-Process -Id $PID).SessionId
            $p=@(Get-Process | Where-Object { $_.SessionId -eq $session -and $_.Path -eq $cfg.display })
            if ($Mode -eq 'Night' -and $p.Count) {
                $data.closed=$true
                Save-State
                foreach ($proc in $p) {
                    if (!$proc.HasExited) {
                        $null=$proc.CloseMainWindow()
                        if (!$proc.WaitForExit(1200)) { Stop-Process -InputObject $proc -ErrorAction Stop }
                    }
                }
                Note 'Closed selected display app'
            } elseif ($Mode -eq 'Day' -and $data.closed) {
                if (!$p.Count) { Start-Process -FilePath $cfg.display -WorkingDirectory (Split-Path $cfg.display) }
                $data.closed=$false
                Note 'Display app requested'
            }
        } catch { $issues+=$_.Exception.Message }
    }
    if ($Mode -eq 'Night' -or $data.closed) { Save-State }
    elseif (Test-Path $state) { Remove-Item -LiteralPath $state }
    if ($Mode -eq 'Night' -and !$issues.Count) {
        try { Send-BoardBlackout } catch { $issues+=$_.Exception.Message }
    }
    if ($issues.Count) { throw ($issues -join [Environment]::NewLine) }
    Note "$Mode completed"
} catch {
    Note $_.Exception.Message
    if ($Mode -in 'Night','Day') { $null=$shell.Popup($_.Exception.Message,0,'Desk lights',48) }
    else { throw }
} finally {
    if ($held) { $lock.ReleaseMutex() }
    if ($lock) { $lock.Dispose() }
}
