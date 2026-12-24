import os
import csv
import tempfile
from src.analysis.nutrition_grader import grade_product, process_grading

def test_grade_product():
    # Test an excellent product
    row1 = {
        'sugars_g': '2.0',
        'saturated_fat_g': '1.0',
        'salt_g': '0.1',
        'energy_kcal': '100',
        'protein_g': '12.0',
        'fiber_g': '8.0',
        'additive_count': '0'
    }
    score, grade, exp = grade_product(row1)
    # 80 base + 10 protein + 10 fiber = 100
    assert score == 100
    assert grade == 'A'
    assert "Excellent protein source" in exp
    assert "Excellent fibre source" in exp
    assert "High sugar" not in exp
    
    # Test a terrible product
    row2 = {
        'sugars_g': '30.0',
        'saturated_fat_g': '10.0',
        'salt_g': '2.0',
        'energy_kcal': '450',
        'additive_count': '5',
        'protein_g': '',
        'fiber_g': ''
    }
    score2, grade2, exp2 = grade_product(row2)
    # 80 base - 20 (sugar) - 20 (sat_fat) - 20 (salt) - 10 (energy)
    #         - 10 (additives, capped) = 10 -> then clamped at the 0 floor
    # See docs/grading_methodology.md: the three main negative nutrients
    # each deduct 20 points so a single severe negative reaches grade C.
    assert score2 == 0
    assert grade2 == 'F'
    assert "High sugar" in exp2
    assert "High saturated fat" in exp2

def test_process_grading():
    with tempfile.TemporaryDirectory() as temp_dir:
        input_csv = os.path.join(temp_dir, "input.csv")
        output_csv = os.path.join(temp_dir, "output.csv")
        
        with open(input_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["barcode", "sugars_g", "protein_g"])
            writer.writeheader()
            writer.writerow({"barcode": "111", "sugars_g": "30", "protein_g": "15"})
            
        process_grading(input_csv, output_csv)
        
        assert os.path.exists(output_csv)
        
        with open(output_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            assert len(rows) == 1
            assert "nutrition_score" in rows[0]
            assert "grade" in rows[0]
            assert "grade_explanation" in rows[0]
