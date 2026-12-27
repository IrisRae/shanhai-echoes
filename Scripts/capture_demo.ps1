param(
    [Parameter(Mandatory)][string] $Player,
    [string] $Blender = 'D:\blender\blender.exe',
    [ValidateSet(24)][int] $FrameRate = 24
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$playerPath = (Resolve-Path -LiteralPath $Player).Path
$blenderPath = (Resolve-Path -LiteralPath $Blender).Path
if (Get-Process -Name blender,Unity -ErrorAction SilentlyContinue) {
    throw 'Wait for the active Blender or Unity editor before capture.'
}

$session = Join-Path $project ('Process\Capture_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
$frames = Join-Path $session 'frames'
[void][IO.Directory]::CreateDirectory($frames)
$playerLog = Join-Path $session 'player.log'
$playerArguments = @(
    '--capture-demo', ('"{0}"' -f $frames),
    '-logFile', ('"{0}"' -f $playerLog),
    '-screen-width', '1920', '-screen-height', '1080'
)
$runtime = Start-Process -FilePath $playerPath -ArgumentList $playerArguments -WindowStyle Normal -Wait -PassThru
if ($runtime.ExitCode -ne 0) { throw "Player exited with status $($runtime.ExitCode). See $playerLog" }

$target = Join-Path $project 'Media\walkthrough.mp4'
$encodeLog = Join-Path $session 'encoder.log'
& $blenderPath -b -t 4 --python-exit-code 2 -P (Join-Path $PSScriptRoot 'encode_demo.py') -- $frames $target $FrameRate > $encodeLog
if ($LASTEXITCODE -ne 0) { throw "MP4 encoding failed. See $encodeLog" }

$stills = Join-Path $project 'Media\Renders'
if (Test-Path -LiteralPath $stills) {
    & node (Join-Path $PSScriptRoot 'check_media.cjs') $target $stills (Join-Path $session 'media_check.json')
    if ($LASTEXITCODE -ne 0) { throw "Media differ from the assignment specifications. See $session" }
} else {
    Write-Output "Rendered walkthrough: $target"
}

$decodeLog = Join-Path $session 'decode.log'
& $blenderPath -b -t 2 --python-exit-code 2 -P (Join-Path $PSScriptRoot 'verify_walkthrough.py') -- $target $session > $decodeLog
if ($LASTEXITCODE -ne 0) { throw "Decoded frames failed verification. See $decodeLog" }
Write-Output (Join-Path $session 'decode_verification.json')
