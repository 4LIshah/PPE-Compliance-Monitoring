# Opens docs\report\PPE_Project_Report.docx in Word, updates the table of contents, list of figures / tables and the
# caption numbers, saves it, exports the PDF next to it and prints the page count and chapter start pages.
# Usage (project root):  powershell -ExecutionPolicy Bypass -File tools\finish_word_report.ps1
$ErrorActionPreference = "Stop"
$docx = (Resolve-Path "docs\report\PPE_Project_Report.docx").Path
$pdf = [IO.Path]::ChangeExtension($docx, ".pdf")
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  $doc = $word.Documents.Open($docx)
  $doc.Fields.Update() | Out-Null
  foreach ($t in $doc.TablesOfContents) { $t.Update() }
  foreach ($t in $doc.TablesOfFigures) { $t.Update() }
  $doc.Repaginate()
  foreach ($t in $doc.TablesOfContents) { $t.Update() }
  foreach ($t in $doc.TablesOfFigures) { $t.Update() }
  $doc.Save()
  $doc.ExportAsFixedFormat($pdf, 17)
  "total pages: " + $doc.ComputeStatistics(2)
  foreach ($p in $doc.Paragraphs) {
    if ($p.Style.NameLocal -eq "Heading 1") { "{0,4}  {1}" -f $p.Range.Information(3), $p.Range.Text.Trim() }
  }
  $doc.Close()
} finally { $word.Quit() }
