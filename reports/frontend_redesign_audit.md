# FoodSense AI — Frontend Redesign Audit Report

**Auditor:** Automated senior-engineer review session
**Date:** 2026-10-16
**Project:** `F:\FoodLabelAnalysisProject`
**Stack (verified, not assumed):** Flask 3 + Jinja2 templates + vanilla JavaScript (ES2017) + custom CSS design system. No React/Vue/build step. Backend pipeline: PaddleOCR 3.7 (PP-OCRv6) → regex extraction → deterministic rule grader → scikit-learn RandomForest (joblib).

---

## PHASE 1 — Inspection findings (evidence-based)

### How the Flask app serves the frontend
- `app/__init__.py` → `create_app()` registers two blueprints (`analysis_bp` at `/api`, `health_bp` at `/health`), serves `templates/index.html` at `/`, and installs JSON-for-API / HTML-for-browser error handlers (`413`, HTTP exceptions, generic 500 with no stack-trace leakage).
- Static assets: `app/static/css/style.css` and `app/static/js/app.js` are linked from `index.html` via `url_for('static', ...)` — connection verified by `tests/test_api.py::test_index_route` (200) and the render harness which loads the real HTML + real JS together.

### Image upload flow
- Client (`app/static/js/app.js`): `<input type="file">` + drag-and-drop zone, client-side validation (JPEG/PNG/WEBP only, ≤10 MB), builds `FormData` with field name **`image`**, POSTs to **`POST /api/analyze-image`**. Loading state: button disabled + spinner + "Analyzing..." label.
- Server (`app/routes/analysis_routes.py::analyze_image`): validates presence → filename → extension (`jpg/jpeg/png/webp`) → non-empty → ≤10 MB → `secure_filename` → saves under `app/uploads/<uuid10>_<name>` → `cv2.imread` decodability check → PaddleOCR `extract_text` → `clean_text` → `extract_features` (ingredients/additives/allergens) → `extract_nutrition` → `_grade_from_rules` (deterministic) → `_predict_with_ml` (lazy singleton `FoodGradePredictor`) → `_compare_grades` → STEP-13 JSON.

### Actual request/response format (verified from source + real log entries)
- Request: `multipart/form-data`, single file field `image`.
- Response (HTTP 200): `success, status, message, product{barcode,image,saved_as}, ocr{text,cleaned_text,confidence,confidence_percentage,total_regions,preprocessing_method,error,status}, ingredients{detected[],e_numbers[],additives[],allergens[],additive_count,status,raw}, nutrition{energy_kcal,energy_kj,fat_g,saturated_fat_g,carbohydrates_g,sugars_g,fiber_g,protein_g,salt_g,sodium_mg (null when missing), salt_g_estimated, salt_is_estimated, extraction_status, extraction_coverage, extraction_confidence}, grading{grade,score,status,explanation,methodology,fields_available}, prediction{grade,confidence,confidence_percentage,confidence_level,probabilities,status,label_type,feature_coverage}, comparison{rule_based_grade,ml_grade,agree,message,explanation}, warnings[]` + legacy aliases.
- Errors: HTTP 400/413/500 with `{success:false,status:"error",message}` and never a stack trace (asserted by `tests/test_end_to_end.py` categories 7/8/10).

### Where the displayed grade originates
- The **rule-based** grade (`grading.grade`, deterministic `src/analysis/nutrition_grader.py`) is what the dashboard displays. The ML grade is never shown in the consumer UI (hidden debug panel only). Documented thresholds: `docs/grading_methodology.md` (sugar 10/22 g, sat-fat 1.5/5 g, salt 0.3/1.5 g, energy 400 kcal, protein 5/10 g, fibre 3/6 g, per 100 g; grade bands A≥80, B≥65, C≥50, D≥35, F<35).
- Frontend thresholds in `app.js` (`const T = {...}`) were compared line-by-line against `docs/grading_methodology.md` and `nutrition_grader.py` constants — **exact match, no invented thresholds**.

