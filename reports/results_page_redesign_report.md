# Results Page Redesign Report

**Reference:** `C:\Users\jeeva\Downloads\Desktop results page.pdf`
**Date:** 2026-10-23
**Scope:** Visual and interaction redesign of the analysis results page only. The
upload flow, OCR pipeline, API routes, response schema, and rule-based grading are
unchanged. Every value shown on the page is mapped from the real
`POST /api/analyze-image` response — nothing is hardcoded from the reference PDF.

---

## 1. Files changed

| File | Change |
|---|---|
| `app/templates/index.html` | Results section (`#results-section`, lines 192–375) rebuilt into the reference layout: results header, incomplete-state card, Section A score card, Section B nutrient table, Section C insight cards, Section D recommendation banner, Section E four accordions, disclaimer footer. Cache-bust `?v=20261024`. |
| `app/static/css/style.css` | New “Results Page Redesign” block appended (lines 1586–2080, ~495 lines): light neutral page background, white rounded cards, circular grade badge, grade scale, nutrient rows with bars, status pills, insight/recommendation/accordion styles, `.visually-hidden`, and a `@media (max-width: 760px)` block for the single-column mobile layout (incl. header wrapping + filename-pill ellipsis). |
| `app/static/js/app.js` | Element refs, `GRADE_STATUS`/`GRADE_CLOSING` maps, `NUTRIENT_ROWS` spec, `nutrientStatus()`, `buildNutrientRows()`, `buildGradeScale()`, `buildHeadlineSummary()`, `buildInsights()`, `buildRecommendation()`, `joinList()`, `wireAccordions()`, `resetDashboard()`, and a full rewrite of `populateResults()` (sections A–E). Removed dead code from the old dashboard (`setGrade`, `gradeColors`). |
| `tests/frontend_render_test.js` | Rewritten for the new DOM: 196 assertions covering sections A–E, incomplete state, accordion toggles, hidden technical panel, medical-claim guard, reset, static markup. |
| `tests/frontend_fetch_test.js` | Grade element id updated (`food-grade` → `grade-circle`); all 33 request-lifecycle assertions kept and passing. |

Preserved IDs (consumed by existing tests/flows): `#results-section`,
`#error-banner`, `#warning-banner`, `#loading-spinner`, `#analyze-btn`,
`#reset-btn`, `#reset-top-btn`, `#result-filename`, `#ai-assisted-note`,
`#tech-details`, `#det-ingredients`, `#det-additives-line`, `#det-allergens`,
`#allergen-note`, `#why-list`, `#diabetes-text`, `#heart-text`.

---

## 2. Section-by-section design → real data mapping

### A — Overall health score (score card)

| UI element | Source (real API field) | Behaviour |
|---|---|---|
| Circular grade badge | `grading.grade` (`A`–`F`, or absent) | Green/amber/red circle via `data-grade`; em dash (—) when no grade. |
| Health score | `grading.score` | `Health score {score} / 100`; `Health score unavailable` when absent — never a fabricated number. |
| Status line | derived from `grading.grade` | `A`/`B` → **Good choice**, `C` → **Okay now and then**, `D`/`F` → **Consider an alternative**, no grade → **Not enough information**. |
| Explanation | `nutrition.*` + `grading.grade` | Composed from detected values only (e.g. “Moderately high in salt, but a good source of protein. A good choice as part of a balanced diet.”). Falls back to the project’s insufficient-data sentence. |
| Grade scale | `grading.grade` | **Five segments for the project’s actual grades A–F** (the reference showed A–E; rendering A–E would misstate the grading scheme). The current grade is highlighted (`is-current`, “· You are here”) plus a `.visually-hidden` text equivalent (`grade-scale-text`) for screen readers. |

### B — “What’s in 100 g” nutrient rows

Rows render in the code’s order (`NUTRIENT_ROWS` in `app/static/js/app.js`). The
pill thresholds are exactly the project’s documented scoring bands
(`docs/grading_methodology.md`), with boundary semantics “≤ band” = band value:

