# Test Results — FoodSense AI

All results below are from actual command runs executed on 2026-10-07 on the development
machine (Windows, CPU-only PaddleOCR). No values are estimated or copied from documentation.

---

## 1. Full test suite (pytest)

Command:

```powershell
$env:PYTHONIOENCODING='utf-8'; .\venv\Scripts\python.exe -m pytest tests/ -q --no-header
```

Result (latest run, 2026-10-07, executed after the user-friendly results
dashboard redesign — backend untouched):

```
36 passed, 2 warnings in 964.58s (0:16:04)
```

- 20 of the 36 tests are the end-to-end suite (`tests/test_end_to_end.py`, 10 categories,
  real PaddleOCR runs), which accounts for nearly all of the runtime. (The identical suite
  took 750.32 s in the earlier run recorded below; the difference is machine load, the
  results are the same 36 passed.)
- The 2 warnings are third-party and harmless:
  - PaddleOCR `use_angle_cls` deprecation notice (`src/ocr/ocr_engine.py:34`).
  - Paddle `No ccache found` user warning (native extension build tooling).
- Raw output: `logs/pytest_frontend.log` (latest), `logs/pytest_final.log` (earlier run).

Breakdown by suite:

| Suite | Tests | Result |
|---|---|---|
| `tests/test_end_to_end.py` (10 e2e categories, real OCR) | 20 | passed |
| `tests/test_nutrition_grader.py` (rule boundaries) | 2 | passed |
| Remaining unit/integration tests (API, extraction, features, ML, utils) | 14 | passed |
| **Total** | **36** | **36 passed, 0 failed** |

Note: an earlier full run (before the final fix pass) reported `1 failed, 35 passed in 778.50s`;
the single failure was a stale expectation in `tests/test_nutrition_grader.py` (the grader
correctly scores a terrible product 0, the test expected a non-zero floor). The **test** was
corrected to match the verified grading behavior; the grader implementation was not changed.

---

## 2. Frontend render test (Node, headless DOM)

Command:

```powershell
node tests/frontend_render_test.js
```

Result:

```
FRONTEND RENDER TEST: all 143 checks passed
```

Covers (rewritten for the user-friendly results dashboard):

- **Overall food analysis**: grade letter, assessment label (Generally Healthy → Unhealthy),
  summary sentence, small "AI-assisted analysis used." note (only when the ML model ran).
- **Nutrition summary**: 8 value cards; `null` renders `N/A` (never `0`), salt-estimate note.
- **Health assessment**: key concerns / positive points built only from extracted values and
  the documented thresholds in `docs/grading_methodology.md`.
- **Why this grade?**: parsed explanation lines with ⚠️/✓ markers, internal score arithmetic
  (e.g. `(-2 pts)`) stripped.
- **Diabetes / heart considerations**: value-based cautious wording and the exact
  "…cannot be determined from the available label information." fallbacks.
- **Recommendation** per grade + exact disclaimer text.
- **Missing data**: `insufficient_data` response → N/A grade, "Insufficient label information
  for a complete assessment." everywhere, warning banner.
- **Technical fields absent from the visible UI**: OCR confidence/regions/preprocessing/status,
  raw + cleaned OCR text, ML probabilities, rule-vs-ML comparison, training label type — all
  asserted present only in the hidden `#tech-details` panel; developer-facing API warnings are
  filtered out of the visible note list.
- **No medical claims**: rendered text regex-checked for diagnosis/safety phrasing.
- **Reset** clears all dashboard state; HTTP/network/non-JSON errors surface friendly banners;
  every `getElementById` in `app.js` maps to a real id in `index.html` (0 unknown lookups).

---

## 3. Step-1 regression check (ingredient / additive / allergen extraction)

Command:

```powershell
.\venv\Scripts\python.exe -m src.analysis.ingredient_additive_extractor
```

Result:

```
Processed 20 ingredient images.
Saved extracted features to: data/processed/extracted_features/ingredient_additive_results.csv
```

`extraction_status` distribution over the 20 images:

| Status | Count | Considered useful? |
|---|---|---|
| `section_found` | 9 | yes |
| `fallback_scan` | 5 | yes |
| `no_section` | 5 | no |
| `empty` | 1 | no |

**Useful: 14/20 — identical to the verified Step-1 baseline.** Additives (E-numbers)
detected on 3 images, allergen terms on 6 images.

---

## 4. Grading boundary test

Command:

```powershell
.\venv\Scripts\python.exe -m src.analysis.nutrition_grader
```

Result:

```
[PASS] High saturated fat profile      Score=60, Grade=C (expected C)
[PASS] High salt profile               Score=60, Grade=C (expected C)
[PASS] Missing data profile            Score=80, Grade=A (expected A)
[PASS] Very unhealthy (sugar+satfat+salt+additives)  Score=0, Grade=F (expected F)

Overall: ALL TESTS PASSED

=== Nutrition Grading Summary ===
Products graded: 20
Grade distribution: A=9, B=6, C=3, D=1, F=1
```

Confirms the documented deduction rule: one severe negative (high sat-fat or high salt,
−20) yields 80−20 = 60 → grade C; multiple severe negatives floor at 0 → grade F.

---

## 5. API tests (part of the pytest run, listed for traceability)

