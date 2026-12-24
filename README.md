# AI-Based Food Label Analysis and Nutritional Grading System (FoodSense AI)

Upload a photo of a food label and get:

* a clear **A–F food grade** with a simple overall assessment (Generally Healthy → Unhealthy),
* a **nutrition summary** — calories, fat, saturated fat, sugars, carbohydrates, protein,
  fiber, salt — shown as **N/A** when a value cannot be read,
* a plain-language **health assessment**, **why this grade?** reasons and a **recommendation**,
* cautious **diabetes** and **heart-health consideration** notes derived only from the
  detected label values (informational, never diagnostic),
* the extracted **ingredient list**, additives and **potential allergens**.

The full technical detail — OCR confidence, raw/cleaned text, ML probabilities and the
rule-vs-ML cross-check — is still calculated by the backend and returned by the API (§3),
but it is deliberately kept out of the results dashboard (it only appears in a hidden
debug panel and in `logs/foodsense.log`).

If a value cannot be read from the label, the system returns `null` / **N/A** /
"Not detected" — it never invents numbers, and it never claims medical authority.

---

## 1. Quick start

```powershell
# 1. environment (Windows PowerShell)
python -m venv venv
.\venv\Scripts\activate
python -m pip install -r requirements.txt

# 2. run the web app
python main.py
# -> http://127.0.0.1:5000
```

Open the URL, drop a label image (`data/raw/food_labels/*.jpg` are ready to
use), press **Analyze Image**, then **Analyze Another Image** to reset.

> **Performance note:** inference runs on CPU with PaddleOCR's medium-accuracy
> models, so a text-dense label takes roughly 1–3 minutes per analysis. The
> UI shows a spinner and every request is timed in `logs/foodsense.log`.

---

## 2. Pipeline

```
upload → validation → preprocessing → PaddleOCR → cleaning → ingredient extraction
        → nutrition extraction → feature engineering → rule grading → RF prediction
        → confidence check → Flask API → frontend → JSON result
```

| Stage | Module | What it guarantees |
|---|---|---|
| Validation | `app/routes/analysis_routes.py` | file exists, extension ∈ jpg/jpeg/png/webp, ≤ 10 MB, `secure_filename` + uuid, `cv2` must decode it |
| Preprocessing | `src/ocr/image_preprocessing.py` | grayscale + CLAHE + denoise, plus threshold / original / sharpened variants |
| OCR | `src/ocr/ocr_engine.py` | one cached PaddleOCR engine, adaptive passes, per-region confidence, records `preprocessing_method` |
| Cleaning | `src/text_processing/clean_ocr_text.py` | removes noise but keeps **every** number and E-number |
| Ingredients | `src/analysis/ingredient_additive_extractor.py` | section-aware extraction with an honest `extraction_status` |
| Nutrition | `src/analysis/nutrition_extractor.py` | unit conversion, accent/typo tolerance, sanity checks (e.g. saturated fat ≤ fat), salt estimated from sodium only when salt is missing |
| Features | `src/ml/feature_schema.py` | one schema shared by training and serving (no train/serve skew) |
| Rule grade | `src/analysis/nutrition_grader.py` | deterministic thresholds, boundary-tested; `insufficient_data` instead of a default grade |
| ML grade | `src/ml/predict_grade.py` | probabilities, confidence level, warnings, label provenance |

Full details: [`docs/architecture/system_architecture.md`](docs/architecture/system_architecture.md) ·
grading rules: [`docs/grading_methodology.md`](docs/grading_methodology.md).

---

## 3. API

### `POST /api/analyze-image` — full pipeline

```powershell
curl.exe -F "image=@data\raw\food_labels\3229820100234_nutrition.jpg" http://127.0.0.1:5000/api/analyze-image
```