| Row | API field | Status pill thresholds (from `docs/grading_methodology.md`) |
|---|---|---|
| Saturated fat | `nutrition.saturated_fat_g` | Low ≤ 1.5 g, Medium ≤ 5 g, else High (documented −5 / −20 point levels). |
| Calories | `nutrition.energy_kcal` | Low ≤ 400 kcal, High > 400 kcal — single documented threshold, **no Medium band**. |
| Salt | `nutrition.salt_g` | Low ≤ 0.3 g, Medium ≤ 1.5 g, else High. |
| Sugars | `nutrition.sugars_g` | Low ≤ 10 g, Medium ≤ 22 g, else High. |
| Fibre | `nutrition.fiber_g` | Good > 3 g, Excellent > 6 g, else Low (`high-good` direction: bigger is favourable). |
| Protein | `nutrition.protein_g` | Good > 5 g, Excellent > 10 g, else Low. |
| Carbohydrates | `nutrition.carbohydrates_g` | **Not graded** (no documented threshold — `kind: 'info'`). |
| Total fat | `nutrition.fat_g` | **Not graded** (no documented threshold — `kind: 'info'`). |

Rules enforced and tested:

* Every row renders **name · value · bar · pill**, with colour **and** a text
  label (green `Low/Good`, amber `Medium`, red `High`, grey `Not graded`) so the
  meaning never depends on colour alone.
* Missing value → **“Not detected”** pill and value — **never `0`** (asserted:
  no row value equals `0 g`/`0 kcal` in either fixture).
* Salt printed as `salt_is_estimate` → pill reads **“Check value”** and the
  `salt-estimate-note` line explains the sodium × 2.5 derivation.
* Bar width = `min(100, value / (2 × reference) × 100)` where the reference is
  the documented “high” level for that nutrient (e.g. protein 10 g → 50 %).
* Basis note (`nutrition-basis-note`) states values are compared per 100 g using
  the project’s documented thresholds.

### C — Good / Watch out cards

Built from the same threshold table (`buildInsights`):

* Positive facts confirmed from detected values only
  (“Good protein source (8.5 g).”, “Excellent fibre (6.2 g) supports digestive
  health.”).
* Watch-out facts only when a row is Medium/High (“High sugars.”).
* When nothing supported → **neutral wording**
  (“No positive factor could be confirmed from the values detected on this
  label.” / “No high values were detected in the analysed nutrients.”) — no
  invented positives or negatives.

### D — One recommendation

A single sentence derived from `grading.grade` plus value checks (e.g. grade A →
“A balanced choice — suitable as part of your regular diet.”). Insufficient data
→ “We couldn’t read enough of this label to make a recommendation — try a
clearer, straight-facing photo of the nutrition table.” No medical, diagnostic,
or safety claims (regex-guarded in tests).

### E — Four accessible accordions

| Accordion | Sources | Notes |
|---|---|---|
| For people with diabetes | `nutrition.sugars_g`, `nutrition.carbohydrates_g` | Cautious informational copy; inline status pill; honest fallback when sugars/carbs are missing (“…cannot be determined from the available label information”). |
| For heart health | `nutrition.saturated_fat_g`, `nutrition.salt_g`/`sodium_mg`, `salt_is_estimate` | Cautious copy scoped to “the available label information”. |
| Ingredients & allergens | `ingredients.detected`, `e_numbers`, `additives`, `allergens`, `status` | Distinguishes “No allergen terms detected” from “Insufficient information”; keeps the standing disclaimer that non-detection **does not mean allergen-free**. Nutrition-panel fragments are filtered out of the ingredient list. |
| How is this score calculated? | `grading.explanation` | Each reason rendered as Good/Watch-out marker + text; score arithmetic (`pts`) stripped; insufficient → single honest sentence. |

All four buttons are real `<button>` elements with `aria-expanded`,
`aria-controls`, and a visually-hidden-but-focusable panel region; the panel is
toggled with click and updates `aria-expanded` (covered by Test 1b). Panels
collapse on reset.

### Footer

Concise consumer disclaimer: “For information only. Not medical advice. People
with medical conditions should follow their healthcare professional’s
guidance.” No long clinical text.

### Hidden by design (verified absent from visible UI)

OCR confidence, raw/cleaned OCR text, preprocessing method, ML probabilities
(`47.91`), rule-vs-ML comparison, training-label details. They remain only in
the hidden `#tech-details` debug panel (`display:none`), which is excluded from
visible text in tests. The ML “AI-assisted analysis used.” note stays, but only
when `prediction.status === 'completed'`.

---

