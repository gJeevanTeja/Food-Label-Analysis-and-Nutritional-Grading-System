# System Architecture — FoodSense AI

Last updated after Step 19 (final integration). Everything described here is
implemented; nothing in this document is "planned".

## 1. Overview

A user uploads a photo of a food label. The system reads the text with OCR,
cleans it, extracts ingredients / additives / allergens and the nutrition
panel, engineers features, and returns **two independent grades** — a
deterministic rule-based grade and a machine-learning prediction with a
confidence level — plus a cross-check of whether the two agree.

```mermaid
graph TD
    UI[Frontend<br/>index.html / app.js] -->|multipart POST| API[Flask API<br/>/api/analyze-image]
    API --> VAL[Validation<br/>existence, extension, size,<br/>secure_filename, cv2 decode]
    VAL --> PRE[Preprocessing<br/>grayscale + CLAHE + denoise,<br/>threshold / sharpen variants]
    PRE --> OCR[PaddleOCR<br/>adaptive multi-pass]
    OCR --> CLEAN[OCR cleaning<br/>NFKC, typos, E-numbers]
    CLEAN --> ING[Ingredient / additive /<br/>allergen extraction]
    CLEAN --> NUT[Nutrition extraction<br/>units, sanity checks, salt estimate]
    NUT --> FEAT[Feature engineering<br/>raw + derived features]
    FEAT --> RULE[Rule-based grader<br/>deterministic A-F]
    FEAT --> ML[Random Forest<br/>+ confidence]
    RULE --> CMP[Comparison block<br/>agree / differ]
    ML --> CMP
    CMP --> RESP[JSON response<br/>STEP-13 schema]
    RESP --> UI
```

Pipeline order (fixed, matches the project specification):

`upload → validation → preprocessing → PaddleOCR → cleaning → ingredient
extraction → nutrition extraction → feature engineering → rule grading → RF
prediction → confidence check → Flask API → frontend → JSON result`

## 2. Repository layout

| Path | Responsibility |
|---|---|
| `main.py` | Entry point (`python main.py`), logging setup, host/port/debug from env |
| `app/__init__.py` | App factory, upload limit, JSON/HTML error handlers (never a stack trace) |
| `app/routes/analysis_routes.py` | `/api/analyze-image` (full pipeline) and `/api/analyze` (JSON features) |
| `app/routes/health_routes.py` | `/health` |
| `app/templates/index.html`, `app/static/{css,js}` | Responsive food-analysis dashboard (grade, nutrition, considerations, recommendation, disclaimer) + hidden technical panel, warnings, reset |
| `src/ocr/image_preprocessing.py` | `standard`, `threshold`, `original`, `sharpened` variants |
| `src/ocr/ocr_engine.py` | Cached PaddleOCR instance, adaptive pass-1/pass-2 selection, confidence + `preprocessing_method` |
| `src/ocr/process_all_images.py` | Batch OCR over `data/raw/food_labels` → `data/processed/ocr_results.csv` |
| `src/text_processing/clean_ocr_text.py` | Information-preserving cleaning (Step 2) |
| `src/analysis/ingredient_additive_extractor.py` | Ingredients, E-numbers, additive categories, allergens |
| `src/analysis/nutrition_extractor.py` | Nutrition panel parsing, unit conversion, sanity checks, salt estimate |
| `src/analysis/nutrition_grader.py` | Deterministic A–F rules + built-in boundary tests |
| `src/ml/feature_schema.py` | Single source of truth for raw/derived features (train/serve parity) |
| `src/ml/prepare_ml_dataset.py` | OCR rows → `ml_dataset.csv` |
| `src/ml/build_extended_dataset.py` | 20 OCR rows + 500 pseudo-labelled rows → `extended_ml_dataset.csv` |
| `src/ml/train_model.py` | 4-model comparison, CV, artifacts, `model_comparison.json` |
| `src/ml/predict_grade.py` | Inference, confidence level, warnings, label type |
| `src/ml/evaluate_model.py` | Regenerates `reports/ml_evaluation_report.md` + `model_metrics.json` |
| `src/utils/logger.py` | Central logging: console + rotating `logs/foodsense.log` |
| `tests/` | pytest suites (units, dataset checks, 10 end-to-end categories) |
| `tests/frontend_render_test.js` | Node-driven DOM test of the real frontend logic |
| `models/` | `food_grade_model.joblib`, encoder, feature list, metadata, comparison |
| `data/raw` | Source label images and `food_products_500.csv` |
| `data/processed` | OCR, cleaned text, extracted features, ML datasets |
| `docs/` | This file, grading methodology |
| `reports/` | ML evaluation report, machine-readable metrics |

## 3. API

### `POST /api/analyze-image` (multipart, field `image`)

Validation before any processing:

1. file field present and a filename selected;
2. extension ∈ {jpg, jpeg, png, webp};
3. size > 0 and ≤ 10 MB (`MAX_CONTENT_LENGTH` also enforces this);
4. `secure_filename()` + uuid prefix, so no path traversal;
5. `cv2.imread` must decode the bytes.

