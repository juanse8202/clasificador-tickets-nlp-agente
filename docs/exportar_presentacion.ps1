# Exporta el HTML local a PDF con un perfil aislado de Edge.
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
$edgeOptions = @(
    'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    'C:\Program Files\Microsoft\Edge\Application\msedge.exe'
)
$edgePath = $edgeOptions | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $edgePath) { throw 'No se encontró Edge. Abrir PRESENTACION.html y usar Imprimir / PDF.' }
$profilePath = Join-Path $repoRoot ('.pytest-tmp/edge-presentacion-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $profilePath | Out-Null
$htmlPath = Join-Path $PSScriptRoot 'PRESENTACION.html'
$pdfPath = Join-Path $PSScriptRoot 'PRESENTACION.pdf'
$sourceUri = [Uri]::new($htmlPath).AbsoluteUri
$previousWrite = if (Test-Path -LiteralPath $pdfPath) { (Get-Item -LiteralPath $pdfPath).LastWriteTimeUtc } else { [DateTime]::MinValue }
$arguments = @('--headless', '--disable-gpu', '--no-first-run', '--no-pdf-header-footer',
    "--user-data-dir=`"$profilePath`"", "--print-to-pdf=`"$pdfPath`"", "`"$sourceUri`"")
$process = Start-Process -FilePath $edgePath -ArgumentList $arguments -WindowStyle Hidden -PassThru -Wait
if (-not (Test-Path -LiteralPath $pdfPath) -or (Get-Item -LiteralPath $pdfPath).LastWriteTimeUtc -le $previousWrite) {
    throw 'Edge no actualizó el PDF. Revisar la exportación antes de entregar.'
}
Write-Output $pdfPath
