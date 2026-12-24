# Image Analysis Debug Report — FoodSense AI

**Date:** 2026-10-22
**Scope:** Diagnose and fix why (a) new mobile-phone photos stay in "Analyzing" forever,
(b) previously working images became very slow, and (c) the fixed frontend reported
`Analysis Error: timeout` while the server was still working — without breaking the
existing API, rule-based grading, ML models, or UI.
**Environment:** Windows, Python 3.11.9, paddleocr 3.7.0, paddle 3.3.1, opencv 5.0.0.93,
Flask dev server (`run.py` → `flask run`, threaded), CPU inference (no GPU).

---

## 1. Executive summary

The image-analysis path was not "broken" — it was **orders of magnitude too slow for
phone-sized photos**, the browser had **no timeout** (first report), and when a timeout
was later added it both **fired too early** and was **misclassified as a generic
failure** (second report: `Analysis Error: timeout` + "Analysis failed."). A third,
separate defect was found during the investigation: the user's failed phone photo is a
readable nutrition panel whose layout the extractor could not parse (0 of 10 fields).

All measured root causes, all now fixed:

| # | Root cause | Measured evidence |
|---|------------|-------------------|
| RC1 | Large phone photos were fed to PaddleOCR at **full resolution** (only small images were resized — up). | One OCR pass on a 3024×4032 (12 MP) photo: **875.31 s**. Same photo capped to 1600 px: **117.95 s** with identical text-region quality (19–20 regions, avg conf ≥ 0.977 at every cap). |
| RC2 | The adaptive OCR loop **always ran at least 2 OCR passes** (standard + thresholded), and up to **4** on weak results — multiplying RC1. | Source-verified in `src/ocr/ocr_engine.py` before editing; per-pass cost measured above. A strong 12 MP photo therefore cost 2 × ~875 s ≈ **~29 min** server-side; a weak one up to 4 passes. |
| RC3 | The frontend `fetch('/api/analyze-image')` had **no timeout/abort** — when the server took longer than the user's patience (or a proxy/browser dropped the idle connection), the spinner never stopped and no message appeared. | Source-verified in `app/static/js/app.js` before editing. |
| RC4 (hardening) | Paddle's predictor is not documented thread-safe; with the threaded Flask server, two simultaneous uploads could race inside `predict()` (undefined behaviour: corruption, crash, or hang). | Not observed in testing, but unguarded — now serialised by the persistent OCR worker thread (Section 5.3) and verified under two concurrent uploads (Section 8). |
| RC5 | The first timeout fix used `controller.abort('timeout')` — per the Fetch spec, aborting with a **string reason** makes `fetch` reject **with that plain string**, which has no `.name`/`.message`. The catch block's `error.name === 'AbortError'` check failed, so timeouts fell into the generic branch: console `Analysis Error: timeout`, UI "Analysis failed. Please try again." — **exactly the user's browser evidence**, at the reported line 264. Additionally the 120 s limit was shorter than measured processing (server completed the user's request in **156.7 s**, OCR ≈ 145 s). | Reproduced from source + spec; line numbers match the user's `app.js?v=20261022:264` console report exactly. Fixed with an explicit `timedOut` flag (rejection-shape independent), a 240 s limit, and a backend OCR time budget so the server finishes first (Sections 5.1, 6). |
| RC6 | The user's failed phone photo OCR'd **well** (50 text regions, conf 0.975) but nutrition extraction returned **0 of 10**: it is a stacked %GDA panel that prints the unit with the nutrient NAME ("Protein (g)") and the value on the FOLLOWING line ("8.2"), while every extractor pattern requires "label … value unit" on one line. | Measured on the exact OCR text of the real upload (`488d4fe47d_1000195944.jpg`): 0/10 before, **8/10 after** adding a strict stacked-panel fallback that requires the printed unit next to the printed keyword — values are read, never invented (Section 5.2). |
| RC7 (false lead — harness artifact) | An apparent **whole-process wedge** under the live dev server (every later request unresponsive, even validation-only ones) was investigated with GIL heartbeats and per-stage markers and traced to **the measurement harness itself**: the repro script captured the server's stdout into a `subprocess.PIPE` that was only drained after the run. Once the OS pipe buffer filled with Paddle's init chatter and log lines, the next `logger` call blocked inside the pipe write while holding the logging handler lock — freezing every thread that logs, including werkzeug's access logging. | The wedge always struck at exactly the last log line, tracking cumulative log volume (request 3 in runs 1–2, mid-request in run 3, `post_nutrition` in run 4) — not app logic; pure-Python stages cannot hold the GIL. In-process runs and file-logged runs never wedged. Fixed in the harness (server stdout → file). The OCR worker thread + per-pass watchdog added during the investigation are **retained as hardening** (Section 5.3): they pin a serialization contract and give an honest, bounded failure if any OCR pass ever does stall. |

Checked and **ruled out as causes** (measured, not assumed):

- **PaddleOCR re-initialized per request: NO.** The engine is created **once at module
  import** (`src/ocr/ocr_engine.py`, module level) and reused for every request;
  one-time init measured at **8.6–102.6 s** across runs at process start (never per
  request).
- **EXIF orientation ignored: NO (for JPEG).** With the installed OpenCV, `cv2.imread`
  applies EXIF orientation by default (`IMREAD_IGNORE_ORIENTATION` exists and is *not*
  set). Verified on a synthetic JPEG tagged Orientation=6: cv2 output shape matched
  PIL's `exif_transpose` output exactly (`cv2_applies_exif_orientation: True`).
  PNG/WEBP effectively never carry EXIF orientation.
- **Extraction / cleaning / grading / ML: NOT the bottleneck.** All are deterministic
  regex + in-memory model calls (sub-second; exact per-stage numbers in Section 8).
- **Unreadable/invalid images: NOT a hang cause.** They return fast, honest 400 /
  `insufficient_data` responses (Section 8 edge-case matrix).
- **`enable_mkldnn` acceleration: TESTED and INCOMPATIBLE.** `PaddleOCR(...,
  enable_mkldnn=True)` crashes at initialization on this stack
  (paddle 3.3.1): `(Unimplemented) ConvertPirAttribute2RuntimeAttribute not
  support [pir::ArrayAttribute<pir::DoubleAttribute>]` (onednn_instruction.cc).
  The existing `enable_mkldnn=False` is therefore correct for this environment
  and was kept.

A real previously-uploaded photo in `app/uploads/488d4fe47d_1000195944.jpg` measures
**1832×4080 (7.5 MP)** — exactly the class of image that hit RC1+RC2 (tens of minutes
per request under the old code).

**2026-10-23 addendum:** with the hang/slowness root causes fixed, the remaining warm
latency was attacked with stage-level instrumentation and an ablation/config matrix
(50 benchmark records, no estimated numbers): one-time init 54.7 s cold → ≈23 s warm,
per-stage `stages_s` for every model, and a measured **quality-parity configuration
(`prod_v1200`) adopted at −9…−30 % per image** — while faster mobile-model variants
that lost nutrition fields were measured and rejected, and CPU thread tuning was
measured to be a null result. Real progress reporting (`GET /api/analyze-image/status`)
was added on top. Full evidence: **Section 12**.

---

## 2. Symptoms reported

**First report:**

1. New photos taken directly with a mobile phone stay in the "Analyzing" state and
   never produce results.
2. Previously successful food-label images also take a very long time to analyze.

**Second report (evidence captured after the first fixes were deployed):**

3. Browser console: `Analysis Error: timeout` at `app.js?v=20261022:264`; UI shows
   "Analysis failed. Please try again."
4. Flask completed the same request only **after 156.7 s**; OCR ≈ **145 s** of it;
   nutrition extraction returned **0 of 10 fields**.

## 3. Request path traced (upload → response → rendering)

| Step | File | What happens there |
|------|------|--------------------|
| 1 | `app/static/js/app.js` | `FormData` POST to `/api/analyze-image` via `fetch` (no timeout before this fix) |
| 2 | `app/routes/analysis_routes.py` | extension/size/empty validation → save to `app/uploads/` → `cv2.imread` decodability check |
| 3 | `src/ocr/ocr_engine.py` `extract_text` | adaptive OCR: 1–4 PaddleOCR passes (2–4 before this fix) on preprocessed candidates |
| 4 | `src/ocr/image_preprocessing.py` | resize → grayscale → CLAHE → denoise (→ threshold / sharpen / raw variants) |
| 5 | `src/text_processing/clean_ocr_text.py` | deterministic OCR text cleaning (regex) |
| 6 | `src/analysis/ingredient_additive_extractor.py` | ingredients / E-numbers / allergens (regex) |
| 7 | `src/analysis/nutrition_extractor.py` | multilingual nutrition values (regex; missing stays missing) |
| 8 | `app/routes/analysis_routes.py` `_grade_from_rules` | rule-based grade (0 values → `insufficient_data`, never a fake grade) |
| 9 | `src/ml/predict_grade.py` | Random Forest prediction (singleton predictor; < 3 fields → `insufficient_data`) |
| 10 | `app/static/js/app.js` `populateResults` | renders the STEP-13 JSON into the dashboard |

## 4. Diagnosis method (no guessing)

- **Stage instrumentation:** per-stage timers added to the route (decode, OCR, cleaning,
  ingredients, nutrition, grading, ML) and per-pass timers inside `extract_text`;
  returned as an additive `timings` response field and written to the server log.
- **Baseline measurement script** (pre-fix code, real PaddleOCR on CPU):
  - real 400×191 dataset label,
  - synthetic **sharp 12 MP** label (PIL-drawn nutrition panel, 3024×4032, JPEG) —
    a *timing fixture only*, not accuracy evidence,
  - synthetic **blurry 7.8 MP** upscale of the real label (worst case),
  - synthetic JPEG with **EXIF Orientation=6**,
  - per-pass cost probe at working sizes 3024×4032 / 2000 / 1600 / 1200 px.
- **Honesty note:** the synthetic fixtures are used **only to measure processing
  time vs image size**; no accuracy claim is made from them. Real-device testing
  with the user's phone remains pending (Section 13).

## 5. Root causes in detail

### 5.0 Additional report: frontend shows "Analysis failed." on phone uploads

The literal string **"Analysis failed."** exists only in `app/static/js/app.js` as the
fallback of one condition: a parsed JSON response where `data.success` is falsy **and
`data.message` is missing/empty** (`throw new Error(data.message || 'Analysis failed.')`).

Empirical probe of every non-OCR failure path of the running backend (test client,
exact status + body recorded — `error_path_probe.json`):

| Scenario | HTTP | `message` field |
|----------|------|-----------------|
| No file field | 400 | "No image file provided. Please choose an image first." |
| Empty file | 400 | "The uploaded file is empty." |
| `.heic` / `.gif` / `.bmp` / `.pdf` extension | 400 | "Unsupported file type… (HEIC hint)" |
| Junk bytes with valid extension | 400 | "The file could not be read as an image." |
| 11 MB upload | 413 | "Image is too large. Maximum size is 10 MB." |
| Wrong HTTP method | 405 | "The method is not allowed for the requested URL." |
| Malformed multipart body | 400 | "No image file provided…" |

**Result: `PATHS WITHOUT MESSAGE FIELD: []`** — the current server cannot produce a
`success:false` body without a message on any tested path, so it cannot produce the
bare "Analysis failed." string by itself. Combined with the source-level finding, the
realistic mechanisms for the user seeing it are:

1. **Stale cached frontend** — the browser ran an older `app.js` revision (the page
   references `/static/js/app.js` with **no cache-busting**, and the HTML shell had
   no `Cache-Control` headers, so a cached shell/JS could persist).
2. **Server process death during the long request** — reproduced: a full-resolution
   thresholded 12 MP pass **crashed the interpreter with an access violation
   (0xC0000005) inside Paddle native code** (Section 8.1). A dead dev server resets
   connections; depending on timing/retries the browser then shows network- or
   generic-failure messages.

Fixes applied regardless of which mechanism applied in the user's browser:

- HTML shell now sends `Cache-Control: no-store, no-cache, must-revalidate` and
  `app.js` is versioned (`?v=20261024`) so stale frontends cannot persist.
- Every outcome now has a distinct, human message (success / insufficient nutrition /
  invalid image / OCR problem / server error / timeout / unreachable server), covered
  by `tests/frontend_fetch_test.js` (33 checks) and
  `tests/test_image_upload_regression.py` (backend bodies).
- The underlying cause of failed/slow phone uploads — full-resolution multi-pass OCR
  (RC1/RC2) — is fixed and measured below.

### RC1 — No working-size cap: phone photos reached PaddleOCR at full resolution
`resize_image()` only *upscaled* images whose shorter side was < 600 px. A 12 MP phone
photo passed through untouched. Measured single standard OCR pass (detection +
recognition, CPU, PP-OCRv6-medium):

| Working image | Single OCR pass | Regions | Avg confidence |
|---------------|-----------------|---------|----------------|
| 3024×4032 (full 12 MP) | **875.31 s** | 20 | 0.983 |
| 2000 px long side | 162.98 s | 19 | 0.992 |
| **1600 px long side** | **117.95 s** | 19 | 0.991 |
| 1200 px long side | 85.28 s | 19 | 0.977 |

Downscaling to 1600 px gives an **~7.4× speedup** with **no measurable quality loss**
on this fixture (19 vs 20 regions, confidence 0.991 vs 0.983). (PaddleOCR itself also
warns it resizes inputs above its own 4000 px limit — i.e. the extra resolution was
pure cost.)

### RC2 — Adaptive OCR always paid 2–4 full-resolution passes
Before the fix, `extract_text()` always ran the standard **and** the thresholded
variant (2 passes) and compared scores; weak results triggered 2 more candidates
(original, sharpened) → up to 4 passes per request. Combined with RC1:

- strong 12 MP photo: 2 × ~875 s ≈ **~29 min** per request (both passes measured —
  Section 8),
- weak photo: up to 4 passes ≈ **~1 hour**.

Even the project's own small labels were slow: measured on the real 400×191 dataset
label (working size 1200×573 after the small-image upscale), the old algorithm cost
**161.37 s** in a fresh process (first request: 104.02 s + 55.99 s) and **102.10 s**
warm (70.71 s + 31.29 s) — matching the ~145 s per-analysis times seen in server logs.
Combined with RC1 this matches both reported symptoms (phone photos never visibly
finish; "previously successful" images take minutes per request).

### RC3 — Frontend never gave up
`fetch()` was called without a `signal`/timeout. A 30-minute server request meant a
30-minute "Analyzing…" spinner; a dropped idle connection left the UI waiting forever
with no message and no retry hint.

### RC4 — Concurrent uploads could race inside Paddle
`flask run` is threaded; two simultaneous uploads (two tabs, or a double submission
from another device) would call `ocr.predict()` concurrently — unsupported by Paddle's
 predictor and a potential hang/crash source.

### 5.1 Follow-up: `Analysis Error: timeout` at `app.js:264` — timeout fired AND was misclassified

The user's console showed `Analysis Error: timeout` at `app.js?v=20261022:264` with the
generic UI message. Two distinct defects were identified, both confirmed in source:

1. **Misclassification (wrong message).** The first timeout implementation called
   `controller.abort('timeout')`. Per the Fetch specification, aborting with a reason
   makes the `fetch` promise reject **with that reason itself** — here the plain string
   `'timeout'`, not a `DOMException`. In the catch block, `error.name === 'AbortError'`
   is `undefined === 'AbortError'` → false, `error instanceof TypeError` → false, so the
   code fell into the generic branch at line 264: `console.error('Analysis Error:',
   error)` printed **"Analysis Error: timeout"** and
   `error.message || 'Analysis failed. Please try again.'` (a string has no `.message`)
   produced the generic UI message — matching the user's report exactly.
2. **Timeout shorter than measured processing.** The limit was 120 s while the user's
   request legitimately needed **156.7 s** (OCR ≈ 145 s). Even with correct
   messaging, the client would still give up on valid long requests.

**Fixes:** an explicit `timedOut` flag set inside the timeout callback *before*
`controller.abort()` (detection no longer depends on the rejection's shape; the
`AbortError`-name check and a legacy `error === 'timeout'` check are kept as
belt-and-braces); the limit raised to **240 000 ms (4 min)** — comfortably above the
measured 156.7 s; and a **backend OCR time budget** (`OCR_TIME_BUDGET_S`, default 90 s,
env-tunable): the first OCR pass always runs, but once elapsed time exceeds the budget
no further candidate passes are launched, and the response honestly reports
`timings.ocr_budget_reached` plus a user-visible warning. This bounds worst-case server
time below the client timeout so the browser stop is a genuine safety net, not a
routine event. Regression tests cover the exact string-rejection shape
(`tests/frontend_fetch_test.js`, check 5b) and the budget behaviour
(`tests/test_image_upload_regression.py`, section 6).

### 5.2 Follow-up: OCR read the phone photo fine — the extractor couldn't parse its layout

The user's failed upload (`app/uploads/488d4fe47d_1000195944.jpg`, 1832×4080) was
OCR'd successfully: **50 text regions, avg confidence 0.975, 372 characters, single
standard pass**. Nutrition extraction still returned **0 of 10** fields. The captured
OCR text shows why — the photo is a stacked **%GDA panel** that prints the unit with
the nutrient *name* and the values on the *following line(s)* without units:

```
Protein (g)          <- name + unit
8.2                  <- per-100 g value
5.7                  <- per-serve value
11%                  <- %RDA
```

Every pattern in `src/analysis/nutrition_extractor.py` requires
"label … value unit" within ~20 characters (e.g. `Protein 8 g`), so a name-then-value
layout matches nothing — the label was honest (`insufficient_data` path), but a
readable panel went unused.

**Fix:** a strict stacked-panel fallback (`_stacked_find` / `_apply_stacked_fallback`)
runs **only for fields the same-line pass missed**. It accepts a value only with printed
evidence: a known nutrient keyword, a parenthesized token directly after it that is the
expected unit (or a ≤3-char OCR-mangled token like `()`; a *different real unit* such as
`Sodium (g)` is declined, digit-containing parens such as `(15)` are declined), and the
first bare number right after that token (a `-` or `%` there rejects the row rather than
sliding into the next row). Sub-rows (`Saturated`/`Trans`/`Added sugars`) are excluded,
mg-on-gram conversions reuse the documented /1000 rule, and all existing sanity checks
still apply afterwards.

**Measured on the exact OCR text of the user's photo:** 0/10 → **8/10**
(energy 384 kcal + 1606.66 kJ derived, protein 8.2 g, carbs 59.6 g, sugars 1.81 g,
fat 12.5 g, sat fat 6.2 g, sodium 1000 mg → 2.5 g salt **estimate kept in its own
field**). `salt_g` and `fiber_g` stay empty — the panel prints no such lines — and the
response contains no invented value (`tests/test_image_upload_regression.py`
section 7). The user's previously-failing photo now analyses end to end.

**Side finding (caught by the new tests):** during the earlier lazy-passes refactor the
threshold candidate's zero-argument lambda was invoked with an argument, so it died
silently on every weak result (`TypeError` swallowed by the candidate `except`) —
the most valuable fallback pass had been dead. Fixed (`lambda path: ...`) and now pinned
by a test asserting the exact pass set {standard, standard+threshold, original,
standard+sharpen}.

### 5.3 Live-run investigation: the "process wedge" was a measurement-harness artifact

While validating over real HTTP, the live runs appeared to show the whole server
process wedging after a large photo: request 3 logged `Analyzing upload …` and never
finished, and even validation-only requests (junk/HEIC/empty — which never touch OCR)
stopped getting responses. Because this resembled the user's original "stays in
Analyzing forever" symptom, it was investigated to the bottom before proceeding.

**Instrumented evidence (GIL heartbeat every 5 s + per-stage `DBG` markers):**

| Run | Last log line before silence | Heartbeats after that point |
|-----|------------------------------|-----------------------------|
| A | `Analyzing upload 'c7cce9d8d3_…'` (request 3) | stopped |
| B | `OCR … 1 pass(es) in 125.38s` (phone request, OCR **completed**) | stopped |
| C | `DBG stage=post_nutrition` — after cleaning/ingredients/nutrition, before grading (pure-Python stages) | stopped |

The wedge point moved between runs, always landing on *the last log line written* —
and it froze stages (regex text cleaning, pure-Python grading) that cannot hold the
GIL. That pointed at logging itself: the repro script started the server with
`stdout=subprocess.PIPE` and only drained the pipe **after** the run. Once the OS pipe
buffer filled with Paddle's init chatter plus the route/heartbeat log lines, the next
`logger` call blocked inside the pipe write **while holding the logging handler lock**
— every thread that logs (routes, heartbeats, werkzeug access logging) then blocked
behind it, producing a perfect illusion of a dead process on a healthy interpreter.

**Confirmation:** in-process runs (~15 calls including the large photo), the
file-logged manual server, and every `pytest` run never wedged — none of them piped
the server's stdout into an undrained buffer. With the harness fixed (server stdout →
file), the full 7-request live sequence runs clean (Section 8.5).

