import os
import csv
import tempfile
from src.text_processing.clean_ocr_text import clean_text, process_cleaning

def test_clean_text():
    # Test lowercase and newlines
    assert clean_text("Hello\nWorld") == "hello world"
    
    # Test whitespace collapse
    assert clean_text("  a   b\tc  ") == "a b c"
    
    # Test garbage removal
    assert clean_text("salt | sugar ^ water _") == "salt sugar water"
    
    # Test preservation of important chars
    assert clean_text("100g, 5.5% (e300) - fat: 2g/100ml") == "100g, 5.5% (e300) - fat: 2g/100ml"
    
    # Test empty or none
    assert clean_text(None) == ""
    assert clean_text("") == ""

def test_process_cleaning():
    with tempfile.TemporaryDirectory() as temp_dir:
        input_csv = os.path.join(temp_dir, "input.csv")
        output_csv = os.path.join(temp_dir, "output.csv")
        
        # Create dummy input
        with open(input_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["barcode", "image_type", "image_path", "extracted_text", "average_confidence", "total_regions", "status", "error_message"])
            writer.writeheader()
            writer.writerow({
                "barcode": "123",
                "image_type": "nutrition",
                "image_path": "path/1.jpg",
                "extracted_text": "FAT\n10g | SUGAR 5%",
                "average_confidence": "0.9",
                "total_regions": "10",
                "status": "success",
                "error_message": ""
            })
            
        process_cleaning(input_csv, output_csv)
        
        assert os.path.exists(output_csv)
        
        with open(output_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            assert len(rows) == 1
            assert rows[0]["cleaned_text"] == "fat 10g sugar 5%"
            assert rows[0]["barcode"] == "123"
