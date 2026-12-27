$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Add-Type -Path (Join-Path $root 'Unity\Assets\Scripts\BornFlightSampler.cs')

# Integrate the density directly, independently of the closed-form CDF used by the game.
Add-Type -ReferencedAssemblies System.Core -TypeDefinition @'
using System;
public static class BornReference {
    public static double Probability(double u, double phase) {
        double sum = 0;
        for (int i = 0; i < 4096; i++) {
            double a = Math.PI * (i + 0.5) * u / 4096;
            double p = Math.Sin(a), q = Math.Sin(2 * a);
            sum += p*p + q*q + 2*p*q*Math.Cos(phase);
        }
        return sum * u / 4096;
    }
}
'@
$count = 8192
$rng = [Random]::new(20261123)
$checks = foreach ($phase in @(0, 0.8, 1.57, 2.4, 3.14159265)) {
    $sample = [double[]]::new($count)
    for ($i = 0; $i -lt $count; $i++) {
        $sample[$i] = [BornFlightSampler]::Quantile($rng.NextDouble(), $phase)
    }
    [Array]::Sort($sample)
    $maxError = 0.0
    $maxInverseError = 0.0
    for ($i = 1; $i -lt 100; $i++) {
        $u = $i / 100.0
        $expected = [BornReference]::Probability($u, $phase)
        $index = [Array]::BinarySearch($sample, $u)
        if ($index -lt 0) { $index = -bnot $index }
        $maxError = [Math]::Max($maxError, [Math]::Abs($index / [double]$count - $expected))
        $quantile = [BornFlightSampler]::Quantile($u, $phase)
        $maxInverseError = [Math]::Max($maxInverseError, [Math]::Abs([BornReference]::Probability($quantile, $phase) - $u))
    }
    [PSCustomObject]@{ phase=$phase; sampleCount=$count; integral=[BornReference]::Probability(1,$phase);
        maxEmpiricalCdfErrorOnGrid=$maxError; maxInverseCdfResidual=$maxInverseError }
}
$report = [PSCustomObject]@{ seed=20261123; integrationBins=4096; checks=$checks }
$report | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $root 'Process\Nautilus\born_sampling.json')
$checks | Format-Table
if ($checks.Where({[Math]::Abs($_.integral - 1) -gt 0.000001 -or $_.maxEmpiricalCdfErrorOnGrid -gt 0.025 -or $_.maxInverseCdfResidual -gt 0.000001}).Count) {
    throw 'Sampling deviates from the two-mode Born density.'
}
