"""
nutrition_grader.py — Rule-Based Nutritional Grading for FoodSense AI
======================================================================
Assigns a nutritional grade (A–F) to food products based on a transparent,
deterministic scoring system.

IMPORTANT DISCLAIMER:
This grading methodology is project-specific and designed for academic
demonstration purposes. It is NOT a medically authoritative assessment.
It does NOT replicate the official Nutri-Score algorithm.
Results should not be used for clinical or serious dietary decisions.

Grading Methodology:
====================
Starting score: 80 points

Deductions (negative nutrients):
    Sugars:
        > 22g  → -20 points  (high sugar — e.g., candy, sugary drinks)
        > 10g  → -10 points  (moderate sugar)
    Saturated fat:
        > 5g   → -20 points  (high sat fat — e.g., butter, fatty meats)
        > 1.5g → -5 points   (moderate sat fat)
    Salt:
        > 1.5g → -20 points  (high salt — e.g., processed meats, snacks)
        > 0.3g → -5 points   (moderate salt)
    Energy:
        > 400 kcal → -10 points  (calorie-dense foods)
    Additives (E-numbers):
        Each E-number → -2 points, max -10 points total

Additions (positive nutrients):
    Protein:
        > 10g → +10 points  (excellent source)
        > 5g  → +5 points   (good source)
    Fibre:
        > 6g  → +10 points  (excellent source)
        > 3g  → +5 points   (good source)

Score cap: 0–100 (cannot go below 0 or above 100)

Grade thresholds:
    A: score >= 80   (nutritionally excellent)
    B: score >= 65   (good)
    C: score >= 50   (average)
    D: score >= 35   (poor)
    F: score < 35    (very poor)

Note on the three maximum deductions (-20):
    Sugars, saturated fat and salt share the same maximum deduction so the
    scale stays symmetric: a single severe negative factor alone must move a
    product out of the "good" band (80 - 20 = 60 -> grade C).

Missing values: if a field is missing, its contribution is simply skipped
(neither deducted nor added). This avoids penalising products with
incomplete OCR results unfairly.

Sodium fallback: if salt is missing but sodium is present,
salt is estimated as: salt_g ≈ sodium_mg / 1000 × 2.5
This is an approximation (documented per STEP 4 of the project).
"""

import os
import sys
import csv
import logging

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Scoring constants — clearly documented so thresholds can be audited
# ---------------------------------------------------------------------------
STARTING_SCORE = 80

SUGAR_HIGH_THRESHOLD = 22     # g per 100g
SUGAR_HIGH_DEDUCTION = 20
SUGAR_MOD_THRESHOLD = 10
SUGAR_MOD_DEDUCTION = 10

SAT_FAT_HIGH_THRESHOLD = 5    # g per 100g
SAT_FAT_HIGH_DEDUCTION = 20
SAT_FAT_MOD_THRESHOLD = 1.5
SAT_FAT_MOD_DEDUCTION = 5

SALT_HIGH_THRESHOLD = 1.5     # g per 100g
SALT_HIGH_DEDUCTION = 20
SALT_MOD_THRESHOLD = 0.3
SALT_MOD_DEDUCTION = 5

ENERGY_HIGH_THRESHOLD = 400   # kcal per 100g
ENERGY_HIGH_DEDUCTION = 10

ADDITIVE_PENALTY_PER_UNIT = 2
ADDITIVE_PENALTY_MAX = 10

PROTEIN_EXCELLENT_THRESHOLD = 10   # g per 100g
PROTEIN_EXCELLENT_BONUS = 10
PROTEIN_GOOD_THRESHOLD = 5
PROTEIN_GOOD_BONUS = 5

FIBER_EXCELLENT_THRESHOLD = 6    # g per 100g
FIBER_EXCELLENT_BONUS = 10
FIBER_GOOD_THRESHOLD = 3
FIBER_GOOD_BONUS = 5

GRADE_THRESHOLDS = [
    (80, 'A'),
    (65, 'B'),
    (50, 'C'),
    (35, 'D'),
    (0,  'F'),
]


