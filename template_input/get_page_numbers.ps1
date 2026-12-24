$docPath = "F:\FoodLabelAnalysisProject\FoodSense_AI_Documentation\FoodSense_AI_Major_Project_Report.docx"
$outTxt = "F:\FoodLabelAnalysisProject\template_input\exact_page_mapping.txt"

$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {
    $doc = $word.Documents.Open($docPath)
    $lines = @()
    
    # We can detect Section 2 by checking if $p.Range.Sections(1).Index == 2!
    foreach ($p in $doc.Paragraphs) {
        $secIndex = $p.Range.Sections.Item(1).Index
        if ($secIndex -ge 2) {
            $text = $p.Range.Text.Trim().Replace("`r", " ").Replace("`n", " ")
            $adjPage = $p.Range.Information(1) # wdActiveEndAdjustedPageNumber
            
            if ($text -match "^CHAPTER \d+" -or $text -match "^\d+\.\d+" -or $text -eq "REFERENCES") {
                $lines += "HEADING`t$adjPage`t$text"
            }
            elseif ($text -match "^Figure \d+\.\d+" -or $text -match "^Table \d+\.\d+") {
                $lines += "CAPTION`t$adjPage`t$text"
            }
        }
    }
    
    $lines | Out-File -FilePath $outTxt -Encoding utf8
    Write-Host "Wrote $($lines.Count) mapping lines to $outTxt"
    $doc.Close([ref]$false)
} catch {
    Write-Host "Error: $($_.Exception.Message)"
} finally {
    $word.Quit()
}