**Honest conclusions:**

- The application itself does **not** wedge under the threaded dev server. The user's
  real symptom was fully explained by RC1/RC2 (extreme slowness) + RC3/RC5 (timeout
  missing, then misclassified).
- The investigation surfaced one genuine operational lesson, now documented: if a
  deployment ever routes the server's console output into a pipe or consumer that
  stops reading, logging will block the app. Log to a file/console that is always
  drained in production.
- **Retained as hardening** (introduced during the investigation, pinned by tests in
  `tests/test_image_upload_regression.py` §8, no behavior change for healthy runs):
  all `predict()` calls run on one persistent `paddle-ocr-worker` thread — an
  explicit serialization contract instead of an incidental one — and a per-pass
  watchdog (`OCR_PASS_TIMEOUT_S`, default 300 s) converts any future OCR stall into
  an honest, bounded error response (surfaced through `extract_text`'s normal
  `error` path) instead of an unbounded wait.

## 6. Fixes applied

### `src/ocr/image_preprocessing.py`
- `resize_image()` now enforces `_MAX_OCR_DIMENSION = 1600` px on the **longer** side
  (downscale with `INTER_AREA`, which preserves thin text), keeps the existing
  small-image upscale (shorter side < 600 px, ≤ 3×, never above the cap), and leaves
  in-range images untouched. Explicit `scale_percent` behaviour unchanged.