```jsonc
{
  "success": true,
  "status": "success",
  "ocr":        { "confidence": 0.91, "preprocessing_method": "standard", ... },
  "ingredients":{ "detected": [...], "allergens": [...], "additive_count": 2, "status": "section_found" },
  "nutrition":  { "fat_g": 19.0, "saturated_fat_g": 6.3, "carbohydrates_g": null, "extraction_status": "success", "extraction_coverage": "9/10" },
  "grading":    { "grade": "B", "score": 70, "status": "completed", "explanation": "..." },
  "prediction": { "grade": "B", "confidence_percentage": 58.3, "confidence_level": "Medium",
                  "probabilities": {"A": 0.1, "B": 0.58, ...}, "label_type": "pseudo_label_rule_based" },
  "comparison": { "rule_based_grade": "B", "ml_grade": "B", "agree": true, "message": "..." },
  "warnings":   [ "..." ]
}
```

Errors are always structured and never contain a stack trace:

```json
{ "success": false, "status": "error", "message": "Unsupported file type. Use JPG, JPEG, PNG, or WEBP." }
```

### `POST /api/analyze` — JSON features only

```powershell
curl.exe -X POST http://127.0.0.1:5000/api/analyze -H "Content-Type: application/json" `
  -d '{"energy_kj":1996,"fat_g":19,"saturated_fat_g":6.3,"carbohydrates_g":66,"sugars_g":27,"protein_g":7.6,"salt_g":0.49,"additive_count":2}'
```

Missing keys → `400` with `missing_features`; non-numeric values → `400` with
`invalid_features`; `null` values are allowed (median imputation).

### `GET /health` → `{"status": "healthy"}`

---

## 4. Datasets and label provenance

| File | Rows | Provenance | Role |
|---|---:|---|---|
| `data/raw/food_labels/` | 20 products (39 images) | real photographed labels | source of the OCR experiment |
| `data/processed/ml_dataset.csv` | 20 | `rule_based_ocr` — labels from this project's grader | OCR-only experiment |
| `data/processed/extended_ml_dataset.csv` | 520 | 20 `rule_based_ocr` + 500 `pseudo_rule_based_500` | **primary training set** |
| `data/raw/nutritional_data/food_products_500.csv` | 500 (`nutriscore` A–E on 444) | external | **never used as the target**; exploratory comparison only |

The target column is *pseudo-labelling*: the model learns to approximate this
project's own rules. This is disclosed in `models/model_metadata.json`, in the
API (`prediction.label_type`), in the UI and in the report.

---

## 5. Measured results (no rounding up, no claims beyond what was measured)

From `python -m src.ml.evaluate_model` → [`reports/ml_evaluation_report.md`](reports/ml_evaluation_report.md):

| Experiment | Rows | Selected model | Hold-out accuracy | Macro F1 | CV accuracy |
|---|---:|---|---:|---:|---:|
| `extended` (pseudo-labeled) | 520 | Random Forest | **0.7538** | 0.6584 | 0.7795 ± 0.0666 |
| `ocr` (real OCR rows only) | 20 | SVM | 0.6000 | 0.2857 | not possible (classes with 1 sample) |

Extended experiment, all four classifiers: Random Forest 0.7538 · Decision
Tree 0.6923 · Logistic Regression 0.6846 · SVM 0.6846 (accuracy on the same
130-row test split).

Extraction quality on the 20 real products:

* OCR: 39 images → 38 success, 1 error.
* Ingredients: 14/20 products useful (`section_found` 9, `fallback_scan` 5),
  6 products with allergen detections, 3 with E-number detections.
* Nutrition: 8 `success`, 4 `partial`, 7 `empty` — the 7 are genuinely
  unreadable/table-layout labels, reported as `empty`, not guessed.

Exploratory agreement with the external Nutri-Score (444 rows, out-of-fold,
different methodology — **not** ground truth): exact grade match 16.7 % for the
rule grader and 17.6 % for the ML model; within ±1 grade 58.8 % / 59.7 %.

---

## 6. Tests

```powershell
# full pytest suite (units + dataset checks + API) — includes real OCR, takes several minutes
$env:PYTHONIOENCODING='utf-8'; .\venv\Scripts\python.exe -m pytest tests/ -q

# the 10 end-to-end categories only (~10 minutes, real OCR)
$env:PYTHONIOENCODING='utf-8'; .\venv\Scripts\python.exe -m pytest tests/test_end_to_end.py -v

