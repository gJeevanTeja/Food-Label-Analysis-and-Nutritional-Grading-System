$docPath = "F:\FoodLabelAnalysisProject\FoodSense_AI_Documentation\FoodSense_AI_Major_Project_Report.docx"
$pdfPath = "F:\FoodLabelAnalysisProject\FoodSense_AI_Documentation\FoodSense_AI_Major_Project_Report.pdf"

Write-Host "Initializing Word COM Object..."
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = [Microsoft.Office.Interop.Word.WdAlertLevel]::wdAlertsNone

try {
    Write-Host "Opening Document: $docPath"
    $doc = $word.Documents.Open($docPath)
    
    # Calculate statistics
    $pageCount = $doc.ComputeStatistics(2) # wdStatisticPages
    $wordCount = $doc.ComputeStatistics(0) # wdStatisticWords
    Write-Host "Document Statistics:"
    Write-Host " - Total Pages: $pageCount"
    Write-Host " - Total Words: $wordCount"
    
    Write-Host "Exporting to PDF: $pdfPath"
    $doc.ExportAsFixedFormat($pdfPath, 17) # 17 = wdExportFormatPDF
    Write-Host "PDF Export Succeeded!"
    
    $doc.Close([ref]$false)
}
catch {
    Write-Host "An error occurred: $($_.Exception.Message)"
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
    [System.GC]::Collect()
    [System.GC]::WaitForPendingFinalizers()
    Write-Host "Word COM cleanup complete."
}