Pipeline (all inside one try/except): OCR → clean → ingredients → nutrition →
rule grade → ML prediction → comparison.

Response sections (STEP-13 schema):

| Section | Content |
|---|---|
| `success` / `status` / `message` | Outcome and human-readable message |
| `product` | barcode inferred from filename, original and saved name |
| `ocr` | raw text, cleaned text, confidence (0–1 and %), regions, `preprocessing_method`, error |
| `ingredients` | `detected`, `e_numbers`, `additives`, `allergens`, `additive_count`, `status`, `raw` |
| `nutrition` | 10 canonical fields (`null` = not read), `salt_g_estimated`, `salt_is_estimated`, `extraction_status`, `extraction_coverage`, `extraction_confidence` |
| `grading` | rule `grade`, `score`, `status`, `explanation`, `methodology` |
| `prediction` | ML `grade`, `confidence`, `confidence_percentage`, `confidence_level`, `probabilities`, `label_type`, `feature_coverage` |
| `comparison` | `rule_based_grade`, `ml_grade`, `agree`, `message` |
| `warnings` | aggregated list (low confidence, missing sections, disagreement, OCR problems) |

Legacy aliases (`ingredients_and_additives`, `grading_status`,
`prediction_warnings`) are still returned for older clients.

Errors: always `{"success": false, "status": "error", "message": "..."}` with
status 400/413/500. Stack traces are written to `logs/foodsense.log`, never to
the client.

### `POST /api/analyze` (JSON)

Requires the eight numeric features (`energy_kj`, `fat_g`, `saturated_fat_g`,
`carbohydrates_g`, `sugars_g`, `protein_g`, `salt_g`, `additive_count`).
Missing keys → 400 with `missing_features`; non-numeric values → 400 with
`invalid_features`; `null` is allowed (median imputation inside the model
pipeline).

### `GET /health` → `{"status": "healthy"}`

## 4. Grading layer

Two independent results are always produced:

* **Rule-based (primary):** deterministic score from published thresholds
  (see `docs/grading_methodology.md`). Boundary behaviour is covered by
  automated tests. If no nutrition value can be read the grade is `null` with
  `status = insufficient_data` — no default grade is ever awarded.
* **ML (supplementary):** Random Forest pipeline (median imputer + classifier)
  with calibrated `predict_proba`, a confidence level (Low/Medium/High), a
  class-probability breakdown, and warnings when the model is uncertain or
  when it was trained on pseudo-labels.

The `comparison` block reports agreement or disagreement instead of silently
picking one.

## 5. Data and label provenance

| Dataset | Rows | Label source | Used as |
|---|---:|---|---|
| `ml_dataset.csv` | 20 | rule-based on OCR values (`rule_based_ocr`) | small OCR-only experiment |
| `extended_ml_dataset.csv` | 520 | 20 `rule_based_ocr` + 500 `pseudo_rule_based_500` | primary training set |
| `food_products_500.csv` `nutriscore` | 444 valid A–E | external | **not** a training target; exploratory comparison only |

The target is *pseudo-labelling*: the model learns to approximate this
project's own grader. This is stated in the model metadata, the API response
(`label_type`), the hidden technical panel of the UI and the evaluation report.

## 6. Performance note

PaddleOCR is instantiated once per process and inference is CPU-only, so a
text-dense label takes roughly 1–3 minutes per request on this machine (two
adaptive OCR passes). The frontend shows a spinner, and
`logs/foodsense.log` records the wall time of every analysis.

## 7. Logging

`src/utils/logger.py` configures the root logger once (called from
`src/__init__.py` and explicitly in `main.py`):

* console handler (INFO);
* rotating file handler → `logs/foodsense.log` (5 MB × 3 backups);
* third-party chatter (PaddleOCR/PIL/urllib3) filtered out.

Per-request log line example:

```
2026-10-07 19:57:59 | INFO     | app.routes.analysis_routes | Analyzed 4aefa22c1e_3175680011480_nutrition.jpg in 166.2s | ocr=success (87 regions, conf 0.91, standard) | nutrition=success 5/10 | ingredients=no_section | rule=A | ml=A (completed) | warnings=3
```

## 8. Testing

| Suite | Command | Covers |
|---|---|---|
| Unit + module | `python -m pytest tests/ -q` | cleaning, OCR, extractors, grader boundaries, datasets, API routes |
| End-to-end | `python -m pytest tests/test_end_to_end.py -v` | 10 categories: clear nutrition, clear ingredients, blurry, ingredient-only, nutrition-only, missing nutrition, unsupported type, malformed upload, low-confidence OCR, API failure |
| Frontend | `node tests/frontend_render_test.js` | 143 assertions over the real `app.js` + `index.html`: grade/assessment/nutrition/reasons/considerations/recommendation rendering, N/A + insufficient-data handling, technical fields absent from the visible UI, medical-claim wording guard, error handling, reset |

The end-to-end suite performs real OCR and therefore takes several minutes.
