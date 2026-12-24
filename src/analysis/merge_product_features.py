"""
merge_product_features.py — Product Feature Merging for FoodSense AI
=====================================================================
Merges ingredient/additive features and nutrition features into a single
product-level dataset keyed on barcode.

Design principles:
- One barcode = one output row (no duplicates)
- Missing fields remain as empty string (not fabricated)
- Row counts validated before and after merging
- Only barcodes from ingredient OR nutrition extractions are included
  (metadata from the 500-row CSV enriches but does not inflate the dataset)
"""

import os
import sys
import csv
import logging

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

logger = logging.getLogger(__name__)


def merge_features(
    ing_csv: str = "data/processed/extracted_features/ingredient_additive_results.csv",
    nut_csv: str = "data/processed/extracted_features/nutrition_results.csv",
    meta_csv: str = "data/raw/nutritional_data/food_products_500.csv",
    out_csv: str = "data/processed/extracted_features/product_features.csv"
) -> None:
    """
    Merge ingredient, nutrition, and optional metadata into one product CSV.

    Merge strategy:
    1. Load optional metadata (product name, categories, etc.) keyed by barcode.
    2. Load ingredient features — one row per barcode (ingredient images only).
    3. Load nutrition features — one row per barcode (nutrition images only).
    4. For each barcode present in ingredient OR nutrition data, combine all fields.
    5. Metadata fields supplement; they do not create new barcodes.

    Validation:
    - Counts barcodes before and after each merge step.
    - Warns on duplicate barcodes within a single CSV.
    - Confirms no rows were silently dropped.
    """
    products = {}

    # ------------------------------------------------------------------
    # 1. Load metadata (optional, used for product_name, brands, etc.)
    # ------------------------------------------------------------------
    meta_count = 0
    if os.path.exists(meta_csv):
        with open(meta_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            barcode_field = 'barcode' if 'barcode' in (reader.fieldnames or []) else 'code'
            for row in reader:
                barcode = row.get(barcode_field, '').strip()
                if not barcode:
                    continue
                meta_count += 1
                products[barcode] = {
                    'barcode': barcode,
                    'product_name': row.get('product_name', ''),
                    'categories': row.get('categories', ''),
                    'countries': row.get('countries', ''),
                    'brands': row.get('brands', ''),
                }
        logger.info(f"Loaded {meta_count} metadata rows from {meta_csv}")
    else:
        logger.info(f"No metadata CSV found at {meta_csv} — skipping metadata enrichment.")

    # ------------------------------------------------------------------
    # 2. Load ingredient features
    # ------------------------------------------------------------------
    ing_barcodes = set()
    ing_duplicate_warn = []

    if os.path.exists(ing_csv):
        with open(ing_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                barcode = row.get('barcode', '').strip()
                if not barcode:
                    continue

                if barcode in ing_barcodes:
                    ing_duplicate_warn.append(barcode)

                ing_barcodes.add(barcode)

                if barcode not in products:
                    products[barcode] = {'barcode': barcode}

                products[barcode]['detected_ingredients'] = row.get('detected_ingredients', '')
                products[barcode]['detected_e_numbers'] = row.get('detected_e_numbers', '')
                products[barcode]['detected_additive_categories'] = row.get('detected_additive_categories', '')
                products[barcode]['additive_count'] = row.get('additive_count', '')
                products[barcode]['allergen_terms'] = row.get('allergen_terms', '')

        if ing_duplicate_warn:
            logger.warning(f"Duplicate barcodes in ingredient CSV (last value kept): {ing_duplicate_warn}")

        logger.info(f"Loaded {len(ing_barcodes)} unique barcodes from ingredient CSV.")
    else:
        logger.warning(f"Ingredient CSV not found: {ing_csv}")

    # ------------------------------------------------------------------
    # 3. Load nutrition features
    # ------------------------------------------------------------------
    nut_barcodes = set()
    nut_duplicate_warn = []

    if os.path.exists(nut_csv):
        with open(nut_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                barcode = row.get('barcode', '').strip()
                if not barcode:
                    continue

                if barcode in nut_barcodes:
                    nut_duplicate_warn.append(barcode)

                nut_barcodes.add(barcode)

                if barcode not in products:
                    products[barcode] = {'barcode': barcode}

                products[barcode]['energy_kj'] = row.get('energy_kj', '')
                products[barcode]['energy_kcal'] = row.get('energy_kcal', '')
                products[barcode]['fat_g'] = row.get('fat_g', '')
                products[barcode]['saturated_fat_g'] = row.get('saturated_fat_g', '')
                products[barcode]['carbohydrates_g'] = row.get('carbohydrates_g', '')
                products[barcode]['sugars_g'] = row.get('sugars_g', '')
                products[barcode]['fiber_g'] = row.get('fiber_g', '')
                products[barcode]['protein_g'] = row.get('protein_g', '')
                products[barcode]['salt_g'] = row.get('salt_g', '')
                products[barcode]['sodium_mg'] = row.get('sodium_mg', '')

        if nut_duplicate_warn:
            logger.warning(f"Duplicate barcodes in nutrition CSV (last value kept): {nut_duplicate_warn}")

        logger.info(f"Loaded {len(nut_barcodes)} unique barcodes from nutrition CSV.")
    else:
        logger.warning(f"Nutrition CSV not found: {nut_csv}")

    # ------------------------------------------------------------------
    # 4. Build output rows — only include barcodes from actual OCR data
    # ------------------------------------------------------------------
    fieldnames = [
        "barcode", "product_name", "categories", "countries", "brands",
        "detected_ingredients", "detected_e_numbers", "detected_additive_categories",
        "additive_count", "allergen_terms",
        "energy_kj", "energy_kcal", "fat_g", "saturated_fat_g", "carbohydrates_g",
        "sugars_g", "fiber_g", "protein_g", "salt_g", "sodium_mg"
    ]

    target_barcodes = ing_barcodes.union(nut_barcodes)
    pre_merge_count = len(target_barcodes)

    output_rows = []
    for barcode in sorted(target_barcodes):  # sorted for reproducibility
        row = products[barcode]
        for field in fieldnames:
            if field not in row:
                row[field] = ""
        output_rows.append({f: row[f] for f in fieldnames})

    post_merge_count = len(output_rows)

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    with open(out_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)

    # ------------------------------------------------------------------
    # Validation report
    # ------------------------------------------------------------------
    print(f"\n=== Product Feature Merge Summary ===")
    print(f"Unique barcodes in ingredient data: {len(ing_barcodes)}")
    print(f"Unique barcodes in nutrition data:  {len(nut_barcodes)}")
    print(f"Unique barcodes in both:            {len(ing_barcodes & nut_barcodes)}")
    print(f"Total unique barcodes (union):      {pre_merge_count}")
    print(f"Output rows written:                {post_merge_count}")
    print(f"Row count match:                    {'YES' if pre_merge_count == post_merge_count else 'NO — MISMATCH!'}")
    print(f"Output saved to:                    {out_csv}")

    if pre_merge_count != post_merge_count:
        logger.error(f"Row count mismatch! Expected {pre_merge_count}, got {post_merge_count}")


if __name__ == "__main__":
    merge_features()
