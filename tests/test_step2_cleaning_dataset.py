"""
STEP 2 verification — cleaned OCR dataset integrity.

Runs the real OCR results CSV through the cleaning module and asserts that:
  - the same number of images/rows survive
  - no row with content becomes empty
  - numeric tokens (nutrition values) are preserved
  - E-numbers are preserved
  - nutrition / ingredient keywords survive cleaning
"""

import os
import csv
import re
import tempfile

from src.text_processing.clean_ocr_text import (
    clean_text,
    count_e_numbers,
    count_numbers,
    process_cleaning,
)

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW_OCR_CSV = os.path.join(PROJECT_ROOT, "data", "processed", "ocr_results.csv")

# Nutrient and ingredient tokens that must survive cleaning
NUTRITION_KEYWORDS = [
    "energy", "fat", "saturat", "carbohydr", "sugar", "protein",
    "fibre", "fiber", "salt", "sodium", "kcal", "kj",
]
INGREDIENT_KEYWORDS = ["ingredients", "sugar", "salt", "water", "flour", "milk"]


def _read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_cleaned_dataset_preserves_content():
    if not os.path.exists(RAW_OCR_CSV):
        # Nothing to verify in a fresh checkout without OCR output
        return

    with tempfile.TemporaryDirectory() as tmp:
        out_csv = os.path.join(tmp, "cleaned.csv")
        process_cleaning(RAW_OCR_CSV, out_csv)

        original_rows = _read(RAW_OCR_CSV)
        cleaned_rows = _read(out_csv)

    # 1. Same number of images remain, no rows disappear
    assert len(cleaned_rows) == len(original_rows)

    lost_rows = 0
    numbers_before = numbers_after = 0
    e_before = e_after = 0
    keyword_hits = {k: 0 for k in NUTRITION_KEYWORDS + INGREDIENT_KEYWORDS}

    for orig, clean in zip(original_rows, cleaned_rows):
        raw = orig.get("extracted_text", "") or ""
        cleaned = clean.get("cleaned_text", "") or ""

        # 2. No row with content is emptied by cleaning
        if raw.strip() and not cleaned.strip():
            lost_rows += 1

        numbers_before += count_numbers(raw.lower())
        numbers_after += count_numbers(cleaned)
        e_before += count_e_numbers(raw.lower())
        e_after += count_e_numbers(cleaned)

        lowered = cleaned.lower()
        for kw in keyword_hits:
            if kw in lowered:
                keyword_hits[kw] += 1

    assert lost_rows == 0, f"{lost_rows} rows lost their content during cleaning"

    # 3. Nutrition numbers remain present
    assert numbers_after >= numbers_before, (
        f"Numbers lost: {numbers_before} before vs {numbers_after} after"
    )

    # 4. E-numbers remain present
    assert e_after >= e_before, (
        f"E-numbers lost: {e_before} before vs {e_after} after"
    )

    # 5. Ingredient / nutrition information remains present
    assert sum(keyword_hits.values()) > 0, "No nutrition or ingredient keywords survived"


def test_clean_text_preserves_nutrition_line():
    text = "Energie 1996 kJ / 476 kcal — Matières grasses 19g, dont saturés 6,3g. E322, E471"
    cleaned = clean_text(text)

    assert "1996" in cleaned
    assert "476" in cleaned
    assert "6,3" in cleaned
    assert "e322" in cleaned
    assert "e471" in cleaned
    assert "matières grasses" in cleaned          # accented text preserved
    assert "kJ".lower() in cleaned and "kcal" in cleaned
