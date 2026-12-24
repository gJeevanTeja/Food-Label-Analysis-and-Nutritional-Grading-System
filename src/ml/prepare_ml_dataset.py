"""
prepare_ml_dataset.py — ML Dataset Preparation for FoodSense AI
================================================================
Reads the graded product features, applies feature engineering,
handles missing values, and writes the final ML-ready dataset.

Feature Engineering:
====================
Core features (from nutrition extraction):
    energy_kj, energy_kcal, fat_g, saturated_fat_g, carbohydrates_g,
    sugars_g, fiber_g, protein_g, salt_g, sodium_mg, additive_count

Derived features (added when source data is available):
    sugar_to_carb_ratio:    sugars_g / carbohydrates_g
        Represents how much of carbs are simple sugars (higher = worse)
    saturated_fat_ratio:    saturated_fat_g / fat_g
        Proportion of total fat that is saturated (higher = worse)
    fat_to_energy_ratio:    (fat_g * 9) / energy_kcal
        Fraction of calories from fat (dietary fat = 9 kcal/g)
    protein_to_energy_ratio: (protein_g * 4) / energy_kcal
        Fraction of calories from protein (protein = 4 kcal/g)
    salt_level_category:    ordinal 0/1/2 (low <= 0.3g, moderate <= 1.5g, high)
        Encodes the same salt thresholds used by the rule-based grader as a
        single numeric column so the imputer can handle it.
    additive_presence:      binary 0/1, whether any additives detected

All derived features are set to NaN when their dependencies are missing
(never fabricated).

Data leakage prevention:
    nutrition_score is excluded from features (it is calculated from
    the same inputs and would be perfectly correlated with the target).

Missing value policy:
    - Columns with >80% missing values are dropped (too sparse for ML)
    - Remaining NaN values are handled by the ML pipeline's imputer
    - Target (grade) rows with NaN are dropped
"""

from pathlib import Path
import logging
import pandas as pd

from src.ml.feature_schema import (
    EXCLUDE_COLUMNS,
    TARGET_COLUMN,
    compute_derived_features,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "extracted_features"
    / "product_grades.csv"
)

OUTPUT_DIR = BASE_DIR / "data" / "processed"
OUTPUT_FILE = OUTPUT_DIR / "ml_dataset.csv"

# Threshold: drop features that are missing in more than this percentage of rows
MISSING_THRESHOLD = 80.0


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add derived nutritional features to the dataframe.

    The formulas live in src/ml/feature_schema.py so that the training data
    and the Flask API always build features identically (no train/serve skew).
    Each derived value is NaN when its inputs are missing — never fabricated.

    Args:
        df (pd.DataFrame): Input dataframe with raw nutritional columns.

    Returns:
        pd.DataFrame: Dataframe with derived features appended.
    """
    derived_rows = df.apply(lambda row: compute_derived_features(row.to_dict()),
                            axis=1, result_type="expand")
    for col in derived_rows.columns:
        df[col] = derived_rows[col]

    logger.debug(f"Added derived features: {list(derived_rows.columns)}")
    return df


def main() -> None:
    """
    Prepare the ML dataset from the graded product features.
    """
    if not INPUT_FILE.exists():
        print(f"Error: Input file not found: {INPUT_FILE}")
        logger.error(f"Input file not found: {INPUT_FILE}")
        return

    df = pd.read_csv(INPUT_FILE)
    print(f"\n=== ML Dataset Preparation ===")
    print(f"Input rows: {len(df)}")
    print(f"Input columns: {list(df.columns)}")

    # ------------------------------------------------------------------
    # 1. Drop non-feature columns
    # ------------------------------------------------------------------
    columns_to_drop = [c for c in EXCLUDE_COLUMNS if c in df.columns]
    df = df.drop(columns=columns_to_drop)
    print(f"\nDropped non-feature columns: {columns_to_drop}")

    # ------------------------------------------------------------------
    # 2. Convert numeric columns
    # ------------------------------------------------------------------
    for col in df.columns:
        if col == TARGET_COLUMN:
            continue
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # ------------------------------------------------------------------
    # 3. Add derived features (before missing value filtering)
    # ------------------------------------------------------------------
    df = add_derived_features(df)
    print(f"\nAfter feature engineering: {len(df.columns)} columns")

    # ------------------------------------------------------------------
    # 4. Clean target column
    # ------------------------------------------------------------------
    df[TARGET_COLUMN] = df[TARGET_COLUMN].astype(str).str.strip()
    # Remove rows where grade is missing, 'nan', or empty
    invalid_target_mask = df[TARGET_COLUMN].isin(['nan', '', 'None']) | df[TARGET_COLUMN].isna()
    if invalid_target_mask.sum() > 0:
        print(f"\nDropping {invalid_target_mask.sum()} rows with invalid/missing grade.")
        df = df[~invalid_target_mask]

    # ------------------------------------------------------------------
    # 5. Drop high-missing-value features
    # ------------------------------------------------------------------
    feature_columns = [c for c in df.columns if c != TARGET_COLUMN]
    missing_pct = df[feature_columns].isna().mean().mul(100)
    high_missing = missing_pct[missing_pct > MISSING_THRESHOLD].index.tolist()

    if high_missing:
        print(f"\nDropping features with >{MISSING_THRESHOLD}% missing values:")
        for col in high_missing:
            print(f"  - {col}: {missing_pct[col]:.1f}% missing")
        df = df.drop(columns=high_missing)
    else:
        print(f"\nNo features exceed {MISSING_THRESHOLD}% missing threshold.")

    # ------------------------------------------------------------------
    # 6. Save
    # ------------------------------------------------------------------
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_FILE, index=False)

    print(f"\n=== Final ML Dataset ===")
    print(f"Rows:    {len(df)}")
    print(f"Columns: {len(df.columns)}")
    print(f"Features: {[c for c in df.columns if c != TARGET_COLUMN]}")

    print(f"\nGrade distribution:")
    grade_dist = df[TARGET_COLUMN].value_counts().sort_index()
    for grade, count in grade_dist.items():
        print(f"  Grade {grade}: {count} products")

    print(f"\nMissing values per feature:")
    feature_cols = [c for c in df.columns if c != TARGET_COLUMN]
    missing_info = df[feature_cols].isna().sum()
    for col, miss in missing_info.items():
        pct = miss / len(df) * 100
        print(f"  {col}: {miss} ({pct:.1f}%)")

    print(f"\nNote: Remaining NaN values will be handled by the ML pipeline's SimpleImputer.")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()