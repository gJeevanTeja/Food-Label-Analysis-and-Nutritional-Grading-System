import os
import csv
import time
import requests
from urllib.parse import urlparse

# Constants
CSV_PATH = "data/raw/nutritional_data/food_products_500.csv"
OUTPUT_DIR = "data/raw/food_labels"
METADATA_CSV = "data/raw/image_metadata.csv"
USER_AGENT = "FoodLabelAnalysisProject/1.0 (student project)"

def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)

def get_extension(url):
    parsed = urlparse(url)
    ext = os.path.splitext(parsed.path)[1].lower()
    if ext not in ['.jpg', '.jpeg', '.png', '.webp']:
        ext = '.jpg'
    return ext

def download_image(url, filepath):
    headers = {"User-Agent": USER_AGENT}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        content = response.content
        if len(content) < 5000: # skip very small files (<5KB)
            return False
        with open(filepath, 'wb') as f:
            f.write(content)
        return True
    except Exception:
        return False

def main():
    print("Starting food-label image collection...\n")
    ensure_dir(OUTPUT_DIR)
    
    # Read existing metadata to avoid duplicates
    existing_images = set()
    if os.path.exists(METADATA_CSV):
        with open(METADATA_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing_images.add((row['barcode'], row['image_type']))
    else:
        with open(METADATA_CSV, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['image_id', 'barcode', 'product_name', 'project_category', 'image_type', 'filename', 'source', 'image_url', 'width', 'height', 'quality', 'download_status'])
    
    target_counts = {
        "Biscuits & Cookies": 5,
        "Chips & Snacks": 5,
        "Drinks": 5,
        "Dairy & Milk Products": 5
    }
    
    current_counts = {k: 0 for k in target_counts}
    stats = {
        "total_selected": 0,
        "total_downloaded": 0,
        "ingredients": 0,
        "nutrition": 0,
        "other": 0,
        "failed": 0,
        "skipped": 0
    }
    
    headers = {"User-Agent": USER_AGENT}
    
    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        for row in reader:
            barcode = row['barcode']
            cat = row['project_category']
            
            group = None
            if cat == "Biscuits & Cookies":
                group = "Biscuits & Cookies"
            elif cat == "Chips & Snacks":
                group = "Chips & Snacks"
            elif cat in ["Soft Drinks", "Juices & Fruit Drinks"]:
                group = "Drinks"
            elif cat == "Dairy & Milk Products":
                group = "Dairy & Milk Products"
                
            if not group or current_counts[group] >= target_counts[group]:
                continue
                
            # fetch API
            api_url = f"https://world.openfoodfacts.org/api/v0/product/{barcode}.json"
            try:
                resp = requests.get(api_url, headers=headers, timeout=10)
                resp.raise_for_status()
                data = resp.json()
            except Exception:
                stats["failed"] += 1
                stats["skipped"] += 1
                time.sleep(1)
                continue
                
            product = data.get('product', {})
            if not product:
                stats["skipped"] += 1
                time.sleep(1)
                continue
                
            img_ingredients = product.get('image_ingredients_url')
            img_nutrition = product.get('image_nutrition_url')
            img_other = product.get('image_packaging_url') or product.get('image_url') or product.get('image_front_url')
            
            if not img_ingredients and not img_nutrition and not img_other:
                stats["skipped"] += 1
                time.sleep(1)
                continue
                
            print(f"Category: {cat}")
            print(f"Product {current_counts[group] + 1}/{target_counts[group]}: {row['product_name']} ({barcode})")
            
            downloaded_any = False
            
            to_download = [
                ('ingredients', img_ingredients),
                ('nutrition', img_nutrition)
            ]
            
            if not img_ingredients and not img_nutrition:
                to_download.append(('other', img_other))
            
            for img_type, url in to_download:
                if not url:
                    continue
                if (barcode, img_type) in existing_images:
                    continue
                    
                ext = get_extension(url)
                filename = f"{barcode}_{img_type}{ext}"
                filepath = os.path.join(OUTPUT_DIR, filename)
                
                success = download_image(url, filepath)
                if success:
                    print(f"Downloaded {img_type} image")
                    stats["total_downloaded"] += 1
                    stats[img_type] += 1
                    downloaded_any = True
                    
                    with open(METADATA_CSV, 'a', encoding='utf-8', newline='') as mf:
                        mwriter = csv.writer(mf)
                        image_id = f"{barcode}_{img_type}"
                        mwriter.writerow([image_id, barcode, row['product_name'], cat, img_type, filename, "Open Food Facts", url, "", "", "acceptable", "success"])
                else:
                    stats["failed"] += 1
            
            if downloaded_any:
                current_counts[group] += 1
                stats["total_selected"] += 1
                print()
            else:
                stats["skipped"] += 1
                
            time.sleep(1.5)
            
            # Check if done
            if all(current_counts[g] >= target_counts[g] for g in target_counts):
                break

    print("\nFinal Summary:")
    print(f"Total products selected: {stats['total_selected']}")
    print(f"Total images downloaded: {stats['total_downloaded']}")
    print(f"Ingredients images: {stats['ingredients']}")
    print(f"Nutrition images: {stats['nutrition']}")
    print(f"Other images: {stats['other']}")
    print(f"Failed downloads: {stats['failed']}")
    print(f"Skipped products: {stats['skipped']}")
    
    print("\nExact output paths:")
    for root, _, files in os.walk(OUTPUT_DIR):
        for f in files:
            print(os.path.abspath(os.path.join(root, f)))
    print(os.path.abspath(METADATA_CSV))

if __name__ == "__main__":
    main()
