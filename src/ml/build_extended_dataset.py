"""
build_extended_dataset.py — Extended Dataset Builder for FoodSense AI
=====================================================================
Combines the OCR-extracted products with food_products_500.csv to give the ML
pipeline enough rows to actually learn something.

LABEL TAXONOMY (read this before quoting any accuracy figure)
=============================================================
REAL LABEL
    food_products_500.csv contains a `nutriscore` column (A–E) that comes from
    OpenFoodFacts — an EXTERNAL, real label produced by the official
    Nutri-Score algorithm.  It is NOT used as this project's training target,
    because:
        * Nutri-Score is a different methodology from our A–F grader
        * its classes are A–E (there is no F, so it cannot express "very poor")
        * 56 of the 500 rows are 'unknown' / 'not-applicable'
    The column is preserved for EXPLORATORY analysis only (see the
    rule-vs-Nutri-Score agreement check in the evaluation report).

RULE-BASED LABEL
    `grade` computed by src/analysis/nutrition_grader.py from the nutritional
    values. This IS the training target, and it is explicitly a *deterministic
    function of the input features* — i.e. the model is a SURROGATE of the
    rule system.

PSEUDO-LABEL
    For the 500-row subset the `grade` does not exist in nature at all: we
    compute it ourselves from clean nutritional values. That is pseudo-labeled
    data. It is tagged with label_source="pseudo_rule_based_500" so every row
    can be traced back to its label origin.

WHAT THIS MEANS FOR EVALUATION
    Test accuracy on this dataset measures AGREEMENT WITH OUR OWN RULES on
    held-out rows. It is not real-world nutritional correctness, and the
    evaluation report states this next to every metric.

Output:
    data/processed/extended_ml_dataset.csv
    Columns: raw features + derived features + grade + label_source.
"""

from pathlib import Path
import logging
import pandas as pd
import numpy as np
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analysis.nutrition_grader import grade_product
from src.ml.feature_schema import (
    RAW_FEATURES,
    TARGET_COLUMN,
    compute_derived_features,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]

FOOD_500_CSV = BASE_DIR / "data" / "raw" / "nutritional_data" / "food_products_500.csv"
OCR_ML_CSV = BASE_DIR / "data" / "processed" / "ml_dataset.csv"
OUTPUT_CSV = BASE_DIR / "data" / "processed" / "extended_ml_dataset.csv"

# Column mapping from food_products_500 to our feature names
COLUMN_MAP = {
    "energy_100g": "energy_kj",       # food_products_500 stores kJ as energy_100g
    "fat_100g": "fat_g",
    "saturated_fat_100g": "saturated_fat_g",
    "carbohydrates_100g": "carbohydrates_g",
    "sugars_100g": "sugars_g",
    "fiber_100g": "fiber_g",
    "proteins_100g": "protein_g",
    "salt_100g": "salt_g",
    "sodium_100g": "sodium_mg",        # 500-row has sodium in g; converted to mg below
}


def count_additives_from_tags(tags_value) -> float:
    """
    Count additives from additives_tags.

    Returns NaN when the column is missing for a product — an absent
    additives_tags field means "unknown", NOT "contains no additives".
    We never turn missing data into a zero.
    """
    if tags_value is None or (isinstance(tags_value, float) and pd.isna(tags_value)):
        return np.nan
    text = str(tags_value).strip()
    if text == "" or text.lower() == "nan":
        return np.nan
    return float(len([t for t in text.split(",") if t.strip()]))


