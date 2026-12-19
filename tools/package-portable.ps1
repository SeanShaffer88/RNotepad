[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[0-9]+\.[0-9]+\.[0-9]+$')][string]$Version,
    [Parameter(Mandatory)][string]$Executable,
    [Parameter(Mandatory)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$exe = Get-Item -LiteralPath $Executable
if ($exe.PSIsContainer) { throw 'Executable must be a file.' }
$out = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $out) { throw 'Output directory already exists.' }

# This is a format check, not a proof of build provenance or trust.
$stream = [IO.File]::OpenRead($exe.FullName)
$reader = [IO.BinaryReader]::new($stream)
try {
    if ($reader.ReadUInt16() -ne 0x5a4d) { throw 'Not a PE executable.' }
    $stream.Position = 0x3c
    $offset = $reader.ReadUInt32()
    if ($offset -gt $stream.Length - 6) { throw 'Invalid PE header offset.' }
    $stream.Position = $offset
    if ($reader.ReadUInt32() -ne 0x4550 -or $reader.ReadUInt16() -ne 0x8664) {
        throw 'Package requires a Windows x64 executable.'
    }
} finally {
    $reader.Dispose()
}

$root = Split-Path -Parent $PSScriptRoot
[IO.Directory]::CreateDirectory($out) | Out-Null
$zipName = "RNotepad-$Version-win-x64.zip"
$zipPath = Join-Path $out $zipName
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::Open($zipPath, [IO.Compression.ZipArchiveMode]::Create)
try {
    $files = @{
        'notepad.exe' = $exe.FullName
        'PORTABLE.txt' = (Join-Path $root 'docs\PORTABLE.txt')
        'LICENSE.txt' = (Join-Path $root 'LICENSE.txt')
    }
    foreach ($entry in ($files.Keys | Sort-Object)) {
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $zip, $files[$entry], $entry, [IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
} finally {
    $zip.Dispose()
}
$hash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $zipName" | Set-Content -LiteralPath (Join-Path $out 'SHA256SUMS.txt') -Encoding ascii
Get-Item -LiteralPath $zipPath, (Join-Path $out 'SHA256SUMS.txt')
