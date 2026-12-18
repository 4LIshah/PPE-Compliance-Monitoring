# Builds docs/report/Final_Report.html from its parts + result JSONs, prints it to PDF with Edge headless,
# reports the page count, and writes the one-file copy Final_Report_standalone.html.
#   powershell -File tools\print_final_report.ps1
$root = Join-Path $PSScriptRoot ".." | Resolve-Path
& (Join-Path $root ".venv\Scripts\python.exe") (Join-Path $root "tools\build_final_report.py")
$d = Join-Path $root "docs\report"
$edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
if (-not (Test-Path $edge)) { $edge = "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe" }
$prof = Join-Path $env:TEMP "edge-print-profile"
$pdf = Join-Path $d "Final_Report.pdf"
$url = "file:///" + ((Join-Path $d "Final_Report.html") -replace '\\', '/')
& $edge --headless=new --disable-gpu --no-pdf-header-footer --user-data-dir=$prof "--print-to-pdf=$pdf" $url 2>$null | Out-Null
Start-Sleep 2
$t = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($pdf))
"pages: " + ([regex]::Matches($t, '/Type\s*/Page[^s]')).Count + "  size: " + (Get-Item $pdf).Length
# one-file copy with the figures embedded (open directly in Chrome)
& (Join-Path $root ".venv\Scripts\python.exe") (Join-Path $root "tools\make_standalone_report.py")