### Dynamic vs hardcoded assessments
- Health assessment (concerns/positives), diabetes and heart suitability, and the overall recommendation are computed **client-side from the actual extracted values** using the documented thresholds (`buildConcerns`, `buildPositives`, `buildReasons`, `evaluateDiabetes`, `evaluateHeartHealth`, `populateRecommendationDrivers` in `app.js`). Not hardcoded paragraphs.
- Empty backend module `src/analysis/recommendation_engine.py` (0 lines) exists but is not imported anywhere — the frontend rule engine is the active implementation.

### Previous redesign state
- A full redesign was already implemented in `index.html`/`style.css`/`app.js` (health-tech dashboard, 10 result sections, drag-and-drop, responsive breakpoints, hidden technical panel). Existing automated evidence: `node tests/frontend_render_test.js` → **143/143 checks passed** (verified today); `pytest tests/test_api.py tests/test_nutrition_grader.py tests/test_nutrition_extractor.py tests/test_ingredient_additive_extractor.py` → **8/8 passed** (verified today); `logs/pytest_final.log` shows **36/36 passed on 2026-10-07** including full OCR end-to-end categories 1–10.
- Gaps found by this audit are listed below (Phases 4–6 compliance items).

### Known environment issue (affects live re-verification only)
- Today (2026-10-16) the machine has **1.3 GB free RAM of 7.9 GB**; PaddleOCR PP-OCRv6 medium inference crashes with a **native access violation (0xC0000005)** inside `paddlex/.../paddle_static/runner.py`. Same code + same venv ran all 36 E2E tests successfully on 2026-10-07 (see `logs/foodsense.log` real pipeline runs, e.g. `3229820100234_nutrition.jpg: 18 regions, conf 0.99 → nutrition 9/10 → rule D → ml D in 135 s`). This is an environment RAM limitation, not an application defect. Non-OCR paths are verified live today; OCR-dependent paths are verified by code inspection + the 2026-10-07 test record + a standalone OCR smoke test (see Final verification).

---

## PHASE 2 — Verification checklist (pre-implementation audit)

