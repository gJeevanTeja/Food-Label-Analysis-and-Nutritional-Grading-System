import os
import csv
import tempfile
from src.analysis.nutrition_extractor import extract_nutrition, process_extraction

def test_extract_nutrition():
    text = "energy 2000 kj 450 kcal fat 10,5g of which saturates 2.5 g carbohydrates 50 g sugars 20g fibre 5g protein 15g salt 1.2g sodium 480 mg"
    res = extract_nutrition(text)
    
    assert res['energy_kj'] == "2000.0"
    assert res['energy_kcal'] == "450.0"
    assert res['fat_g'] == "10.5"
    assert res['saturated_fat_g'] == "2.5"
    assert res['carbohydrates_g'] == "50.0"
    assert res['sugars_g'] == "20.0"
    assert res['fiber_g'] == "5.0"
    assert res['protein_g'] == "15.0"
    assert res['salt_g'] == "1.2"
    assert res['sodium_mg'] == "480.0"
    assert res['extraction_status'] == "success"
    
    text2 = "invalid data with no nutrition values"
    res2 = extract_nutrition(text2)
    assert res2['extraction_status'] == "empty"
    assert res2['fat_g'] == ""

def test_process_extraction():
    with tempfile.TemporaryDirectory() as temp_dir:
        input_csv = os.path.join(temp_dir, "input.csv")
        output_csv = os.path.join(temp_dir, "output.csv")
        
        with open(input_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["barcode", "image_type", "image_path", "cleaned_text", "average_confidence"])
            writer.writeheader()
            # Row 1: nutrition
            writer.writerow({
                "barcode": "111",
                "image_type": "nutrition",
                "image_path": "1.jpg",
                "cleaned_text": "fat 10,5g",
                "average_confidence": "0.9"
            })
            # Row 2: ingredients (should be skipped)
            writer.writerow({
                "barcode": "222",
                "image_type": "ingredients",
                "image_path": "2.jpg",
                "cleaned_text": "sugar, salt",
                "average_confidence": "0.9"
            })
            
        process_extraction(input_csv, output_csv)
        
        assert os.path.exists(output_csv)
        
        with open(output_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            assert len(rows) == 1
            assert rows[0]["barcode"] == "111"
            assert rows[0]["fat_g"] == "10.5"
            # Only 1 of 7 core fields was extracted -> "partial", not "success"
            assert rows[0]["extraction_status"] == "partial"
