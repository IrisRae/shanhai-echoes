param(
    [Parameter(Mandatory)][string] $Player,
    [ValidateSet('smoke','benchmark-vsync','benchmark-cap','capture-polish')][string] $Mode
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$playerPath = (Resolve-Path -LiteralPath $Player).Path
$work = Join-Path $root 'Process/VisualPolish'
$ready = Join-Path $work "$Mode-first-frame.txt"
$log = Join-Path $work "$Mode-player.log"
$destination = if ($Mode -eq 'capture-polish') { Join-Path $work 'runtime' } else { Join-Path $work "$Mode.json" }
$params = @("--$Mode", ('"{0}"' -f $destination), '--flight-seed', '20261123',
    '--ready-file', ('"{0}"' -f $ready), '-logFile', ('"{0}"' -f $log),
    '-screen-width','1920','-screen-height','1080','-screen-fullscreen','0')
$window = if ($Mode -eq 'smoke') { 'Hidden' } else { 'Normal' }
$process = Start-Process -FilePath $playerPath -ArgumentList $params -WindowStyle $window -PassThru
$started = $process.StartTime.ToUniversalTime()
Write-Output ("Started {0} PID {1}" -f $Mode, $process.Id)
if (!$process.WaitForExit(600000)) {
    $process.Kill()
    throw "$Mode exceeded ten minutes. See $log."
}
if ($process.ExitCode -ne 0) { throw "$Mode exited with code $($process.ExitCode). See $log." }
if (!(Test-Path -LiteralPath $destination)) { throw "$Mode produced no output. See $log." }
if ($Mode -ne 'capture-polish' -and (Get-Item -LiteralPath $destination).LastWriteTimeUtc -lt $started) {
    throw "$Mode produced no fresh output. See $log."
}
if (Test-Path -LiteralPath $ready) {
    $finished = [DateTime]::Parse([IO.File]::ReadAllText($ready), [Globalization.CultureInfo]::InvariantCulture,
        [Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime()
    $data = [ordered]@{ mode = $Mode; processStartToFirstFrameSeconds = [Math]::Round(($finished - $started).TotalSeconds, 3) }
    $data | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $work "$Mode-startup.json") -Encoding UTF8
}
if ($Mode -eq 'capture-polish') {
    $first = Get-Item -LiteralPath (Join-Path $destination 'frame_00036.png')
    $second = Get-Item -LiteralPath (Join-Path $destination 'frame_00156.png')
    if ($first.Length -eq $second.Length) { throw "The capture looks blank. See $log." }
}
Write-Output $destination