### `src/ocr/ocr_engine.py`
- **Lazy adaptive passes:** run the standard pipeline first; if the result is strong
  (≥ 4 regions and avg confidence ≥ 0.75 — the existing `_is_weak` gate) **stop after
  1 OCR pass**. Only weak results trigger the extra candidates (thresholded, raw,
  sharpened — same 10% score margin, same method names as before).
- **OCR time budget** (`OCR_TIME_BUDGET_S`, default 90 s, env-tunable): the first pass
  always runs; once elapsed OCR time exceeds the budget, no further candidate passes
  are launched. The result records `timings.budget_s`, `timings.elapsed_s` and
  `timings.budget_reached`; the route surfaces a user-visible warning when the budget
  cut the search short.
- **Persistent OCR worker thread** (hardening, Section 5.3): every `ocr.predict()`
  runs on one long-lived `paddle-ocr-worker` thread; request threads enqueue and wait
  on an event. This makes Paddle serialization an explicit contract regardless of
  the request-thread scheduling, and exceptions are re-raised on the requesting
  thread (the worker can never die).
- **Per-pass watchdog** (`OCR_PASS_TIMEOUT_S`, default 300 s): a stalled pass fails
  that request honestly (`TimeoutError` → `extract_text`'s normal `error` result) and
  marks the engine unavailable, so later requests fail fast with an actionable
  message instead of waiting unboundedly.
- **Threshold-candidate bug fixed:** the lazy-passes refactor had made the threshold
  candidate a zero-argument lambda that was invoked with the image path, so it died
  silently on every weak result. Now `lambda path: preprocess_for_ocr(path,
  apply_thresh=True)` — verified by a test that pins the exact pass set.
- **Per-pass timing + image sizes** recorded in the result (`passes_run`, `timings`,
  `image_size` from a header-only read, `working_size`). Result schema otherwise
  unchanged (`text`, `confidence`, `regions`, `preprocessing_method`, `num_regions`,
  `error` preserved for all existing callers/tests).

### `app/routes/analysis_routes.py`
- Per-stage timers around decode / OCR / cleaning / ingredients / nutrition / grading /
  ML; returned as an **additive** `timings` object (existing STEP-13 fields untouched)
  and included in the server log line (now also logs OCR pass count and OCR time).
  `timings` additionally carries `ocr_budget_s` / `ocr_budget_reached`.
- When the OCR budget stopped the candidate search, a user-visible warning is added
  ("OCR time limit reached — alternative image-processing variants were skipped…").
- Unsupported-format message now mentions the iPhone HEIC case (export as JPEG) —
  additive text; the required "JPG" wording kept for API tests.
- No changes to validation, grading, ML, or response schema.

### `src/analysis/nutrition_extractor.py`
- **Stacked-panel fallback** for %GDA/columnar layouts whose unit sits with the
  nutrient name and whose values are on the following line(s) (Section 5.2). Runs only
  for fields the same-line pass missed; requires printed keyword + printed unit +
  adjacent number; declines wrong units, numeric parens, dashes and sub-rows; existing
  sanity checks unchanged. Same-line extraction results are byte-identical to before
  (regression-tested with a FR/EN label).
- Docstring updated to document the new matching rule.

### `app/static/js/app.js`
- **Timeout:** `AbortController` with a **240 s (4 min)** limit — chosen after measuring
  real processing (the user's request completed server-side in 156.7 s; warm 7.5 MP
  phone-photo requests measure ~87–140 s OCR on this machine, small labels ~47–62 s).
  An explicit `timedOut` flag is set *before* `controller.abort()`, so timeout
  detection cannot be defeated by the rejection shape (the earlier
  `abort('timeout')` string-reason bug misclassified timeouts as generic failures —
  Section 5.1). On expiry the user sees *"The analysis timed out after 4 minutes. The
  server may still be processing this image — please try again in a moment."* — the
  server genuinely cannot be cancelled mid-OCR, and the message says so.
- **Distinct error messages:** network failure (fetch `TypeError`) → *"Could not reach
  the server…"*; HTTP errors → the server's `message`; non-JSON responses → an
  "unexpected response" message; insufficient nutrition → the dedicated panel-photo
  guidance; timeout → the message above. Rendering errors no longer masquerade as
  network errors (request/render phase tracking).
- **Duplicate submissions blocked:** an `analysisInFlight` guard plus the disabled
  button; a second click during a request is ignored.
- **Cancel on reset / new file:** Reset, Remove, or selecting a new file aborts the
  in-flight request silently (no stale results rendered, no spurious error).
- **Loading state always stops:** the `finally` block hides the spinner and restores
  the button in every path; the button re-enables only when a file is still selected,
  so retry after an error works and reset leaves the UI consistent.

### Tests added
- `tests/frontend_fetch_test.js` (new, **33 checks**): drives the real `app.js` in a DOM
  stub — success rendering, HTTP-error message, network-failure message, non-JSON
  message, timeout message via `AbortError`, **timeout via plain-string rejection (the
  exact field bug, check 5b)**, spinner stop in all paths, duplicate-submission guard,
  silent reset-abort, retry-after-failure.
- `tests/test_image_upload_regression.py` (new, **23 tests**): success schema + additive
  timings, OCR-failure honesty, insufficient-nutrition message, invalid/HEIC/oversize/
  empty/missing-field messages, **OCR time-budget behaviour (unit + response-level)**,
  **stacked %GDA panel extraction on the real captured phone text with no-invention
  guards**, same-line-layout non-regression, API end-to-end with the stacked text,
  repeated-upload determinism. PaddleOCR is stubbed (fast); the real Flask route,
  extraction, grading and ML paths execute.
- `tests/test_end_to_end.py` category 6 updated with measured evidence: the "no
  nutrition" fixture image is actually a garbled multilingual %GDA table whose salt row
  is now safely readable (1/10, value printed on the label); the test still pins the
  no-invention contract (all other fields null, ML refuses at 1 field).
- Existing suites preserved: `tests/frontend_render_test.js` (196 checks after the
  results-page redesign) still passes; all other backend tests unchanged.

## 7. What was deliberately NOT changed

- Rule-based grading logic, response contracts (STEP-13 schema — only additive fields),
  Random Forest / SVM / XGBoost models and their artifacts (hash-verified in the ML
  work; untouched here), OCR cleaning/extraction logic, Flask routes beyond the
  additive `timings` and the additive `GET /api/analyze-image/status` endpoint with
  its per-request progress registry (§12.6 — the `POST /api/analyze-image` response
  schema itself is unchanged), and all unrelated frontend sections.
- No model retraining, no per-request retraining, no data or label changes.
- The results section of the UI was redesigned in a separate task against the same
  API and schema (`reports/results_page_redesign_report.md`); the upload flow, OCR
  pipeline, routes, and rule grading it depends on are unchanged here.

## 8. Measured results (before vs after) and edge cases

All numbers are wall-clock on this machine (CPU inference). Paddle's per-pass cost
varies with machine state — ranges across processes were 31–140 s for comparable warm
passes and 8.6–103 s for one-time engine init — so **within-run comparisons are
emphasised** over single absolute numbers.

### 8.1 OCR per-pass cost: before vs after

| Scenario | Before (old code) | After (fixed code) |
|----------|-------------------|--------------------|
| 12 MP photo, single standard pass | **875.31 s** at full resolution | **91.71 s** (capped to 1600 px; same 19 regions, conf 0.992) |
| Real 400×191 label, whole `extract_text` | **161.37 s** cold / **102.10 s** warm (always ≥ 2 passes) | **61.85 s** cold, **1 pass** (strong result stops immediately) |
| Real user phone photo 1832×4080 | ~29 min-class (full-res × 2–4 passes; threshold pass on full-res **segfaults** — 8.1) | **87.09 s** extract / **141.09 s** API, **1 pass** (working size 1600×718, 50 regions, conf 0.975) |
| Weak/blank image | up to 4 full-res passes (~1 h class) | 107.68 s (3 passes) measured **before** the OCR budget existed; the budget now stops the candidate search at ~90 s elapsed (≈116 s total for this image) |
| 12 MP thresholded pass | **crashed the interpreter** (0xC0000005 in Paddle native code) | not reached at full resolution anymore (cap); threshold candidate runs at ≤ 1600 px |

After-fix `extract_text` measurements (one process, engine init 44.26 s one-time,
excluded from per-call numbers):

| Fixture | Seconds | Passes | Working size | Regions | Avg conf | Notes |
|---------|---------|--------|--------------|---------|----------|-------|
| Real 400 px label | 61.85 | 1 | 573×1200 | 18 | 0.992 | small-image upscale kept |
| Real phone upload (user's failed photo) | 87.09 | 1 | 1600×718 | 50 | 0.975 | downscale from 1832×4080 |
| Synthetic sharp 12 MP | 91.71 | 1 | 1600×1200 | 19 | 0.992 | timing fixture only |
| EXIF Orientation=6 12 MP | 89.40 | 1 | 1200×1600 | 19 | 0.991 | orientation handled by cv2 |
| Blurry 7.8 MP upscale | 64.83 | 1 | 763×1600 | 18 | 0.984 | strong → 1 pass |
| Blank white | 107.68 | 3 | 900×1200 | 0 | — | honest "No text detected in image."; pre-budget run |

### 8.2 API end-to-end (real Flask route, in-process test client)

| Request | HTTP | Seconds | Result |
|---------|------|---------|--------|
| Real label, first request | 200 | **50.65** (OCR 47.88 + ML 2.58 model load) | success, nutrition **9/10**, rule D = ML D, agree |
| Real label, repeat | 200 | 47.54 | identical body (deterministic) |
| Real label, repeat #3 | 200 | 123.32 | same body; slower wall time under concurrent machine load — OCR stage variance, not a regression |
| Real user phone photo (before the extractor fix of §5.2) | 200 | 141.09 (OCR 140.71, 1 pass) | honest `insufficient_data`, "Nutrition information was not detected…" — correct for 0/10 read |
| Synthetic sharp 12 MP | 200 | 129.25 | success (grading completed) |
| EXIF Orientation=6 12 MP | 200 | 132.13 | success — no rotation problem |
| Truncated JPEG ("Premature end of JPEG") | 200 | 225.49 (1 pass 224.96) | partial decode OCR'd; coverage 3/10 with explicit warnings; no crash |
| Blank white | 200 | **572.85** | honest insufficient; **pre-budget** worst case: sharpen pass on pure noise took 456.86 s (standard 61.43 + original 54.14). The 90 s OCR budget (added after this run) stops this at ~116 s. |
| Junk bytes, `.jpg` | 400 | 0.09 | "The file could not be read as an image." |
| Two concurrent uploads (same engine) | 200, 200 | 132.71 + 257.32 | serialized by the OCR worker thread — no crash, both correct |

### 8.3 Server crash reproduction (why "Analysis failed." could appear)

A full-resolution thresholded 12 MP pass **crashed CPython with an access violation
(0xC0000005)** inside Paddle native code (old code path, reproduced in isolation). A
dead dev server resets connections; combined with the pre-fix absence of cache-busting
this is the documented mechanism for the bare "Analysis failed." string (§5.0). The
fixed pipeline never feeds full-resolution images to a threshold pass.

### 8.4 Extraction: the user's failed phone photo, before vs after

Measured on the exact OCR text captured from `app/uploads/488d4fe47d_1000195944.jpg`:

| Field | Before | After | Source of value |
|-------|--------|-------|-----------------|
| energy_kcal | — | 384.0 | printed "Energy (kcal) 384" (per-100 g column) |
| energy_kj | — | 1606.66 | documented kcal→kJ conversion (×4.184) |
| protein_g | — | 8.2 | printed "Protein (g) 8.2" |
| carbohydrates_g | — | 59.6 | printed |
| sugars_g | — | 1.81 | printed "-Total Sugars (g) 1.81" (not the "Added Sugars" sub-row) |
| fat_g | — | 12.5 | printed "Total Fat () 12.5" (OCR-mangled unit tolerated) |
| saturated_fat_g | — | 6.2 | printed "-Saturated Fat() (n) 6.2" |
| sodium_mg | — | 1000.0 | printed "Sodium (mg) 1000.0" |
| salt_g | — | **empty** | the panel prints **no** salt line — not invented |
| salt_g_estimated | — | 2.5 | Na×2.5/1000 estimate, own field, `salt_is_estimated=true` |
| fiber_g | — | **empty** | panel prints no fibre line — not invented |

Coverage 0/10 → **8/10**, `extraction_status: success`, grading and ML now run on real
values. Sanity guards held (sat 6.2 ≤ fat 12.5, sugars 1.81 ≤ carbs 59.6, all ≤ 100 g).
The project's other "unreadable" fixture (`3245550078964_nutrition.jpg`, a garbled
multilingual table) moved 0/10 → 1/10 (its salt row is genuinely printed) with every
other field still null.

### 8.5 Live HTTP server run (real Flask over the network)

Script: `live_server_repro.py` (starts `main.py` on port 5077 with server output
logged to a file — see §5.3 for why an undrained stdout *pipe* faked a wedge — posts
the real files, records status + wall time + full response body, captures the server
log tail).

**Final validation run — all fixes in place, 7/7 requests succeeded:**

| # | Request | HTTP | Seconds | Result body (key fields) |
|---|---------|------|---------|--------------------------|
| 1 | **phone photo 1832×4080 (previously failed upload)** | 200 | **85.90** (OCR 84.13, 1 pass) | `Analysis completed.` · nutrition `8/10` `success` · `energy_kcal 384.0`, `saturated_fat_g 6.2`, `salt_is_estimated: true` · grading `completed` **grade D**, 8 fields · ML advisory warnings only |
| 2 | small real label | 200 | 47.11 (1 pass) | `9/10`, grade D, completed |
| 3 | small real label repeat | 200 | 55.71 (1 pass) | `9/10`, grade D — identical body (deterministic) |
| 4 | junk bytes as `.jpg` | 400 | **0.18** | `The file could not be read as an image.` |
| 5 | `.heic` upload | 400 | **0.01** | `Unsupported file type. Use JPG, JPEG, PNG, or WEBP. If your phone saves HEIC photos, export/share them as JPEG first…` |
| 6 | empty file | 400 | **0.01** | `The uploaded file is empty.` |
| 7 | 11 MB payload | 413 | **0.03** | `Image is too large. Maximum size is 10 MB.` |

The previously-failing user photo now analyses end to end over real HTTP in **~86 s**
(well inside the 240 s client timeout) and produces a full honest result — real
printed values, rule grade, ML advisory — instead of the old `insufficient_data` +
generic failure. Validation-only rejections answer in ≤ 0.2 s and never touch OCR.
The earlier "hang" at request 3+ reproduced only while the harness piped the server's
stdout without draining it (§5.3); with file-logged output the same sequence is 7/7
across repeated runs.

## 9. Test results

- **Full backend suite `pytest -q`: 82 passed, 0 failed** (final run with the adopted
  OCR configuration `prod_v1200` and the status-endpoint tests: 575 s; earlier runs
  of the same suite took 428–597 s — wall time tracks machine load because the suite
  includes the real-OCR end-to-end tests).
- **`tests/test_image_upload_regression.py` (new): 23/23 passed** — success schema +
  timings, OCR-failure honesty, insufficient-nutrition message, 4xx validation
  messages, OCR budget (unit + response), stacked %GDA extraction on the real phone
  text with no-invention guards, same-line non-regression, API end-to-end with the
  stacked text, repeated-upload determinism, **OCR worker serialization + watchdog
  fail-fast**, plus the 5 **`GET /api/analyze-image/status` tests** (mid-flight stage,
  terminal states, unknown request id, worker-state enrichment — §12.6). OCR stubbed
  except where the worker tests exercise the queue plumbing.
- **`tests/frontend_fetch_test.js` (new): 33/33 passed** — includes the plain-string
  abort-rejection regression (the exact field bug from `app.js:264`) and the
  progress-stage polling checks.
- **`tests/frontend_render_test.js`: 196/196 passed** (rewritten for the results-page
  redesign — see `reports/results_page_redesign_report.md`).
- One existing test needed an evidence-based update:
  `test_e2e_06_missing_nutrition_no_invented_values` — its fixture image turned out to
  contain a genuinely printed, now-readable salt row (§5.2/§8.4); the test still pins
  no-invention (all other fields null, ML refuses at 1 field).

## 10. How to reproduce

```powershell
cd F:\FoodLabelAnalysisProject

# Backend suites (PaddleOCR engine init runs once per session: ~10-100 s)
.\venv\Scripts\python.exe -m pytest tests\test_image_upload_regression.py -q
.\venv\Scripts\python.exe -m pytest -q

# Frontend suites
node tests\frontend_fetch_test.js
node tests\frontend_render_test.js

# Live HTTP run used for §8.5 (real server on port 5077; server output logged
# to file — an undrained stdout pipe would fake a "hang", see §5.3; phone photo
# first, then small label twice, then the validation-failure scenarios)
.\venv\Scripts\python.exe -u "C:\Users\jeeva\AppData\Local\Temp\opencode\live_server_repro.py"

# Tunables (seconds)
$env:OCR_TIME_BUDGET_S = "90"    # default: stop launching EXTRA OCR passes
$env:OCR_PASS_TIMEOUT_S = "300"  # default: fail one pass honestly instead of hanging

# Stage-level OCR benchmark (Section 12): per-stage timings + production-extractor
# quality for every record; configs listed with --list
.\venv\Scripts\python.exe -u reports\_ocr_stage_bench.py --images small,phone,maggie,ingredients --configs baseline,prod_v1200 --out reports\_ocr_stage_bench_results.json
```

## 11. Preserved contracts (checklist)

- `/api/analyze-image` response: every pre-existing field with the same type/meaning;
  `timings` is new and optional for clients.
- `/api/analyze`, `/health`, `/` unchanged.
- Rule-based grade remains the consumer-facing grade; ML stays advisory with
  confidence + warnings.
- Missing nutrition values remain `null` (JSON) / unknown — never invented.

## 12. Stage-level benchmarking, progress reporting, and final OCR configuration (2026-10-23)

### 12.1 Structured per-stage timings

Two complementary instruments (no estimated numbers anywhere):

1. **Route-level `timings`** (§6): decode / OCR / cleaning / ingredients / nutrition /
   grading / ML seconds in every response, plus per-pass OCR seconds from
   `extract_text`.
2. **Model-level stage timings** (`reports/_ocr_stage_bench.py`): the bench wraps the
   PaddleX pipeline's model attributes (`text_det_model`, `text_rec_model`,
   `textline_orientation_model`, `doc_ori_classify_model`, `doc_unwarping_model`) with
   timing proxies, so every record in `reports/_ocr_stage_bench_results.json` (50
   records) carries `stages_s` — real wall time per stage — alongside `predict_s`,
   `engine_init_s`, image/working sizes, and a **quality block computed by the
   project's own production code** (cleaner → nutrition extractor → feature
   extractor): `nutrition_coverage`, `nutrition_fields`, `avg_conf`, `regions`,
   `ingredient_status`, `allergens`, `e_numbers`.

