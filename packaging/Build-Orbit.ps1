$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot
$dist = Join-Path $project 'dist'
$null = New-Item -ItemType Directory -Force -Path $dist
$work = New-Item -ItemType Directory -Path (Join-Path $dist ([guid]::NewGuid().ToString('N')))
$payload = Join-Path $work.FullName 'Orbit.zip'
$output = Join-Path $work.FullName 'Elleson-Remote-Orbit.exe'
$items = @('host.py','chat.py','ink.py','orbit.py','orbit_console.py','overlay_windows.py',
           'README.md','requirements.txt','Launch-Orbit.bat','Start-Windows.bat',
           'web','cloudflare','runtime-x64')
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
try {
    $zip = [IO.Compression.ZipFile]::Open($payload, 'Create')
    try {
        foreach ($item in $items) {
            $path = Get-Item -LiteralPath (Join-Path $project $item)
            $files = if ($path.PSIsContainer) { Get-ChildItem -LiteralPath $path.FullName -Recurse -File } else { $path }
            foreach ($file in $files) {
                $relative = $file.FullName.Substring($project.Length + 1).Replace('\', '/')
                $null = [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $file.FullName, $relative, 'Optimal')
            }
        }
    } finally { $zip.Dispose() }
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    & $compiler /nologo /target:exe /platform:x64 /optimize+ "/out:$output" "/resource:$payload,Orbit.zip" /reference:System.IO.Compression.dll (Join-Path $PSScriptRoot 'OrbitLauncher.cs')
    if ($LASTEXITCODE) { throw "Orbit compilation failed ($LASTEXITCODE)." }
    Copy-Item -LiteralPath $output -Destination (Join-Path $dist 'Elleson-Remote-Orbit.exe') -Force
} finally {
    if ($work.Parent.FullName -eq (Get-Item -LiteralPath $dist).FullName -and $work.Name -match '^[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $work.FullName -Recurse -Force
    }
}