Verified via `tests/test_end_to_end.py` (10 categories):

| Category | Result |
|---|---|
| Health endpoint | pass |
| Valid image happy path (full STEP-13 JSON schema) | pass |
| Unsupported extension (gif/bmp/svg/pdf) → 400 | pass |
| Empty body → 400 | pass |
| Undecodable image → 400 | pass |
| Missing field → 400 | pass |
| Oversized file → 400/413, no stack trace | pass |
| `/api/analyze` missing / non-numeric / non-JSON features → 400 | pass |
| Error responses contain no stack traces (JSON/HTML handlers) | pass |
| Low-quality / empty-nutrition image honest output | pass |

---

## 6. Responsive frontend verification (headless Chrome, real Flask app)

Command: rendered `http://127.0.0.1:5000/` in headless Chrome at 1400×3200 and 504×3200
after starting `main.py` with `FLASK_DEBUG=0`.

| Viewport | Result |
|---|---|
| Desktop 1400px | Two-column hero, 4-column "How It Works", feature card grid, footer — correct |
| Mobile 504px | Nav collapses, hero/upload/steps/features stack single-column, drop-zone emoji renders — correct |

During this check a real CSS defect was found and fixed: a duplicated `.results-grid`
declaration later in `style.css` was overriding the `@media (max-width: 900px)` rule, so the
results layout did not reflow to one column on small screens. After the fix the media query
yields `grid-template-columns: 1fr` (verified in computed styles). A separate mojibake
appearance of the folder emoji was traced to `python -m http.server` sending
`Content-Type: text/html` without a charset; the real Flask response includes
`charset=utf-8` and renders correctly (verified in the screenshots above).

### 6b. Results dashboard, real API payload (headless Chrome)

The redesigned dashboard was exercised end-to-end in headless Chrome against a **real**
pipeline response (`POST /api/analyze-image`, image `3229820100234_nutrition.jpg`,
wall time 128.6 s): rule grade **D**, ML grade D, 9/10 nutrition fields extracted.

| Check | Result |
|---|---|
| Overall card: `D`, "Less Healthy", "Consider healthier alternatives.", "AI-assisted analysis used." | correct |
| Nutrition summary: 476 kcal / 19 g fat / 6.3 g sat fat / 27 g sugars / 66 g carbs / 7.6 g protein / 5.2 g fiber / 0.49 g salt | correct (no 0s, no raw OCR) |
| Health assessment: ⚠️ High sugar, ⚠️ High saturated fat, ⚠️ Moderate salt, ⚠️ High calorie density, ✓ Good protein source | correct vs `docs/grading_methodology.md` |
| Why This Grade: Grade D + reasons with values, no score arithmetic, no ML probabilities | correct |
| Diabetes card: "Contains 27 g sugars and 66 g carbohydrates per 100 g… may want to consider…" | correct, cautious wording |
| Heart card: "6.3 g saturated fat … and 0.49 g salt … may want to limit foods high in saturated fat…" | correct, cautious wording |
| Ingredients + "No additives detected", allergens fallback + "This does not mean the product is allergen-free." | correct |
| Recommendation: "Limit frequent consumption and consider healthier alternatives." (grade D wording) | correct |
| Disclaimer (exact required text) + "Analyze Another Image" reset button | correct |
| No OCR confidence / raw text / ML probabilities / rule-vs-ML anywhere in the visible page | confirmed (they appear only in the hidden debug panel) |
| Desktop 1400 px | 2-column consideration cards, full-width sections — correct |
| Mobile 504 px | grade letter centered, nutrition + cards stack single-column, no gutters — correct (pixel-verified) |

The page also logged `RESULTS SHOWN | grade=D | assessment=Less Healthy | err=` to the
browser console from an in-page harness, confirming `populateResults()` ran without error
on the real payload.

---

## 7. ML metrics (regenerated, reproducible)

From `reports/model_metrics.json` / `reports/ml_evaluation_report.md`
(`python -m src.ml.evaluate_model`, run after retraining):

| Experiment | Model | Accuracy | Macro-F1 |
|---|---|---|---|
| Extended (520 rows) | **Random Forest** | **0.7538** | **0.6584** |
| Extended | Decision Tree | 0.6923 | — |
| Extended | Logistic Regression | 0.6846 | — |
| Extended | SVM | 0.6846 | — |
| OCR-only (20 rows) | SVM | 0.60 | — (5 test rows, no CV) |
| OCR-only | RF / DT / LR | 0.40 | — (5 test rows, no CV) |

- Extended RF cross-validation: **0.7795 ± 0.0666**.
- Nutri-Score exploratory out-of-fold comparison (444 rows, not a training target):
  rule-based exact 16.7% / ±1 58.8%; ML exact 17.6% / ±1 59.7%.
- Retraining reproduced all metrics identically and removed the
  `SimpleImputer was fitted without feature names` warning (feature names are now stored
  in the artifact; `src/ml/feature_schema.py` remains the single source of truth).

---

## Environment (measured)

`pip list` highlights: Flask 3.1.3, scikit-learn 1.9.0, numpy 2.3.5, pandas 3.0.5,
opencv-python 5.0.0.93, paddleocr 3.7.0, paddlepaddle 3.3.1, pytest 9.1.1.
`requirements-lock.txt` pins all 87 installed packages.
