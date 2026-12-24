import os
import sys
import csv
import glob

# Add project root to sys.path so 'src' module can be found
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from src.ocr.ocr_engine import extract_text

def parse_filename(filename):
    """
    Extracts barcode and image_type from filenames like 3175680011480_ingredients.jpg
    """
    base = os.path.splitext(filename)[0]
    parts = base.split('_', 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return base, ""

def process_all_images(raw_dir="data/raw/food_labels", processed_dir="data/processed", output_csv="ocr_results.csv"):
    os.makedirs(processed_dir, exist_ok=True)
    output_path = os.path.join(processed_dir, output_csv)

    # Gather all images, ensuring uniqueness case-insensitively on Windows
    unique_images = {}
    for ext in ["*.jpg", "*.jpeg", "*.png"]:
        for f in glob.glob(os.path.join(raw_dir, ext)):
            unique_images[os.path.normcase(os.path.abspath(f))] = f
        for f in glob.glob(os.path.join(raw_dir, ext.upper())):
            unique_images[os.path.normcase(os.path.abspath(f))] = f
    
    image_paths = list(unique_images.values())

    fieldnames = [
        "barcode",
        "image_type",
        "image_path",
        "extracted_text",
        "average_confidence",
        "total_regions",
        "preprocessing_method",
        "status",
        "error_message"
    ]

    results = []

    for idx, img_path in enumerate(image_paths, 1):
        filename = os.path.basename(img_path)
        print(f"Processing [{idx}/{len(image_paths)}]: {filename}")
        
        barcode, image_type = parse_filename(filename)
        
        try:
            result = extract_text(img_path)
            
            status = "success"
            error_message = result.get('error')
            if error_message:
                status = "error"
            
            results.append({
                "barcode": barcode,
                "image_type": image_type,
                "image_path": img_path,
                "extracted_text": result.get('text', ''),
                "average_confidence": result.get('confidence', 0.0),
                "total_regions": len(result.get('regions', [])),
                "preprocessing_method": result.get('preprocessing_method', ''),
                "status": status,
                "error_message": error_message if error_message else ""
            })
        except Exception as e:
            print(f"Failed processing {filename}: {e}")
            results.append({
                "barcode": barcode,
                "image_type": image_type,
                "image_path": img_path,
                "extracted_text": "",
                "average_confidence": 0.0,
                "total_regions": 0,
                "preprocessing_method": "",
                "status": "error",
                "error_message": str(e)
            })

    # Write all results to CSV at once, ensuring we overwrite the file completely
    with open(output_path, mode='w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    print(f"\nProcessing complete.")
    print(f"Total images found: {len(image_paths)}")
    print(f"Total rows saved: {len(results)}")
    
    if len(results) != len(image_paths):
        print(f"WARNING: The number of saved rows ({len(results)}) does not match the number of input images ({len(image_paths)}).")

if __name__ == "__main__":
    process_all_images()
