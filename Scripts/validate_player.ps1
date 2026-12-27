param([Parameter(Mandatory)][string] $Player)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$exe = (Resolve-Path -LiteralPath $Player).Path
$run = Join-Path $project ('Process\Player_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
[void][IO.Directory]::CreateDirectory($run)

function Invoke-PlayerCheck([string]$Mode) {
    $data = Join-Path $run ($Mode + '.json')
    $log = Join-Path $run ($Mode + '.log')
    $ready = Join-Path $run ($Mode + '-ready.txt')
    $arguments = @(('--' + $Mode), ('"{0}"' -f $data), '--ready-file', ('"{0}"' -f $ready),
                   '-screen-width', '1920', '-screen-height', '1080', '-screen-fullscreen', '0',
                   '-logFile', ('"{0}"' -f $log))
    $window = if ($Mode -eq 'benchmark') { 'Normal' } else { 'Hidden' }
    $process = Start-Process -FilePath $exe -ArgumentList $arguments -WindowStyle $window -PassThru
    $startUtc = $process.StartTime.ToUniversalTime()
    $peak = 0L
    try {
        while (!$process.WaitForExit(250)) {
            $process.Refresh()
            if (!$process.HasExited) { $peak = [Math]::Max($peak,$process.PeakWorkingSet64) }
            if (([DateTime]::UtcNow - $startUtc).TotalMinutes -gt 9) {
                $process.Kill()
                throw "$Mode timed out. See $log"
            }
        }
        $exitCode = $process.ExitCode
    } finally { $process.Dispose() }
    if (!(Test-Path -LiteralPath $data)) { throw "$Mode exited with $exitCode and produced no results. See $log" }
    $metrics = Get-Content -LiteralPath $data -Raw -Encoding UTF8 | ConvertFrom-Json
    $info = [ordered]@{ mode=$Mode; windowStyle=$window; exitCode=$exitCode; measured=$metrics; peakWorkingSetMiB=[Math]::Round($peak/1MB, 1) }
    if (Test-Path -LiteralPath $ready) {
        $first = [DateTime]::Parse([IO.File]::ReadAllText($ready),[Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::RoundtripKind)
        $info['processStartToFirstFrameSeconds'] = [Math]::Round(($first.ToUniversalTime() - $startUtc).TotalSeconds, 3)
    }
    return [PSCustomObject]$info
}

$results = @()
foreach ($mode in @('smoke','benchmark')) {
    $results += Invoke-PlayerCheck $mode
    $results | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $run 'results.json') -Encoding UTF8
}
Write-Output (Join-Path $run 'results.json')
if ($results.Where({$_.exitCode -ne 0}).Count -gt 0) { exit 1 }
