"""
feature_schema.py — Single source of truth for ML features (FoodSense AI)

WHY THIS MODULE EXISTS
-----------------------
The same feature formulas must be used when the model is TRAINED and when a
prediction is SERVED through the API. Duplicating the formulas in two places
is how train/serve skew bugs happen, so both sides import from here.

Raw features (extracted directly from the label):
    energy_kj, energy_kcal, fat_g, saturated_fat_g, carbohydrates_g,
    sugars_g, fiber_g, protein_g, salt_g, sodium_mg, additive_count

Derived features (documented, never fabricated — NaN when inputs are missing):
    sugar_to_carb_ratio     sugars_g / carbohydrates_g
                            Share of carbohydrate that is simple sugar.
    saturated_fat_ratio     saturated_fat_g / fat_g
                            Proportion of total fat that is saturated.
    fat_to_energy_ratio     (fat_g * 9) / energy_kcal
                            Fraction of calories coming from fat (9 kcal/g).
    protein_to_energy_ratio (protein_g * 4) / energy_kcal
                            Fraction of calories coming from protein (4 kcal/g).
    salt_level_category     ordinal 0/1/2 from the grader's salt thresholds
                            (<=0.3 g low, <=1.5 g moderate, >1.5 g high).
    additive_presence       1.0 when additive_count > 0 else 0.0

Data-leakage note: `nutrition_score` and `grade` are NEVER features — the
score is the grader's own output and the grade is the target.
"""

import math

# Raw (directly extracted) feature columns, in canonical order
RAW_FEATURES = [
    "energy_kj",
    "energy_kcal",
    "fat_g",
    "saturated_fat_g",
    "carbohydrates_g",
    "sugars_g",
    "fiber_g",
    "protein_g",
    "salt_g",
    "sodium_mg",
    "additive_count",
]

# Derived feature columns, in canonical order
DERIVED_FEATURES = [
    "sugar_to_carb_ratio",
    "saturated_fat_ratio",
    "fat_to_energy_ratio",
    "protein_to_energy_ratio",
    "salt_level_category",
    "additive_presence",
]

# Everything the model may see
ALL_FEATURES = RAW_FEATURES + DERIVED_FEATURES

TARGET_COLUMN = "grade"

# Columns that must never be used as features
EXCLUDE_COLUMNS = [
    "data_source", "label_source", "barcode", "product_name", "categories",
    "countries", "brands", "detected_ingredients", "detected_e_numbers",
    "detected_additive_categories", "allergen_terms", "grade_explanation",
    "nutrition_score",
]


def _to_float(value) -> float | None:
    """Return a float, or None when the value is missing/unusable."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        value = value.strip()
        if value == "" or value.lower() in {"nan", "none", "null"}:
            return None
        value = value.replace(",", ".")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def compute_derived_features(row: dict) -> dict:
    """
    Compute the derived features for ONE product row.

    Every value is None when its inputs are missing or the denominator is
    zero — missing data is never replaced by an invented number.

    Args:
        row (dict): mapping containing the raw feature columns.

    Returns:
        dict with the DERIVED_FEATURES keys.
    """
    sugars = _to_float(row.get("sugars_g"))
    carbs = _to_float(row.get("carbohydrates_g"))
    sat_fat = _to_float(row.get("saturated_fat_g"))
    fat = _to_float(row.get("fat_g"))
    energy = _to_float(row.get("energy_kcal"))
    protein = _to_float(row.get("protein_g"))
    salt = _to_float(row.get("salt_g"))
    additives = _to_float(row.get("additive_count"))

    out = {name: None for name in DERIVED_FEATURES}

    if sugars is not None and carbs is not None and carbs > 0:
        out["sugar_to_carb_ratio"] = sugars / carbs

    if sat_fat is not None and fat is not None and fat > 0:
        out["saturated_fat_ratio"] = sat_fat / fat

    if fat is not None and energy is not None and energy > 0:
        out["fat_to_energy_ratio"] = (fat * 9.0) / energy

    if protein is not None and energy is not None and energy > 0:
        out["protein_to_energy_ratio"] = (protein * 4.0) / energy

    if salt is not None:
        if salt <= 0.3:
            out["salt_level_category"] = 0.0
        elif salt <= 1.5:
            out["salt_level_category"] = 1.0
        else:
            out["salt_level_category"] = 2.0

    if additives is not None:
        out["additive_presence"] = 1.0 if additives > 0 else 0.0

    return out


def build_feature_row(nutrition_features: dict,
                      ingredient_features: dict | None = None) -> dict:
    """
    Build one complete feature row from extraction outputs.

    Used by the Flask API so a served prediction is built with exactly the
    same formulas as the training data.

    Args:
        nutrition_features: output of extract_nutrition().
        ingredient_features: output of extract_features() (optional).

    Returns:
        dict with RAW_FEATURES + DERIVED_FEATURES. Missing values are None.
    """
    nutrition_features = nutrition_features or {}
    ingredient_features = ingredient_features or {}

    raw = {}
    for name in RAW_FEATURES:
        if name == "additive_count":
            value = ingredient_features.get("additive_count", None)
        else:
            value = nutrition_features.get(name, None)

        if isinstance(value, str) and value.strip() == "":
            value = None

        raw[name] = _to_float(value)

    return {**raw, **compute_derived_features(raw)}
