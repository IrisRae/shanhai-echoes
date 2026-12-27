param(
    [string]$ExportFolder = (Join-Path (Split-Path $PSScriptRoot) 'Blender/Landscape/export')
)

$ErrorActionPreference = 'Stop'
$art = Join-Path $PSScriptRoot 'Assets/Art'
$files = @('Environment.fbx', 'Route.json', 'MaterialPalette.json', 'landscape_manifest.json')
foreach ($file in $files) {
    if (!(Test-Path -LiteralPath (Join-Path $ExportFolder $file) -PathType Leaf)) {
        throw "Landscape export is missing $file"
    }
}
foreach ($file in $files) {
    Copy-Item -LiteralPath (Join-Path $ExportFolder $file) -Destination $art -Force
}

$textures = Join-Path $art 'Textures/Landscape'
$shaders = Join-Path $art 'Shaders'
foreach ($pair in @(@('unity_textures', $textures), @('unity_shaders', $shaders))) {
    $source = Join-Path $ExportFolder $pair[0]
    if (Test-Path -LiteralPath $source -PathType Container) {
        New-Item -ItemType Directory -Path $pair[1] -Force | Out-Null
        Get-ChildItem -LiteralPath $source | Copy-Item -Destination $pair[1] -Recurse -Force
    }
}
$heightmap = Join-Path $ExportFolder 'heightmap_1025.png'
if (Test-Path -LiteralPath $heightmap -PathType Leaf) {
    Copy-Item -LiteralPath $heightmap -Destination $art -Force
}
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $art 'Environment.fbx')
