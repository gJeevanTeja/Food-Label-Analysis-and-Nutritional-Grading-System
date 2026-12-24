# Explainable Nutritional Grading Methodology

## Overview
This document outlines the rule-based scoring system used to calculate a product's nutritional score (0-100) and assign a grade (A-F). The methodology is completely independent of Nutri-Score and relies solely on raw nutritional data and additive presence extracted from food labels.

## Scoring System
Every product starts with a baseline score of **80**. Points are deducted for unhealthy nutrients and added for healthy nutrients, with the final score capped between 0 and 100.

### Deductions (Negative Factors)
1. **Sugars**:
   - `> 22g` per 100g: -20 points (High sugar)
   - `> 10g` per 100g: -10 points (Moderate sugar)
2. **Saturated Fat**:
   - `> 5g` per 100g: -20 points (High saturated fat)
   - `> 1.5g` per 100g: -5 points (Moderate saturated fat)
3. **Salt**:
   - `> 1.5g` per 100g: -20 points (High salt)
   - `> 0.3g` per 100g: -5 points (Moderate salt)
4. **Energy**:
   - `> 400 kcal` per 100g: -10 points (High calorie density)
5. **Additives**:
   - -2 points per additive, up to a maximum deduction of -10 points.

### Additions (Positive Factors)
1. **Protein**:
   - `> 10g` per 100g: +10 points (Excellent source of protein)
   - `> 5g` per 100g: +5 points (Good source of protein)
2. **Fiber**:
   - `> 6g` per 100g: +10 points (Excellent source of fiber)
   - `> 3g` per 100g: +5 points (Good source of fiber)

### Handling Missing Values
Missing values are treated as neutral (0 points). The system will not invent zeros for missing data, and the absence of data does not inherently penalize the product. Explanations will only reflect data points that are explicitly present.

## Grade Boundaries
- **A**: Score `>= 80`
- **B**: `65 <=` Score `< 80`
- **C**: `50 <=` Score `< 65`
- **D**: `35 <=` Score `< 50`
- **F**: Score `< 35`

## Why the three main negative nutrients all deduct 20 points
Sugars, saturated fat and salt are the three nutrients that dominate nutritional-quality scoring systems. They share the same maximum deduction (-20) so that **one severe negative factor on its own moves a product out of the "good" band**: starting from 80, `80 - 20 = 60`, which is grade **C**. Without this, a product with 10 g of saturated fat per 100 g but otherwise clean values would still be reported as grade B.

## Scope and disclaimer
This is a **project-specific, transparent, deterministic** grading methodology created for academic purposes. It is reproducible (same input → same score/grade), fully documented above, and **not** a medically authoritative assessment. It does not replicate the official Nutri-Score algorithm and must not be used for clinical or serious dietary decisions.