def safe_float(val) -> float | None:
    """Safely convert a value to float, returning None if impossible."""
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def grade_product(row: dict) -> tuple[int, str, str]:
    """
    Calculate nutritional score, grade, and explanation for a product.

    Args:
        row (dict): Product data with nutritional fields as keys.
                    Missing or empty fields are treated as unknown (skipped).

    Returns:
        tuple: (score: int, grade: str, explanation: str)
            - score:       0–100 integer
            - grade:       'A', 'B', 'C', 'D', or 'F'
            - explanation: human-readable summary of score factors
    """
    score = STARTING_SCORE
    explanations = []

    # Extract values (None if missing/unparseable)
    sugars = safe_float(row.get('sugars_g'))
    sat_fat = safe_float(row.get('saturated_fat_g'))
    salt = safe_float(row.get('salt_g'))

    # Sodium fallback: estimate salt if missing
    # (documented approximation — see module docstring)
    if salt is None:
        sodium_mg = safe_float(row.get('sodium_mg'))
        if sodium_mg is not None:
            salt = (sodium_mg / 1000) * 2.5
            logger.debug(f"Salt estimated from sodium: {salt:.4f}g")

    energy = safe_float(row.get('energy_kcal'))
    protein = safe_float(row.get('protein_g'))
    fiber = safe_float(row.get('fiber_g'))
    add_count = safe_float(row.get('additive_count'))

    # ------------------------------------------------------------------
    # Deductions
    # ------------------------------------------------------------------
    if sugars is not None:
        if sugars > SUGAR_HIGH_THRESHOLD:
            score -= SUGAR_HIGH_DEDUCTION
            explanations.append(f"High sugar ({sugars}g)")
        elif sugars > SUGAR_MOD_THRESHOLD:
            score -= SUGAR_MOD_DEDUCTION
            explanations.append(f"Moderate sugar ({sugars}g)")

    if sat_fat is not None:
        if sat_fat > SAT_FAT_HIGH_THRESHOLD:
            score -= SAT_FAT_HIGH_DEDUCTION
            explanations.append(f"High saturated fat ({sat_fat}g)")
        elif sat_fat > SAT_FAT_MOD_THRESHOLD:
            score -= SAT_FAT_MOD_DEDUCTION
            explanations.append(f"Moderate saturated fat ({sat_fat}g)")

    if salt is not None:
        if salt > SALT_HIGH_THRESHOLD:
            score -= SALT_HIGH_DEDUCTION
            explanations.append(f"High salt ({salt:.3f}g)")
        elif salt > SALT_MOD_THRESHOLD:
            score -= SALT_MOD_DEDUCTION
            explanations.append(f"Moderate salt ({salt:.3f}g)")

    if energy is not None:
        if energy > ENERGY_HIGH_THRESHOLD:
            score -= ENERGY_HIGH_DEDUCTION
            explanations.append(f"High calorie density ({energy} kcal)")

    if add_count is not None and add_count > 0:
        penalty = min(ADDITIVE_PENALTY_MAX, int(add_count) * ADDITIVE_PENALTY_PER_UNIT)
        score -= penalty
        explanations.append(f"Contains {int(add_count)} additive(s) (-{penalty} pts)")

    # ------------------------------------------------------------------
    # Additions
    # ------------------------------------------------------------------
    if protein is not None:
        if protein > PROTEIN_EXCELLENT_THRESHOLD:
            score += PROTEIN_EXCELLENT_BONUS
            explanations.append(f"Excellent protein source ({protein}g)")
        elif protein > PROTEIN_GOOD_THRESHOLD:
            score += PROTEIN_GOOD_BONUS
            explanations.append(f"Good protein source ({protein}g)")

    if fiber is not None:
        if fiber > FIBER_EXCELLENT_THRESHOLD:
            score += FIBER_EXCELLENT_BONUS
            explanations.append(f"Excellent fibre source ({fiber}g)")
        elif fiber > FIBER_GOOD_THRESHOLD:
            score += FIBER_GOOD_BONUS
            explanations.append(f"Good fibre source ({fiber}g)")

    # Cap score to valid range
    score = max(0, min(100, score))

    # Determine grade
    grade = 'F'
    for threshold, g in GRADE_THRESHOLDS:
        if score >= threshold:
            grade = g
            break

    # Build explanation string
    if explanations:
        explanation_str = "; ".join(explanations) + "."
    else:
        explanation_str = "No significant positive or negative factors identified (data may be incomplete)."

    return int(score), grade, explanation_str