def build_extended_dataset() -> None:
    """Build the extended ML dataset (OCR rows + pseudo-labeled 500 rows)."""
    print("\n=== Building Extended ML Dataset ===")

    if not FOOD_500_CSV.exists():
        print(f"Warning: 500-row dataset not found at {FOOD_500_CSV}")
        print("Extended dataset will use OCR data only.")
        return

    df_500 = pd.read_csv(FOOD_500_CSV)
    print(f"Loaded 500-row dataset: {len(df_500)} rows")

    # ------------------------------------------------------------------
    # 1. Map columns to our feature names
    # ------------------------------------------------------------------
    df_mapped = pd.DataFrame()

    for src_col, dst_col in COLUMN_MAP.items():
        if src_col in df_500.columns:
            df_mapped[dst_col] = pd.to_numeric(df_500[src_col], errors="coerce")
        else:
            df_mapped[dst_col] = np.nan

    # Sodium in the 500-row dataset is g per 100g — convert to mg
    df_mapped["sodium_mg"] = df_mapped["sodium_mg"] * 1000

    # energy_kcal derived from kJ (energy_100g is kJ in this dataset)
    df_mapped["energy_kcal"] = df_mapped["energy_kj"] / 4.184

    # Additive count (NaN when unknown — see count_additives_from_tags)
    if "additives_tags" in df_500.columns:
        df_mapped["additive_count"] = df_500["additives_tags"].apply(count_additives_from_tags)
    else:
        df_mapped["additive_count"] = np.nan

    # ------------------------------------------------------------------
    # 2. Derived features (identical formulas to the OCR dataset)
    # ------------------------------------------------------------------
    derived = df_mapped.apply(lambda r: compute_derived_features(r.to_dict()),
                              axis=1, result_type="expand")
    df_mapped = pd.concat([df_mapped, derived], axis=1)

    # ------------------------------------------------------------------
    # 3. PSEUDO-LABEL: apply our rule-based grader to the clean values
    #    These labels are NOT real: they are generated by this project.
    # ------------------------------------------------------------------
    print("Applying rule-based grading to the 500-row dataset (PSEUDO-LABELS)...")
    grades = []
    for _, row in df_mapped.iterrows():
        _, grade, _ = grade_product(row.to_dict())
        grades.append(grade)
    df_mapped[TARGET_COLUMN] = grades
    df_mapped["label_source"] = "pseudo_rule_based_500"

    print("Grade distribution of the 500-row subset (rule-based / pseudo):")
    for g, c in df_mapped[TARGET_COLUMN].value_counts().sort_index().items():
        print(f"  Grade {g}: {c}")

    # ------------------------------------------------------------------
    # 4. Load OCR-extracted ML dataset (real label provenance: rule-based
    #    labels applied to OCR-extracted values)
    # ------------------------------------------------------------------
    ocr_rows = 0
    feature_cols = [c for c in RAW_FEATURES if c in df_mapped.columns]
    derived_cols = [c for c in derived.columns]

    if OCR_ML_CSV.exists():
        df_ocr = pd.read_csv(OCR_ML_CSV)
        df_ocr["label_source"] = "rule_based_ocr"
        ocr_rows = len(df_ocr)
        print(f"\nLoaded OCR-extracted dataset: {ocr_rows} rows")

        wanted = feature_cols + derived_cols + [TARGET_COLUMN, "label_source"]
        df_ocr_sel = df_ocr.reindex(columns=wanted)
        df_500_sel = df_mapped.reindex(columns=wanted)
        df_combined = pd.concat([df_ocr_sel, df_500_sel], ignore_index=True)
    else:
        print(f"\nNo OCR ML dataset found at {OCR_ML_CSV} — using 500-row only.")
        wanted = feature_cols + derived_cols + [TARGET_COLUMN, "label_source"]
        df_combined = df_mapped.reindex(columns=wanted).copy()

    # ------------------------------------------------------------------
    # 5. Final validation
    # ------------------------------------------------------------------
    df_combined = df_combined.dropna(subset=[TARGET_COLUMN])
    df_combined[TARGET_COLUMN] = df_combined[TARGET_COLUMN].astype(str).str.strip()

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_combined.to_csv(OUTPUT_CSV, index=False)

    print(f"\n=== Extended Dataset Summary ===")
    print(f"OCR-extracted rows:     {ocr_rows} (label_source=rule_based_ocr)")
    print(f"500-row dataset rows:   {len(df_500)} (label_source=pseudo_rule_based_500)")
    print(f"Total combined rows:    {len(df_combined)}")
    print(f"Features:               {feature_cols + derived_cols}")
    print(f"Target:                 {TARGET_COLUMN} (RULE-BASED, not Nutri-Score)")
    print(f"Real label available:   nutriscore (A-E) — kept for exploratory "
          f"analysis only, NOT used as the target")
    print(f"IMPORTANT LIMITATION:   accuracy on this data measures agreement with "
          f"our own rule grader.")
    print(f"Saved to: {OUTPUT_CSV}")


if __name__ == "__main__":
    build_extended_dataset()