### 12.2 Measured breakdown of remaining warm latency (CPU only)

Baseline (v6-medium det+rec, doc preprocessor + textline orientation on, no det cap),
single standard pass, warm engine:

| Image | predict (s) | Dominant stages (s) |
|---|---|---|
| small (400×191 → 573×1200) | 95.0 | det 44.9 · rec 35.6 · unwarp 6.1 · textline 7.1 · doc-ori 1.0 |
| phone (1832×4080 → 1600×718) | 165.8 | det ≈ 75 (RC1 at 1600 px) · rec ≈ 65 · textline ≈ 12 |
| maggie (500×500 → 600×600) | 126.2 | det 23.0 · rec 84.1 · textline 13.5 |
| ingredients (400×366 → 600×655) | 170.8 | det 21.0 · rec 138.6 |

Recognition on the medium models is the floor (30–139 s on 2 cores); detection
resolution and the aux stages are the reducible part. One-time engine init measured
**54.7 s cold-cache / ≈23 s warm-cache**, at module import only — never per request.

### 12.3 Ablation: which stages are actually needed for quality

All cells = single-pass wall seconds; quality = nutrition coverage from the
production extractor (baseline reference: small 9/10 · phone 8/10 · maggie 8/10).

| Configuration | small | phone | maggie | Quality (s/p/m) |
|---|---|---|---|---|
| Baseline (doc+textline+full-res det) | 95.0 | 165.8 | 126.2 | 9/10 · 8/10 · 8/10 |
| doc off, textline off | 83.3 | 140.2 | 80.6 | 9/10 · 8/10 · **5/10** |
| doc off, textline off, det cap 960 | 61.9 | 88.9 | 80.2 | 9/10 · 8/10 · 5/10 |
| doc off, textline off, det cap 1200 | 83.9 | 102.2 | 80.5 | 9/10 · 8/10 · 5/10 |
| doc on, textline on, det cap 960 (`prod_full`) | 73.9 | 109.6 | 100.3 | **8/10** · 8/10 · 8/10 |
| doc on, textline off, det cap 960 (`prod_doc`) | 59.4 | 89.2 | 90.2 | 8/10 · 8/10 · 8/10 |
| **doc on, textline on, det cap 1200 (`prod_v1200`)** | **78.7** | **115.9** | **106.0** | **9/10 · 8/10 · 8/10 ✓** |