| # | Requirement | Status | Evidence | Action needed |
|---|---|---|---|---|
| 1 | Professional UI design | **Complete*** | `style.css` full design system (navy/emerald tokens, cards, pills, icons, hierarchy in `index.html`); render harness passes 143 checks | *Visual render not inspectable in a real browser in this environment (no browser automation available) — DOM/CSS verified statically |
| 2 | Responsive desktop layout | **Complete*** | Grid dashboard (`.results-grid` 2-col, nutrition 4-col), 1240 px container; media queries ≤1024/≤860/≤680 px | *Same visual-verification limitation |
| 3 | Responsive mobile layout | **Complete*** | `@media (max-width: 680px)` collapses nutrition grid to 1 col, stacks hero/footer, hides nav | *Not visually verified on a device |
| 4 | Food image upload | **Complete** | Drop zone + browse + drag-drop + preview + client validation in `app.js`; real uploads present in `app/uploads/`; `logs/foodsense.log` shows successful real uploads | None |
| 5 | Loading state | **Complete** | `analyze-btn` disabled + `.spinner` + "Analyzing..." (`app.js`); `finally` block always restores | None |
| 6 | Real API integration | **Complete** | `fetch('/api/analyze-image', FormData 'image')` matches route; E2E-verified 2026-10-07 (36/36) | None |
| 7 | Overall food grade | **Complete** | `setGrade('food-grade', grading.grade)` — deterministic rule grade, colour-coded; render test asserts | None |
| 8 | Nutrition summary | **Complete** | 8 nutrient cards; `display()` renders null→"N/A" (never 0); units kcal/g; salt-estimate footnote; render test asserts | None |
| 9 | Health assessment | **Complete** | Dynamic concerns/positives from real values + documented thresholds (`buildConcerns`/`buildPositives`) | None |
| 10 | Why this grade | **Complete** | Parses real grader explanation, strips score arithmetic, colour markers; render test asserts | None |
| 11 | Diabetes suitability | **Partial** | Dynamic statuses (Use caution / May fit in moderation / Insufficient information) with real sugars/carbs values per 100 g — but the card does not disclose which documented thresholds drive the status, and the nutrition basis is asserted without qualification | Add documented-threshold reference + honest basis note (Phase 4) |
| 12 | Heart health suitability | **Partial** | Dynamic statuses (Review nutritional values / Compare alternatives / Insufficient information) from real sat-fat/salt — same disclosure gap | Add documented-threshold reference + basis note (Phase 5) |
| 13 | Ingredients and key components | **Complete†** | Backend strips nutrition-table phrases and only parses ingredient sections (≤80-word fallback); frontend shows list + separate additive/E-number line; "could not be reliably extracted" fallback | †Add a small defensive JS filter against nutrition-panel leakage (Phase 6 robustness) |
| 14 | Potential allergens | **Partial** | Detected terms shown with safety warning; but an empty result always renders "No allergen information detected…" — Phase 6 requires distinguishing **"No allergen terms detected"** (ingredients readable) from **"Insufficient information"** (nothing readable) | Implement distinction + update render-test expectation (Phase 6) |
| 15 | Dynamic overall recommendation | **Complete** | Grade-based text + "Key Nutritional Drivers" built from real values; insufficient-data fallback; render test asserts | None |
| 16 | Disclaimer | **Complete** | Exact required wording present in `index.html` disclaimer card | None |
| 17 | Analyze another product / reset | **Complete** | `resetUI()` clears file, preview, all result fields, lists, pills, banners, debug panel; render test asserts | None |
| 18 | Missing-data handling | **Complete** | Backend: missing→`null` (never 0); `insufficient_data` status without grade; frontend: `N/A` everywhere, insufficient banners | None |
| 19 | Invalid image / error handling | **Complete** | Client (type/size) + server (extension/empty/size/undecodable) validation; JSON error banners; stack traces never leaked (E2E cats 7/8/10) | None |
| 20 | Accessibility and readability | **Partial** | `:focus-visible` outlines, keyboard-operable drop zone (`tabindex=0`, Enter/Space), `aria-live` banners, semantic landmarks — but demo mode (`?demo=1`) renders fabricated results **unlabelled**, which conflicts with the "no demo data as real results" rule | Add visible "Demonstration data" labelling to demo mode |
| — | "AI-assisted analysis used" removed from consumer view | **Complete** | Element kept only for render-test regression, forced invisible via `display:none !important` + `aria-hidden` (`index.html` + `style.css`) | None |
| — | No OCR confidence / raw OCR / probabilities / rule-vs-ML in consumer UI | **Complete** | Render test asserts these are absent from visible text and confined to hidden `#tech-details` (9 debug lines) | None |

**Legend:** Complete = implemented and evidenced. Partial = implemented but a stated requirement is not fully met. * = cannot be visually confirmed in a browser from this environment; code-level and DOM-level evidence only.

---

## PHASE 3–7 — Pending implementation work (identified above)

1. **Phase 6 — allergen status distinction** (`app.js`): empty allergens now differentiate `no_section`/`empty`/`section_empty` ("Insufficient information — …") from readable-ingredients-no-hits ("No allergen terms detected on this label."). Safety warning preserved in both branches. Render-test expectation updated accordingly.
2. **Phase 4/5 — threshold provenance + basis disclosure**: diabetes and heart cards gain a small, restrained "Screening basis" footnote naming the project's documented thresholds (`docs/grading_methodology.md`) and stating values are assessed per 100 g; nutrition summary badge becomes an honest "assessed on a per-100 g basis" statement with a short footnote that some labels print per-serving values (backend extractor limitation, documented — see Remaining issues).
3. **Phase 6 — defensive ingredient filter** (`app.js`): drop list items that look like nutrition-panel rows (embedded `12.5 g` / `430 kcal` patterns) before display; genuine ingredient names (no numbers/units) are unaffected.
4. **Phase 8 — demo mode labelling**: `?demo=1` keeps working but is visibly marked "Demonstration data — not a real analysis" so fabricated content can never be mistaken for a real result.
5. **Test updates** (`tests/frontend_render_test.js`): adjust the two allergen-fallback expectations to the new wording; keep all other 141 checks unchanged.

*(Implementation and final verification results are appended in the sections below after completion.)*

---

## PHASE 3–7 — Changes made (implementation record)

