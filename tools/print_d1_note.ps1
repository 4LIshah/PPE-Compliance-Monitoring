# Prints docs/report/D1_Technical_Note.html to PDF with Edge headless and reports the page count.
#   powershell -File tools\print_d1_note.ps1
$d = Join-Path $PSScriptRoot "..\docs\report" | Resolve-Path
$edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
if (-not (Test-Path $edge)) { $edge = "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe" }
$prof = Join-Path $env:TEMP "edge-print-profile"
$pdf = Join-Path $d "D1_Technical_Note.pdf"
$url = "file:///" + ((Join-Path $d "D1_Technical_Note.html") -replace '\\', '/')
& $edge --headless=new --disable-gpu --no-pdf-header-footer --user-data-dir=$prof "--print-to-pdf=$pdf" $url 2>$null | Out-Null
Start-Sleep 2
$t = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($pdf))
"pages: " + ([regex]::Matches($t, '/Type\s*/Page[^s]')).Count + "  size: " + (Get-Item $pdf).Length
