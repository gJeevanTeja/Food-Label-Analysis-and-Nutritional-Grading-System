import os
import csv
import tempfile
from src.analysis.merge_product_features import merge_features

def test_merge_features():
    with tempfile.TemporaryDirectory() as temp_dir:
        meta_csv = os.path.join(temp_dir, "meta.csv")
        ing_csv = os.path.join(temp_dir, "ing.csv")
        nut_csv = os.path.join(temp_dir, "nut.csv")
        out_csv = os.path.join(temp_dir, "out.csv")
        
        # Meta
        with open(meta_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["code", "product_name", "brands"])
            writer.writeheader()
            writer.writerow({"code": "111", "product_name": "Test Product", "brands": "BrandX"})
            
        # Ing
        with open(ing_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["barcode", "detected_ingredients", "additive_count"])
            writer.writeheader()
            writer.writerow({"barcode": "111", "detected_ingredients": "sugar, salt", "additive_count": "0"})
            
        # Nut
        with open(nut_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=["barcode", "fat_g", "sugars_g"])
            writer.writeheader()
            writer.writerow({"barcode": "111", "fat_g": "10.0", "sugars_g": "5.0"})
            writer.writerow({"barcode": "222", "fat_g": "2.0", "sugars_g": "1.0"})
            
        merge_features(ing_csv, nut_csv, meta_csv, out_csv)
        
        assert os.path.exists(out_csv)
        
        with open(out_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            assert len(rows) == 2
            
            row_111 = next(r for r in rows if r['barcode'] == "111")
            assert row_111["product_name"] == "Test Product"
            assert row_111["brands"] == "BrandX"
            assert row_111["detected_ingredients"] == "sugar, salt"
            assert row_111["fat_g"] == "10.0"
            
            row_222 = next(r for r in rows if r['barcode'] == "222")
            assert row_222["product_name"] == ""
            assert row_222["fat_g"] == "2.0"