Evidence-based conclusions:

- **Doc preprocessor (orientation + unwarping) is required for maggie**: removing it
  costs 3 nutrition fields (8/10 → 5/10 — fat, sugars, fibre lost) on the curved/
  rotated product shot, for only ~10–35 s.
- **Textline orientation is output-neutral** on small/phone/maggie (same coverage,
  same fields, same avg conf and chars with it on vs off — e.g. phone 8/10 conf
  0.9801 both ways) and buys robustness on rotated uploads: kept.
- **Det cap 960 + doc-on loses `small`'s sugars row** (9/10 → 8/10: unwarp + downscale
  interact); **cap 1200 leaves small/ingredients/maggie at their baseline det
  resolution** (identical conf 0.9919 / 0.9773 / 0.9847) while still trimming the
  1600 px phone photo.

### 12.4 Model experiments (all rejected except the adopted one)

| Config | init (s) | small | phone | maggie | ingredients | Quality verdict |
|---|---|---|---|---|---|---|
| v4mobile (v4 mobile det + rec) | 24.1 | 21.1 | 30.8 | 37.2 | 54.7 | **Rejected**: 8/10 · 6/10 · 4/10 (rec quality loss, conf 0.92–0.95) |
| v5mixed (v5 server det + v5 mobile rec) | 31.9 | 76.4 | 72.3 | 65.4 | — | **Rejected**: 8/10 · 7/10 · 5/10 |
| hybrid_fast (v4 mobile det + v6 medium rec, aux off) | 4.7 | 40.4 | 65.0 | 66.7 | — | 9/10 · 7/10 · 7/10 — **−1 field on phone and maggie** |
| hybrid_tl (+ textline orientation) | 6.6 | 48.2 | 76.6 | 76.7 | — | same −1 field; slower than hybrid_fast for no gain |
| hybrid_doc (mobile det + medium rec, doc on) | 5.1 | 46.2 | 72.8 | 72.5 | 109.8 | 8/10 · 7/10 · 8/10 — still −1 field on phone |
| **prod_v1200 (ADOPTED)** | 22.7 | 78.7 | 115.9 | 106.0 | 156.3 | **parity on all four fixtures** |