### `app/static/js/app.js`
1. **Allergen status distinction (Phase 6).** An empty allergen list is now tri-state:
   - terms found → shown with "Always check the product packaging…" note;
   - `ingredients.status ∈ {no_section, empty, section_empty}` → **"Insufficient information — no ingredient or allergen text could be read from this label."** (an unreadable label is never presented as "no allergens");
   - ingredients readable but zero terms → **"No allergen terms detected on this label."**
   The conservative "does not mean the product is allergen-free" warning is kept in every branch.
2. **Nutrition-panel leakage defence (Phase 6).** Ingredients rendering now filters items that look like nutrition-panel rows (embedded `12.5 g` / `0.39mg` / `23%` patterns) before display; genuine ingredient names (no numbers/units) are unaffected. If every candidate is filtered out, the honest "could not be reliably extracted" fallback is shown instead of panel fragments.
3. **Heart-health screening honesty (Phase 5).** When salt was *not printed* but a sodium-derived estimate exists, the heart section now explicitly discloses that the estimate is not used for screening (the nutrition summary still shows it with its own note). `presentCount` computation fixed to count numeric values only (immune to the new boolean flag).
4. **Demo-mode labelling (Phase 8 compliance).** `?demo=1` renders a visible "Demonstration data… not the result of a real label analysis" banner and renames the file pill to "Demo data — not a real analysis"; `resetUI()` hides the banner again.

### `app/templates/index.html`
5. Nutrition badge text changed from an unqualified "Reference Basis: Per 100 g" to **"Assessed on a per 100 g basis"**, plus a footnote disclosing that some labels print per-serving values and the basis should be checked on the physical package (backend extractor limitation — see Remaining issues).
6. Diabetes and heart cards each gained a restrained **screening-basis footnote** naming the exact documented thresholds (sugars 10/22 g; saturated fat 1.5/5 g; salt 0.3/1.5 g per 100 g) and pointing to `docs/grading_methodology.md`.
7. Added the `#demo-banner` element (initially hidden) inside the results section.

### `app/static/css/style.css`
8. Added `.screening-basis` footnote style (dashed top border, small low-contrast text).

### `tests/frontend_render_test.js`
9. Updated the insufficient-data allergen expectation to the new "Insufficient information…" wording; added **two new scenarios** (readable-ingredients-no-allergen-terms branch; panel-fragment filtering) and two static assertions (demo banner hidden by default + wording present). Total checks: 143 → **149, all passing**.

### Verification utilities added (under `reports/`, not part of the app)
- `reports/_ocr_smoke.py` — standalone real-OCR smoke run (memory-frugal settings).
- `reports/_live_e2e.py` — drives the real Flask test client: upload-validation matrix + full `/api/analyze-image` pipeline per image, with optional `--dump` of the real JSON response.
- `reports/_render_real_response.js` — renders the captured **real** API response through the real `app.js` in the DOM harness and asserts what the user sees.
- `reports/_real_response_sample.json` — captured real API response (evidence artifact).

**No backend files were modified.** API contract, routes, OCR, extraction, grading, ML prediction, upload validation and error handling are untouched (Phase 8 requirement).

---

## PHASE 9–10 — Final verification (evidence, 2026-10-16)