# frontend behaviour (143 assertions over the real app.js + index.html)
node tests/frontend_render_test.js
```

End-to-end categories: clear nutrition label · clear ingredient label · blurry
image · ingredient-only label · nutrition-only label · label without nutrition
info · unsupported file type · empty/malformed upload · low-confidence OCR ·
API failure handling (including a forced crash that must not leak a stack
trace).

Latest measured results (2026-10-07, after the user-friendly results
dashboard redesign): **36/36 pytest tests passed** (964.58 s) and **143/143
frontend checks passed** (`node tests/frontend_render_test.js`). The dashboard
was additionally verified end-to-end in headless Chrome against a real API
response (grade D label, 9/10 nutrition fields): desktop 2-column and
504 px single-column layouts both render the 8 result sections correctly.
Full run log and per-suite breakdown: `reports/test_results.md`.

---

## 7. Other useful commands

```powershell
.\venv\Scripts\python.exe -m src.ocr.process_all_images        # OCR all label images -> data/processed/ocr_results.csv
.\venv\Scripts\python.exe -m src.text_processing.clean_ocr_text # clean the OCR output
.\venv\Scripts\python.exe -m src.analysis.ingredient_additive_extractor
.\venv\Scripts\python.exe -m src.analysis.nutrition_extractor
.\venv\Scripts\python.exe -m src.analysis.merge_product_features # -> product_features.csv
.\venv\Scripts\python.exe -m src.analysis.nutrition_grader        # grades + boundary tests
.\venv\Scripts\python.exe -m src.ml.prepare_ml_dataset            # -> ml_dataset.csv
.\venv\Scripts\python.exe -m src.ml.build_extended_dataset        # -> extended_ml_dataset.csv
.\venv\Scripts\python.exe -m src.ml.train_model                   # 4-model comparison + artifacts
.\venv\Scripts\python.exe -m src.ml.evaluate_model                # reports/ml_evaluation_report.md
```

Logs: `logs/foodsense.log` (rotating, 5 MB × 3).

> **Note on `data/processed/ocr_results.csv`:** the committed file was produced before the
> adaptive-preprocessing step was added, so it does **not** contain the
> `preprocessing_method` column. The column is emitted per-request by the live pipeline
> (API responses and `logs/foodsense.log`). Re-running the batch command above would add
> it, but it re-executes PaddleOCR on all 39 images (~2 hours on CPU).

---

## 8. Project structure

```
app/                 Flask app factory, routes, templates, static frontend
src/ocr/             preprocessing, adaptive PaddleOCR engine, batch runner
src/text_processing/ OCR cleaning
src/analysis/        ingredient/allergen/additive extraction, nutrition extraction, grading
src/ml/              feature schema, datasets, training, inference, evaluation
src/utils/           logging configuration
tests/               pytest suites + frontend render test (Node)
models/              trained model, encoder, feature list, metadata, comparison
data/raw|processed/  source images, OCR output, features, ML datasets
docs/                architecture, grading methodology
reports/             ml_evaluation_report.md, model_metrics.json
logs/                foodsense.log
```

---

## 9. Limitations (please read)

1. **Not medical advice.** An informational prototype; no medical or nutritional
   certification. Do not base dietary or medical decisions on it.
2. **OCR quality dominates.** Blurry, curved or table-layout labels lose
   fields; the system reports `N/A` and raises warnings instead of guessing.
3. **The ML target is pseudo-labeled** by this project's own rule grader, so
   ML accuracy means "agreement with our rules", not real nutritional
   correctness. Accuracy on real OCR rows only is **low** (20 rows) and is
   reported as measured.
4. **No external ground truth** was available for this project; the external
   Nutri-Score is used only for an exploratory comparison (§5) because it uses
   a different methodology and has no class F.
5. **Class imbalance** — grade F has 15 rows in the extended set; per-class
   metrics for F are weak (see the report's confusion matrix).
6. **CPU-only inference** — ~1–3 minutes per image; no GPU path is implemented.
7. **Ingredient extraction is pattern-based**, not a full NLP parser; on poor
   OCR it falls back to a scan and says so (`extraction_status`).
8. **Barcode-specific logic does not exist** — grading depends only on
   extracted nutrition and additive counts, never on a product identifier.