Adopted configuration **`prod_v1200`** — v6-medium det+rec, doc preprocessor on,
textline orientation on, det long-side cap 1200 px, `enable_mkldnn=False`,
persistent worker/watchdog/budget untouched:

| Image | Baseline → prod_v1200 | Δ | Quality |
|---|---|---|---|
| small | 95.0 s → 78.7 s | **−17 %** | 9/10, conf 0.9919 = baseline exactly |
| phone | 165.8 s → 115.9 s | **−30 %** | 8/10, same fields, conf 0.9800 ≥ 0.9749 |
| maggie | 126.2 s → 106.0 s | **−16 %** | 8/10, conf 0.9847 = baseline |
| ingredients | 170.8 s → 156.3 s | **−9 %** | section found, 1695 chars, conf 0.9773 = baseline |

The faster candidates (mobile det/rec) were **measured and rejected**: they cut
predict time 40–70 % but demonstrably lose nutrition fields on real fixtures, which
the brief forbids. On this 2C/4T CPU the quality-parity ceiling is ~1.1–1.4×; the
remaining cost is medium-model recognition itself.

Implemented in `src/ocr/ocr_engine.py`: constructor now
`PaddleOCR(lang='en', enable_mkldnn=False, use_doc_orientation_classify=True,
use_doc_unwarping=True, use_textline_orientation=True)` (paddleocr 3.7 rejects the
deprecated `use_angle_cls` alias alongside `use_textline_orientation` — mutually
exclusive), and `_predict_raw` passes
`text_det_limit_side_len=1200, text_det_limit_type='max'` per call — byte-identical
to the measured `prod_v1200` benchmark path. Route still calls
`extract_text(str(image_path))` only; API contract, rule grade, `ML_MODEL`, and model
artifacts untouched (no retraining).