def run_boundary_tests() -> None:
    """
    Run boundary/edge case tests to verify grading correctness.
    Prints PASS/FAIL for each test case.
    These tests should be run after any change to thresholds or logic.
    """
    test_cases = [
        {
            "name": "Perfect healthy profile",
            "input": {"sugars_g": "2", "saturated_fat_g": "0.5", "salt_g": "0.1",
                      "energy_kcal": "120", "protein_g": "15", "fiber_g": "8", "additive_count": "0"},
            "expected_grade": "A",
        },
        {
            "name": "Moderate profile",
            "input": {"sugars_g": "12", "saturated_fat_g": "2", "salt_g": "0.5",
                      "energy_kcal": "250", "protein_g": "6", "fiber_g": "2", "additive_count": "1"},
            "expected_grade": "C",
        },
        {
            "name": "High sugar profile",
            "input": {"sugars_g": "30", "saturated_fat_g": "0", "salt_g": "0",
                      "energy_kcal": "200", "protein_g": "0", "fiber_g": "0", "additive_count": "0"},
            "expected_grade": "C",
        },
        {
            "name": "High saturated fat profile",
            "input": {"sugars_g": "0", "saturated_fat_g": "10", "salt_g": "0",
                      "energy_kcal": "200", "protein_g": "0", "fiber_g": "0", "additive_count": "0"},
            "expected_grade": "C",
        },
        {
            "name": "High salt profile",
            "input": {"sugars_g": "0", "saturated_fat_g": "0", "salt_g": "2.0",
                      "energy_kcal": "200", "protein_g": "0", "fiber_g": "0", "additive_count": "0"},
            "expected_grade": "C",
        },
        {
            "name": "Missing data profile",
            "input": {"sugars_g": "", "saturated_fat_g": "", "salt_g": "",
                      "energy_kcal": "", "protein_g": "", "fiber_g": "", "additive_count": ""},
            "expected_grade": "A",  # no deductions when data missing
        },
        {
            "name": "Very unhealthy — high sugar + sat fat + salt + many additives",
            "input": {"sugars_g": "40", "saturated_fat_g": "8", "salt_g": "3",
                      "energy_kcal": "500", "protein_g": "0", "fiber_g": "0", "additive_count": "10"},
            "expected_grade": "F",
        },
    ]

    print("\n=== Nutrition Grader Boundary Tests ===")
    all_pass = True
    for tc in test_cases:
        score, grade, explanation = grade_product(tc["input"])
        passed = (grade == tc["expected_grade"])
        status = "PASS" if passed else "FAIL"
        if not passed:
            all_pass = False
        print(f"  [{status}] {tc['name']}")
        print(f"         Score={score}, Grade={grade} (expected {tc['expected_grade']})")
        print(f"         {explanation}")

    print(f"\nOverall: {'ALL TESTS PASSED' if all_pass else 'SOME TESTS FAILED — review thresholds'}")


def process_grading(
    input_csv: str = "data/processed/extracted_features/product_features.csv",
    output_csv: str = "data/processed/extracted_features/product_grades.csv"
) -> None:
    """
    Batch process: read product features, apply grading, write results.

    Args:
        input_csv (str): Path to merged product features CSV.
        output_csv (str): Path to write graded products CSV.
    """
    if not os.path.exists(input_csv):
        logger.error(f"Input file not found: {input_csv}")
        print(f"Error: Input file {input_csv} not found.")
        return

    os.makedirs(os.path.dirname(output_csv), exist_ok=True)

    rows = []
    processed_count = 0
    grade_counts = {}

    with open(input_csv, 'r', encoding='utf-8') as infile:
        reader = csv.DictReader(infile)
        fieldnames = list(reader.fieldnames) + [
            "nutrition_score", "grade", "grade_explanation"
        ]

        for row in reader:
            processed_count += 1
            score, grade, explanation = grade_product(row)
            row["nutrition_score"] = score
            row["grade"] = grade
            row["grade_explanation"] = explanation
            grade_counts[grade] = grade_counts.get(grade, 0) + 1
            rows.append(row)

    with open(output_csv, 'w', newline='', encoding='utf-8') as outfile:
        writer = csv.DictWriter(outfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n=== Nutrition Grading Summary ===")
    print(f"Products graded: {processed_count}")
    print(f"Grade distribution:")
    for g in ['A', 'B', 'C', 'D', 'F']:
        count = grade_counts.get(g, 0)
        print(f"  Grade {g}: {count}")
    print(f"Output saved to: {output_csv}")


if __name__ == "__main__":
    run_boundary_tests()
    print()
    process_grading()