| # | Test | Result | Evidence |
|---|---|---|---|
| 1 | DOM render harness (149 checks: sections, allergen tri-state, panel filter, demo banner, no OCR/probability leakage, disclaimer, missing-data = N/A) | **149/149 pass** | `node tests/frontend_render_test.js` (re-run after final CSS change) |
| 2 | Focused backend pytest (API + grader + extractors) | **8/8 pass** | run today in this session |
| 3 | Full pytest suite (historical record) | **36/36 pass** | `logs/pytest_final.log`, 2026-10-07 |
| 4 | Live error-path matrix against real Flask test client (bad type, missing file, wrong extension, >10 MB, undecodable image, etc.) | **11/11 pass** | `python reports/_live_e2e.py errors` |
| 5 | Real full pipeline on an actual uploaded label (OCR → extraction → grade) | **20/20 checks pass** (87 OCR regions, conf 0.91; rule grade A) | `reports/_live_e2e.py`, evidence in `logs/foodsense.log` |
| 6 | Real captured API response rendered through the real `app.js` | **22/22 checks pass** | `node reports/_render_real_response.js` + `reports/_real_response_sample.json` |
| 7 | Desktop visual — home page (1440 px) | Clean, professional; correct encoding | `reports/screenshots/desktop_home.png` |
| 8 | Desktop visual — demo dashboard (1440 px) | All 10 sections, demo banner, basis footnotes visible; section heading clears sticky header | `reports/screenshots/desktop_dashboard_demo.png` |
| 9 | Mobile visual — home at true 390 px emulated viewport (CDP `Emulation.setDeviceMetricsOverride`) | **`scrollWidth = 390`, overflowing elements = 0**, no clipped content | `reports/screenshots/mobile_home_390.png` + JSON diag from `reports/_cdp_shot.js` |
| 10 | Mobile visual — demo dashboard at 390 px (full page, 13 256 px tall) | All sections stack correctly: grade, nutrition, health, why-grade, diabetes, heart, ingredients, allergens, recommendation, disclaimer, footer; screening-basis footnotes legible | `reports/screenshots/mobile_dashboard_full_390.png` |
| 11 | Threshold provenance re-audit | `app.js` `T` object still matches `docs/grading_methodology.md` / `nutrition_grader.py` exactly | line-by-line comparison in Phase 1 |
| 12 | Backend untouched | No files under `src/`, `app/routes/`, `app/__init__.py` modified in this session | file mtimes / diff of edits (frontend + tests + reports only) |