### 12.5 CPU thread tuning — measured null result

`PADDLE_PDX_CPU_NUM_THREADS=2 / 4` vs default: small 57.4 / 55.3 s vs 56.5 s; phone
101.2 s vs 97.0 s — all within run-to-run noise (±5 %), quality identical. (An
earlier apparent 20 % win — 71.0 s — reproduced at 56.5 s on a clean rerun and was
concurrent-load contamination, not the thread setting.) No environment change
adopted.

### 12.6 Real progress stages (status endpoint + frontend)

- **Registry:** `app/routes/analysis_routes.py` records each request's stage
  (`queued` → `reading_label` → … → `done`/`failed`), human label, timestamps and a
  short history, keyed by a `request_id` the client sends with the upload.
- **`GET /api/analyze-image/status?request_id=…`** returns the current stage/label
  plus **real OCR worker state** from `ocr_status()` (queue depth, busy flag,
  active-pass clock, wedge flag) — never fabricated progress.
- **Frontend:** polls the endpoint while the request is in flight, shows the live
  stage text under the button, always stops loading in `finally`, keeps the 240 s
  configurable timeout (message says the server may still be working), and blocks
  duplicate submissions. Polling is explicitly best-effort (keeps the last known
  stage on any failure; never affects the analysis).
- **Live evidence (2026-10-23):** a real 67.8 s analysis recorded the terminal
  history `received (0.0 s) → reading_label (0.18 s) → extracting (66.4 s) →
  grading (66.42 s) → done (67.5 s)` via the status endpoint, and the live client
  observed the stage text change mid-flight; status requests return 200 but can
  exceed a 3 s client timeout while Paddle saturates the CPU (tolerated by
  design). Repro/details: `reports/_live_results_render_check.py` and
  `reports/_live_results_check.json`.