## 3. Visual verification (headless Edge screenshots)

Rendered the real template + real `app.js` in headless Chromium with the real
`?demo=1` payload (demo data is labelled as such — banner + header pill).

* **Desktop 1400 px** — matches the reference: results header (wordmark +
  filename pill + “Scan another label”), demo banner, Section A with green
  circular `A`, `HEALTH SCORE 85 / 100`, “Good choice”, explanation, A–F scale
  with “A · You are here” ring, Section B rows with bars/pills, C/D cards, 2×2
  accordions with inline status pills, disclaimer, footer CTA.
  Screenshot: `results_desktop.png` (371 KB, captured 2026-10-23).
* **Mobile (forced 390 px layout)** — `@media (max-width: 760px)` active:
  header wraps onto two lines with an ellipsised filename pill, score row
  stacks, grade scale wraps 3+2, nutrient rows become name/value → bar → pill,
  insight cards and accordions become single column. A DOM width probe over all
  elements reported **zero elements wider than the 390 px viewport** (no
  horizontal overflow). Screenshot: `results_mobile390.png`.

Note: the wider site's pre-existing navigation/hero sections have no mobile menu
(out of scope — the upload flow is untouched and works at desktop width; the
results section itself is fully responsive). All screenshots are stored in
`reports/*.png`; the same page rendered with **real API responses** (live
end-to-end payloads) is covered in §6.1.

---

## 4. Testing

| Test | Result |
|---|---|
| `node tests/frontend_render_test.js` | **196/196 checks passed** (sections A–E, incomplete state, pills/bars, accordion toggles + `aria-expanded`, hidden technical panel, medical-claim regex guard, reset clears rows/scale/recommendation/accordion, static markup contains new sections and all legacy ids removed). |
| `node tests/frontend_fetch_test.js` | **33/33 checks passed** (success renders grade into `#grade-circle`, retry-after-failure re-renders, error/network/non-JSON/timeout banners, loading stops in every path, duplicate-submit blocking, reset aborts in-flight request, insufficient-data guidance, progress-stage polling). |
| `pytest tests/test_image_upload_regression.py` | see §6. |
| `pytest -q` (full suite) | see §6. |

Fixtures exercised by the DOM tests: a **successful** analysis (grade A, mixed
values, one additive, allergens found) and an **insufficient** analysis (all
nutrition nulls → incomplete-state card, “Not detected” everywhere, neutral
insight cards, no score/scale highlight, honest recommendation).

Live-server verification (real OCR on real images) is covered in §6.

---

## 5. Decisions and deviations from the reference PDF

1. **Grade scale shows A–F, not A–E.** The project’s rule grade is A–F
   (`docs/grading_methodology.md`); drawing A–E would misrepresent the grading
   scheme. Five segments keep the reference’s visual form and truthfulness.
2. **No “Edit & re-grade” button.** There is no working edit-and-regrade flow in
   the product, so the control was omitted rather than shipped as a dead button
   (per brief).
3. **“Check value” pill** appears only for salt derived from sodium
   (`salt_is_estimated`), never for printed values.
4. **Calories** are graded only against the documented > 400 kcal threshold;
   **carbohydrates** and **total fat** show “Not graded” instead of an invented
   band.
5. **Demo mode preserved**: `?demo=1` auto-populates and is loudly labelled
   (“Demonstration data…” banner + header pill) so sample values can’t be
   mistaken for a real analysis.
6. **Insufficient data** gets a helpful incomplete state (banner + card + CTA to
   retake the photo) instead of empty cards — but never a grade, score, or zero
   values.

---

## 6. Backend / end-to-end status

| Run | Result |
|---|---|
| `pytest tests/test_image_upload_regression.py -q` | **23/23 passed** (36 s) — includes the 5 `GET /api/analyze-image/status` tests (mid-flight stage, terminal states, unknown request id, worker-state enrichment), worker serialization, watchdog fail-fast, and OCR time-budget tests, all against the final OCR configuration. |
| `pytest -q` (full suite) | **82/82 passed, 0 failed** (575 s) — real-OCR end-to-end tests (`test_end_to_end.py`, `test_ocr.py`) exercised the adopted `prod_v1200` configuration live. |
| `node tests/frontend_render_test.js` | **196/196 checks passed.** |
| `node tests/frontend_fetch_test.js` | **33/33 checks passed.** |
| Live HTTP (`reports/_live_results_render_check.py`) | Successful label + label with missing values uploaded to a real `main.py` server; response JSON, per-stage status polling, and rendered pages captured — see §6.1. |