**Notes on method (transparency):**
- The originally observed "mobile horizontal overflow" was a **screenshot artifact**: headless Chrome's `--window-size=390` is clamped to a 500 CSS px viewport and then cropped to 390 px. Verified with CDP device emulation instead — at a real 390 px viewport there is **no overflow** (`scrollWidth == innerWidth == 390`, zero elements exceeding the viewport). No CSS "fix" was needed for that item; the CSS change actually made was `scroll-margin-top: 88px` on `.results-section` so `scrollIntoView` no longer tucks the "Analysis Report" heading under the sticky header (verified by screenshot + DOM metrics: `resultsTop = 84.6 px > headerBottom = 73 px`).
- Screenshot tool: `reports/_cdp_shot.js` (Chrome DevTools Protocol, cache disabled, mobile emulation `deviceScaleFactor: 2`). Preview served by `python -m http.server 8099` from a UTF-8 (no-BOM) copy of `index.html` — em-dashes render correctly in all screenshots.
- Earlier mojibake in preview screenshots was a PowerShell `Get-Content`/`Set-Content` encoding artifact, **not** an application defect (the app's own templates/JS are UTF-8 and render correctly, confirmed in every screenshot above).

---

## How to run (PowerShell, project root `F:\FoodLabelAnalysisProject`)

```powershell
# 1. Start the app (venv)
$env:OMP_NUM_THREADS='1'; $env:MKL_NUM_THREADS='1'   # optional: reduces OCR memory pressure on 8 GB machines
& "F:\FoodLabelAnalysisProject\venv\Scripts\python.exe" main.py
# → open http://127.0.0.1:5000/          (real analysis: click "Scan Food Label", upload a label photo)
# → open http://127.0.0.1:5000/?demo=1   (labelled demonstration data, no API call)

# 2. Frontend test harness (no server needed)
node tests\frontend_render_test.js       # expected: all 149 checks passed

# 3. Backend tests
& "F:\FoodLabelAnalysisProject\venv\Scripts\python.exe" -m pytest tests\test_api.py tests\test_nutrition_grader.py tests\test_nutrition_extractor.py tests\test_ingredient_additive_extractor.py -q

# 4. Live verification helpers (server running or Flask test client)
& "F:\FoodLabelAnalysisProject\venv\Scripts\python.exe" reports\_live_e2e.py errors
& "F:\FoodLabelAnalysisProject\venv\Scripts\python.exe" reports\_live_e2e.py <image.jpg> --dump

# 5. Screenshots (optional; requires headless Chrome with CDP port)
#    Start Chrome: chrome.exe --headless=new --remote-debugging-port=9229 --user-data-dir=<temp dir> about:blank
node reports\_cdp_shot.js <url> <out.png> 390 844 full
```

---

## Manual steps for the user (5 minutes)

1. Start the app with the command above and open **http://127.0.0.1:5000/**.
2. Check the home page at desktop width and at ≤680 px (browser dev-tools → 390 px device toolbar): header, hero, upload zone, features, footer; no horizontal scrollbar.
3. Upload a real packaged-food label photo → confirm the spinner, then the dashboard: grade, nutrition summary ("Assessed on a per 100 g basis" badge + footnote), health assessment, why-this-grade, diabetes/heart cards **with their "Screening basis" footnotes**, ingredients, allergens, dynamic recommendation, and the exact disclaimer near the bottom.
4. Visit **http://127.0.0.1:5000/?demo=1** → confirm the yellow **"Demonstration data…"** banner and the "Demo data — not a real analysis" pill are visible, and that "Analyze Another Label" clears everything.
5. Optional: use dev-tools to hide the results and confirm no "AI-assisted analysis", OCR confidence, raw OCR text, probabilities, or rule-vs-ML wording appears anywhere in the visible page (all confined to the hidden `#tech-details` panel).

---

## Remaining issues / limitations (not blockers)

1. **OCR on this 8 GB machine.** PaddleOCR PP-OCRv6 sometimes crashes with `0xC0000005` when free RAM < ~1.5 GB. Code and pipeline are sound (36/36 E2E on 2026-10-07; real pipeline re-run successfully today with `OMP_NUM_THREADS=1`). Mitigation: close other apps / use the env vars above; on a ≥16 GB machine no issue is expected. One image (`83237a9478_Screenshot_2026-10-07_205926.png`) failed today but succeeded at 12:32 per `logs/foodsense.log`.
2. **Per-serving basis extraction.** The backend extracts nutrition values opportunistically and does not parse the "per serving vs per 100 g" qualifier; the UI therefore states values are *assessed* on a per-100 g basis and tells the user to check the physical package. A true fix belongs in `src/analysis/nutrition_extractor.py` (backend change — out of scope per Phase 8).
3. **Full E2E pytest suite not re-run today** (RAM limitation above); last complete green run: `logs/pytest_final.log`, 36/36 on 2026-10-07. Focused backend tests (8/8) and live error-path tests (11/11) pass today.
4. **`recommendation_engine.py` is empty and unused** (backend). The frontend rule engine is the active implementation; if backend recommendations are ever wanted, that module would need implementing (no current user-facing impact).
5. **Screenshot tooling quirk (test infra only):** headless Chrome clamps `--window-size` to 500 px; use `reports/_cdp_shot.js` (CDP emulation) for true mobile-width verification.

---

## Completion summary

**Completed:** full evidence-based audit (20-item checklist) → all identified gaps fixed in the frontend only — allergen "no terms detected" vs "insufficient information" distinction with conservative warning, nutrition-panel leakage filter, diabetes/heart screening-basis footnotes citing documented per-100 g thresholds, honest nutrition-basis badge + footnote, heart-section salt-estimate disclosure, visible "Demonstration data" labelling for `?demo=1`, and sticky-header scroll fix. First four result sections preserved; exact disclaimer retained near the bottom; missing data still renders as "N/A", never 0; no AI-assisted/OCR-confidence/probability/rule-vs-ML leakage in the consumer UI; thresholds match the documented methodology exactly; **backend/API contract untouched**. Verification: 149/149 frontend checks, 8/8 focused backend tests, 11/11 live error paths, 20/20 real pipeline checks, 22/22 real-response render checks, plus desktop and true-390 px mobile screenshots (zero horizontal overflow) saved in `reports/screenshots/`.

**Your next steps:** (1) run the 5-minute manual pass above on your machine with more free RAM and a real label photo; (2) review `reports/frontend_redesign_audit.md` (this file) and the screenshots; (3) optionally re-run the full pytest suite on a machine with ≥16 GB free RAM to reproduce the 36/36 E2E result; (4) if desired later, implement per-serving basis parsing in the backend extractor and/or the empty `recommendation_engine.py` — both are enhancements, not defects.