- **Tests:** 5 status-endpoint tests in `tests/test_image_upload_regression.py`
  (mid-flight stage, terminal states, unknown request, worker-state enrichment) and
  frontend fetch-test checks for stage polling.

### 12.7 How to reproduce the benchmark

```powershell
cd F:\FoodLabelAnalysisProject
# list available configs
.\venv\Scripts\python.exe reports\_ocr_stage_bench.py --list
# the adopted config vs baseline on the four fixtures
.\venv\Scripts\python.exe -u reports\_ocr_stage_bench.py --images small,phone,maggie,ingredients --configs baseline,prod_v1200 --out reports\_ocr_stage_bench_results.json
```

---

## 13. Limitations & remaining work

- **Real-device testing is pending.** No *new* phone photo was available during this
  work; fixes were validated with the project's real dataset images, the user's
  previously uploaded 1832×4080 photo (from `app/uploads/` — OCR'd, captured, and
  extraction-verified in §5.2/§8.4), and synthetic *timing* fixtures. A fresh photo
  from the user's phone (browser → Flask) should confirm the end-to-end experience.
- The 240 s frontend timeout is sized above every measured server time on this machine
  (worst observed: 156.7 s user request, 225.5 s truncated-JPEG single pass,
  572.9 s pre-budget blank worst case → bounded to ≈116 s by `OCR_TIME_BUDGET_S`). On
  substantially slower hardware the budget, not the client, is the binding limit.
- Synthetic sharp-12MP fixture proves **timing**, not OCR accuracy on glossy/glare
  label photos.
- HEIC uploads are still rejected by extension (now with a clearer message); JPEG
  export from the phone is required.
- `enable_mkldnn=False` is **required on this stack** — tested: `enable_mkldnn=True`
  crashes Paddle at initialization with a oneDNN PIR attribute error
  (Section 5). CPU inference therefore has no further easy speedup here; a lighter
  OCR model **was tested** (Section 12.4): mobile det/rec variants cut predict time
  40–70 % but measurably lose nutrition fields on real fixtures (v4mobile maggie
  4/10, hybrid phone 7/10), so they were rejected under the no-quality-loss
  requirement. The adopted config (`prod_v1200`, Section 12.4) is the measured
  quality-parity ceiling on this machine.
- **Live-run harness lesson (now fixed in the harness, documented for ops).** The
  apparent whole-process wedge seen in early live validations (§5.3) was an artifact
  of piping the server's stdout into an undrained buffer — logging blocked once the
  pipe filled. Real deployments must keep the console/log consumer draining. As
  defense-in-depth the OCR worker thread + `OCR_PASS_TIMEOUT_S` watchdog (default
  300 s) remain: any future single-pass stall fails that request honestly instead of
  waiting unboundedly, and the 4-minute client timeout remains the outer containment.
- The stacked-panel fallback reads the **first** value after each label (the per-100 g
  column on dual-column %GDA panels, consistent with the extractor's documented
  "first value wins" behaviour). It does not attempt to disambiguate panels whose
  unit appears *after* several wrapped multilingual value lines (e.g. the garbled
  `3245550078964` table) — pairable there only when the unit token sits next to the
  name, to avoid misattribution.
- `app/uploads/` accumulates saved uploads (~31 files so far); no cleanup policy exists
  (disk usage observation only; deleting user uploads was out of scope).