### 6.1 Live end-to-end evidence

Run: `.\venv\Scripts\python.exe -u reports\_live_results_render_check.py` — starts the
real `main.py` server (port `FLASK_PORT=5081`, server stdout logged to
`reports/_live_results_server.log`), uploads two real label images with a
`request_id`, polls `GET /api/analyze-image/status` while each runs, and saves the
full responses.

| Case | Image | HTTP | Wall time | Nutrition | Grade | Server log detail |
|---|---|---|---|---|---|---|
| Successful label | `3229820100234_nutrition.jpg` | 200 | **67.8 s** | `success` **9/10** | **D** (rule D + ML D, score 35, `prediction.status=completed`) | 1 OCR pass, 18 regions, conf 0.99, `standard` |
| Missing values | `3245550078964_nutrition.jpg` | 200 | **106.6 s** | `partial` **1/10** (salt only) | **C** (rule C, score 60; ML refused: `insufficient_data`) | 1 pass, 57 regions, conf 0.89; 3 warnings rendered in the notice banner |

**Real progress stages** — terminal status history for the successful request
(`livsuccess00000001`): `received (0.0 s) → reading_label (0.18 s) → extracting
(66.4 s) → grading (66.42 s) → done (67.5 s)`, with the live poller observing
“Preparing image” → “Reading nutrition label” → “Calculating grade” mid-flight.
Unknown request id → HTTP 404 (as the status tests pin). Under full CPU saturation
by Paddle inference, status requests returned 200 but often exceeded the poller’s
3 s client timeout — by design the frontend poller is best-effort (it keeps the last
known stage and never affects the analysis), which is exactly what the fetch tests
assert.

**Real payloads rendered in headless Chromium** via
`window.FoodSense.populateResults(...)` with the saved JSON
(`reports/_live_success_response.json`, `reports/_live_insufficient_response.json`):

* `reports/real_success_desktop.png` (1400×3600): D badge, `HEALTH SCORE 35 / 100`,
  “Consider an alternative”, explanation built from the actual values (6.3 g sat fat /
  27 g sugars / 476 kcal High; fibre and protein Good), D · You-are-here scale ring,
  all eight rows with correct pills — including **“Not graded”** for carbohydrates
  (66 g) and total fat (19 g) — Good/Watch-out cards, single recommendation,
  2×2 accordions with status pills (“Use caution”, “Compare alternatives”), footer
  disclaimer, and the preserved upload flow above it.
* `reports/real_missing_desktop.png` (1400×3600): the real notice banner (“Only part
  of the nutrition table could be read — some values may be missing.”), C/60/
  “Okay now and then”, seven **“Not detected”** rows (never `0`), salt 1.69 g → red
  **High** bar, neutral Good card (“No positive factor could be confirmed…”), single
  recommendation, and the diabetes accordion pill reading **“Insufficient information”**
  (honest fallback driven by missing sugars/carbs).
* `reports/real_missing_mobile.png` (496 px viewport, forced 390 px layout): stacked
  header and score card, grade scale wrapped 3+2, grid-area nutrient rows with
  left-aligned pills, single-column cards and accordions, no horizontal overflow.
* **Console clean** on all three renders (only the expected hidden debug-panel
  `console.log`; no uncaught errors, no failed resource loads).
* Artifacts: `reports/_live_success_response.json`, `reports/_live_insufficient_response.json`,
  `reports/_live_results_check.json`, `reports/_live_results_server.log`,
  `reports/_live_results_render_check.py` (rerunnable; cleanup fixed to
  `kill()` + reap, verified exit 0).

## 7. Limitations

* Visual verification used headless Chromium screenshots and DOM width probes,
  not a manual screen-reader session; accordion semantics were validated
  structurally (`aria-expanded`/`aria-controls` + keyboard-operable buttons)
  and by tests.
* The reference PDF was rendered at one size; exact pixel spacing (fonts,
  paddings) is an approximation of the reference, not a vector-perfect copy.
* Pre-existing site-wide mobile navigation (nav bar/hero) is unchanged; only the
  results section was made responsive as required.
