import os
import csv
import tempfile
from src.analysis.ingredient_additive_extractor import extract_features, process_extraction

def test_extract_features():
    text = "ingredients: water, sugar, milk, preservative e202, colour e-100, celery."
    res = extract_features(text)
    
    assert "water" in res["detected_ingredients"]
    assert "sugar" in res["detected_ingredients"]
    # E-numbers are normalized to the canonical uppercase form (E202, E100)
    assert set(res["detected_e_numbers"].split(", ")) == {"E202", "E100"}
    assert res["additive_count"] == 2
    assert "preservative" in res["detected_additive_categories"]
    assert "colour" in res["detected_additive_categories"]
    assert "milk" in res["allergen_terms"]
    assert "celery" in res["allergen_terms"]
    # Status vocabulary: section_found | fallback_scan | no_section |
    # section_empty | empty  ('success' is not used by this module)
    assert res["extraction_status"] == "section_found"

def test_process_extraction():
    with tempfile.TemporaryDirectory() as temp_dir:
        input_csv = os.path.join(temp_dir, "input.csv")
        output_csv = os.path.join(temp_dir, "output.csv")
        
        with open(input_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["barcode", "image_type", "image_path", "cleaned_text"])
            writer.writeheader()
            # Row 1: ingredients
            writer.writerow({
                "barcode": "111",
                "image_type": "ingredients",
                "image_path": "1.jpg",
                "cleaned_text": "sugar e330 milk"
            })
            # Row 2: nutrition (should be skipped)
            writer.writerow({
                "barcode": "222",
                "image_type": "nutrition",
                "image_path": "2.jpg",
                "cleaned_text": "fat 10g"
            })
            
        process_extraction(input_csv, output_csv)
        
        assert os.path.exists(output_csv)
        
        with open(output_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            assert len(rows) == 1
            assert rows[0]["barcode"] == "111"
            assert rows[0]["additive_count"] == "1"
            assert "sugar" in rows[0]["detected_ingredients"]
            assert "E330" in rows[0]["detected_e_numbers"]
            assert "milk" in rows[0]["allergen_terms"]
