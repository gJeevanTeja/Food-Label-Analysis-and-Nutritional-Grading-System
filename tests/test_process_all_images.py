import os
import csv
import tempfile
from PIL import Image
from unittest.mock import patch

from src.ocr.process_all_images import process_all_images, parse_filename

def test_parse_filename():
    barcode, img_type = parse_filename("3175680011480_ingredients.jpg")
    assert barcode == "3175680011480"
    assert img_type == "ingredients"

    barcode, img_type = parse_filename("12345.png")
    assert barcode == "12345"
    assert img_type == ""

@patch("src.ocr.process_all_images.extract_text")
def test_process_all_images_creates_csv(mock_extract):
    mock_extract.return_value = {
        'text': 'mock text',
        'confidence': 0.95,
        'regions': [{'box': [], 'text': 'mock text', 'confidence': 0.95}],
        'error': None
    }

    with tempfile.TemporaryDirectory() as raw_dir, tempfile.TemporaryDirectory() as processed_dir:
        # Create dummy images
        img1_path = os.path.join(raw_dir, "111_front.jpg")
        img2_path = os.path.join(raw_dir, "222_nutrition.png")
        
        Image.new('RGB', (10, 10)).save(img1_path)
        Image.new('RGB', (10, 10)).save(img2_path)
        
        process_all_images(raw_dir=raw_dir, processed_dir=processed_dir, output_csv="test_results.csv")
        
        output_csv = os.path.join(processed_dir, "test_results.csv")
        assert os.path.exists(output_csv)
        
        with open(output_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            assert len(rows) == 2
            
            barcodes = {row['barcode'] for row in rows}
            assert "111" in barcodes
            assert "222" in barcodes
            
            for row in rows:
                assert row['status'] == 'success'
                assert row['extracted_text'] == 'mock text'
                assert row['error_message'] == ''
