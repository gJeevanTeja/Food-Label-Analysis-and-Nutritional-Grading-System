"""
Regression tests for /api/analyze-image upload handling (debug follow-up).

Fast tests: PaddleOCR is stubbed (monkeypatched) so no real OCR runs; the
real Flask route, validation, extraction, grading and ML code paths execute.
Covers the outcomes the frontend must handle:
  - successful analysis (schema + additive timings)
  - OCR engine failure -> honest insufficient result, never a fake grade
  - readable text without nutrition values -> clear insufficient result
  - invalid / unsupported / oversized / empty uploads -> 4xx JSON messages
  - repeated uploads -> deterministic, no cross-request contamination
  - no stack traces ever reach the client

Run:  python -m pytest tests/test_image_upload_regression.py -v
"""

import io
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
import app.routes.analysis_routes as routes  # noqa: E402

REAL_IMAGE = ROOT / "data" / "raw" / "food_labels" / "3229820100234_nutrition.jpg"

# Realistic OCR text with a full nutrition table (matches the extractor's
# multilingual patterns) — this is STUB output, not a claim about OCR quality.
NUTRITION_OCR_TEXT = """\
Nutrition Facts
Per 100 g
Energy 1800 kJ / 430 kcal
Fat 12 g
of which saturates 3.5 g
Carbohydrate 70 g
of which sugars 15 g
Fibre 5 g
Protein 8 g
Salt 0.9 g
Ingredients: Sugar, Wheat Flour, Cocoa Butter, Milk Powder, Salt, Soy Lecithin.
Allergens: Contains milk, soy and wheat.
"""

NO_NUTRITION_OCR_TEXT = """\
Best before end: see lid
Store in a cool dry place
Manufactured by Example Foods Ltd
"""


def _stub_ocr(text, error=None, conf=0.92, regions=12):
    return {
        "text": text,
        "confidence": conf,
        "regions": [],
        "preprocessing_method": "standard",
        "num_regions": regions,
        "error": error,
        "passes_run": 1,
        "timings": {"passes_s": {"standard": 0.01}, "ocr_total_s": 0.01},
        "image_size": [191, 400],
        "working_size": [573, 1200],
    }


@pytest.fixture(scope="session")
def app():
    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture(scope="session")
def client(app):
    return app.test_client()


def post_image(client, payload=None, filename="label.jpg"):
    if payload is None:
        payload = REAL_IMAGE.read_bytes()
    return client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(payload), filename)},
        content_type="multipart/form-data",
    )


def post_stubbed(client, monkeypatch, text, error=None):
    monkeypatch.setattr(
        routes, "extract_text",
        lambda path, apply_thresh=False: _stub_ocr(text, error),
    )
    return post_image(client)


# ---------------------------------------------------------------------------
# 1. Successful analysis: full schema + additive stage timings
# ---------------------------------------------------------------------------
def test_success_response_schema_and_timings(client, monkeypatch):
    response = post_stubbed(client, monkeypatch, NUTRITION_OCR_TEXT)

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["status"] == "success"
    assert data["message"] == "Analysis completed."

    # STEP-13 sections preserved
    for key in ("product", "ocr", "ingredients", "nutrition", "grading",
                "prediction", "comparison", "warnings"):
        assert key in data, f"missing section: {key}"

    # Grading completed with a real grade (not insufficient)
    assert data["grading"]["status"] == "completed"
    assert data["grading"]["grade"] in ("A", "B", "C", "D", "F")

    # ML prediction completed
    assert data["prediction"]["status"] == "completed"
    assert data["prediction"]["grade"] in ("A", "B", "C", "D", "F")

    # Nutrition values actually extracted from the stubbed OCR text
    assert data["nutrition"]["energy_kcal"] == pytest.approx(430.0)
    assert data["nutrition"]["fat_g"] == pytest.approx(12.0)
    assert data["nutrition"]["salt_g"] == pytest.approx(0.9)
    assert data["nutrition"]["extraction_status"] in ("success", "partial")

    # Additive timings block: every stage present and numeric
    timings = data["timings"]
    for key in ("decode_check_s", "ocr_s", "cleaning_s", "ingredients_s",
                "nutrition_s", "grading_s", "ml_s", "total_pipeline_s"):
        assert isinstance(timings[key], (int, float)), f"timing {key} missing"
    assert timings["ocr_passes"] == 1
    assert "standard" in timings["ocr_passes_s"]


# ---------------------------------------------------------------------------
# 2. OCR engine failure -> honest result, no invented grade
# ---------------------------------------------------------------------------
def test_ocr_failure_never_invents_a_grade(client, monkeypatch):
    response = post_stubbed(client, monkeypatch, "", error="No text detected in image.")

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True                     # pipeline completed
    assert data["ocr"]["status"] == "error"
    assert any(w.startswith("OCR problem:") for w in data["warnings"])

    # No nutrition was read: everything stays unknown, no grade is awarded
    assert data["nutrition"]["extraction_status"] == "empty"
    assert all(data["nutrition"].get(k) is None for k in (
        "energy_kcal", "energy_kj", "fat_g", "saturated_fat_g",
        "carbohydrates_g", "sugars_g", "fiber_g", "protein_g",
        "salt_g", "sodium_mg"))
    assert data["grading"]["status"] == "insufficient_data"
    assert data["grading"]["grade"] is None
    assert data["grading"]["score"] is None
    assert data["prediction"]["status"] == "insufficient_data"
    assert data["prediction"]["grade"] is None
    assert data["prediction"]["probabilities"] == {}
    assert any("nutrition" in w.lower() for w in data["warnings"])


# ---------------------------------------------------------------------------
# 3. Readable text but no nutrition values -> clear insufficient result
# ---------------------------------------------------------------------------
def test_text_without_nutrition_is_insufficient(client, monkeypatch):
    response = post_stubbed(client, monkeypatch, NO_NUTRITION_OCR_TEXT)

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["ocr"]["status"] == "success"           # OCR itself worked
    assert data["nutrition"]["extraction_status"] == "empty"
    assert data["grading"]["status"] == "insufficient_data"
    assert data["grading"]["grade"] is None
    assert any("nutrition information was not detected" in w.lower()
               for w in data["warnings"])


# ---------------------------------------------------------------------------
# 4. Validation failures: friendly JSON messages, never a stack trace
# ---------------------------------------------------------------------------
def test_invalid_image_bytes_rejected(client):
    response = post_image(client, payload=b"definitely not an image" * 50,
                          filename="fake.jpg")
    assert response.status_code == 400
    body = response.get_json()
    assert body["success"] is False
    assert body["message"]                             # a human message exists
    text = response.get_data(as_text=True)
    assert "Traceback" not in text


def test_heic_extension_rejected_with_phone_hint(client):
    response = post_image(client, payload=b"xx" * 100, filename="photo.heic")
    assert response.status_code == 400
    body = response.get_json()
    assert "JPG" in body["message"]
    assert "HEIC" in body["message"]                   # actionable phone hint


def test_empty_file_rejected(client):
    response = post_image(client, payload=b"", filename="empty.jpg")
    assert response.status_code == 400
    assert "empty" in response.get_json()["message"].lower()


def test_oversized_upload_has_json_message(client):
    blob = b"\xff\xd8\xff\xe0" + b"\x00" * (11 * 1024 * 1024)
    response = post_image(client, payload=blob, filename="huge.jpg")
    assert response.status_code == 413
    body = response.get_json()
    assert body["success"] is False
    assert "10 MB" in body["message"]


def test_missing_file_field_has_json_message(client):
    response = client.post("/api/analyze-image", data={},
                           content_type="multipart/form-data")
    assert response.status_code == 400
    assert "image" in response.get_json()["message"].lower()


# ---------------------------------------------------------------------------
# 6. OCR time budget: extra passes are skipped once the budget is spent
# ---------------------------------------------------------------------------
def test_engine_budget_zero_skips_extra_passes(monkeypatch):
    """OCR_TIME_BUDGET_S=0 -> exactly one pass, honestly flagged."""
    import src.ocr.ocr_engine as oe

    calls = {"n": 0}

    def fake_ocr(_img):
        calls["n"] += 1
        return [], [], []          # empty result is "weak" -> would add passes

    monkeypatch.setattr(oe, "_run_ocr_on_image", fake_ocr)
    monkeypatch.setenv("OCR_TIME_BUDGET_S", "0")

    result = oe.extract_text(str(REAL_IMAGE))
    assert calls["n"] == 1, "budget 0 must not launch extra OCR passes"
    assert result["passes_run"] == 1
    assert result["timings"]["budget_reached"] is True


def test_engine_weak_result_runs_all_candidates_within_budget(monkeypatch):
    """Default budget: weak results still try every candidate (unchanged)."""
    import src.ocr.ocr_engine as oe

    calls = {"n": 0}

    def fake_ocr(_img):
        calls["n"] += 1
        return [], [], []

    monkeypatch.setattr(oe, "_run_ocr_on_image", fake_ocr)
    monkeypatch.delenv("OCR_TIME_BUDGET_S", raising=False)

    result = oe.extract_text(str(REAL_IMAGE))
    assert calls["n"] == 4, "standard + 3 candidates expected within budget"
    assert result["passes_run"] == 4
    # Every candidate must actually run (guards against silent pass skips —
    # a zero-arg lambda once made the threshold candidate die unnoticed)
    assert set(result["timings"]["passes_s"]) == {
        "standard", "standard+threshold", "original", "standard+sharpen",
    }
    assert result["timings"]["budget_reached"] is False


def test_ocr_budget_warning_surfaced_in_response(client, monkeypatch):
    def stub(path, apply_thresh=False):
        record = _stub_ocr(NUTRITION_OCR_TEXT)
        record["timings"] = {
            "passes_s": {"standard": 95.0},
            "ocr_total_s": 95.0,
            "elapsed_s": 95.5,
            "budget_s": 90.0,
            "budget_reached": True,
        }
        return record

    monkeypatch.setattr(routes, "extract_text", stub)
    response = post_image(client)
    assert response.status_code == 200
    data = response.get_json()
    assert data["timings"]["ocr_budget_reached"] is True
    assert any("OCR time limit reached" in w for w in data["warnings"])
    # The budget note must not hide the analysis result itself
    assert data["grading"]["status"] == "completed"


# ---------------------------------------------------------------------------
# 5. Repeated uploads: deterministic, no cross-request contamination
# ---------------------------------------------------------------------------
def test_repeated_uploads_are_deterministic(client, monkeypatch):
    first = post_stubbed(client, monkeypatch, NUTRITION_OCR_TEXT)
    second = post_stubbed(client, monkeypatch, NUTRITION_OCR_TEXT)

    a, b = first.get_json(), second.get_json()
    assert first.status_code == second.status_code == 200
    assert a["nutrition"]["energy_kcal"] == b["nutrition"]["energy_kcal"]
    assert a["grading"]["grade"] == b["grading"]["grade"]
    assert a["prediction"]["grade"] == b["prediction"]["grade"]

    # An insufficient upload followed by a good one must not carry state over
    third = post_stubbed(client, monkeypatch, NO_NUTRITION_OCR_TEXT).get_json()
    fourth = post_stubbed(client, monkeypatch, NUTRITION_OCR_TEXT).get_json()
    assert third["grading"]["status"] == "insufficient_data"
    assert fourth["grading"]["status"] == "completed"


# ---------------------------------------------------------------------------
# 7. Stacked %GDA panel layout (the real failed phone upload, fixed)
# ---------------------------------------------------------------------------
# Captured from the user's actual failed upload: a phone photo of a %GDA
# panel whose values sit on their own lines without units. Extracting this
# text returned 0/10 fields before the stacked-panel fallback existed.
STACKED_GDA_OCR_TEXT = (
    "NUTRITION\nPer\nPer serve\n%GDA#\nINFORMATION\n100g\n(70 g)\n"
    "Per serve\nEnergy (kcal)\n384\n269\n13%\nProtein (g)\n8.2\n5.7\n11%\n"
    "Carbohydrate (g)\n59.6\n41.7\n16%\n-Total Sugars (g)\n1.81\n1.3\n1%\n"
    "-Adaed Sugars (g)\n1.1\n0.8\n-\nTotal Fat ()\n12.5\n8.8\n13%\n"
    "-Saturated Fat() (n)\n6.2\n5.8\n29%\n-Trans Fat (g) (nt more than)\n"
    "0.13\n0.10\n-\nSodium (mg)\n1000.0\n700.0\n29%\n%RDA\nper serve\n"
    "\"Iron (mg)\n6.90\n4.83\n16%"
)


def test_stacked_gda_panel_extracts_real_printed_values():
    from src.analysis.nutrition_extractor import extract_nutrition
    from src.text_processing.clean_ocr_text import clean_text

    result = extract_nutrition(clean_text(STACKED_GDA_OCR_TEXT))

    # Every value below is printed on the label; none is invented.
    assert result["energy_kcal"] == "384.0"
    assert result["protein_g"] == "8.2"
    assert result["carbohydrates_g"] == "59.6"
    assert result["sugars_g"] == "1.81"
    assert result["fat_g"] == "12.5"
    assert result["saturated_fat_g"] == "6.2"
    assert result["sodium_mg"] == "1000.0"
    # kJ derived from the extracted kcal by the documented conversion
    assert result["energy_kj"] == "1606.66"
    # The panel prints no salt or fibre line -> those stay missing, and the
    # sodium-based salt figure stays in its own ESTIMATED field only.
    assert result["salt_g"] == ""
    assert result["fiber_g"] == ""
    assert result["salt_g_estimated"] == "2.5"
    assert result["extraction_coverage"] == "8/10"
    assert result["extraction_status"] == "success"


def test_stacked_fallback_never_invents_values():
    from src.analysis.nutrition_extractor import extract_nutrition

    # Ingredient-sentence mentions of nutrients (no unit next to the name)
    # must never become panel values.
    ingredients_only = extract_nutrition(
        "Ingredients: sugar, wheat flour. Protein from cereals. "
        "Made in a factory handling milk. Net weight 500 g pack."
    )
    assert ingredients_only["protein_g"] == ""
    assert ingredients_only["sugars_g"] == ""

    # A printed DIFFERENT unit is honored, not reinterpreted ("(g)" on a
    # sodium row means grams -> stacked mg path declines; same-line pass
    # has its own conversion and may still read it, which is fine).
    wrong_unit = extract_nutrition("Sodium (g) 1.5 per portion")
    # The same-line pattern needs a unit after the number -> misses; the
    # stacked fallback must not treat a "(g)" label line as milligrams.
    assert wrong_unit["sodium_mg"] == ""

    # A dash where the value belongs must not slide into the NEXT column.
    dash_row = extract_nutrition("Total fat (g) - 13%\nProtein (g) 8.2")
    assert dash_row["fat_g"] == ""

    # Numeric parens ("(15)") are not unit tokens.
    numeric_paren = extract_nutrition("Total fat (15) 4.5")
    assert numeric_paren["fat_g"] == ""


def test_same_line_layout_unchanged_by_stacked_fallback():
    """Same-line labels (FR/EN tables) extract exactly as before."""
    from src.analysis.nutrition_extractor import extract_nutrition
    from src.text_processing.clean_ocr_text import clean_text

    text = """\
Valeur energetique 1996 kj / 476 kcal
Matieres grasses 19 g
dont acides gras saturés 6.3 g
Glucides 66 g
dont sucres 27 g
Fibres alimentaires 5.2 g
Proteines 7.6 g
Sel 0.49 g
"""
    result = extract_nutrition(clean_text(text))
    assert result["energy_kcal"] == "476.0"
    assert result["fat_g"] == "19.0"
    assert result["saturated_fat_g"] == "6.3"
    assert result["carbohydrates_g"] == "66.0"
    assert result["sugars_g"] == "27.0"
    assert result["fiber_g"] == "5.2"
    assert result["protein_g"] == "7.6"
    assert result["salt_g"] == "0.49"
    assert result["sodium_mg"] == ""   # no sodium line -> stays missing


def test_api_end_to_end_with_stacked_panel_text(client, monkeypatch):
    """The previously failing phone-photo text now analyses end to end."""
    response = post_stubbed(client, monkeypatch, STACKED_GDA_OCR_TEXT)
    assert response.status_code == 200
    data = response.get_json()

    assert data["success"] is True
    assert data["nutrition"]["extraction_coverage"] == "8/10"
    assert data["nutrition"]["energy_kcal"] == 384.0
    assert data["nutrition"]["saturated_fat_g"] == 6.2
    assert data["nutrition"]["salt_is_estimated"] is True
    assert data["grading"]["status"] == "completed"
    assert data["grading"]["fields_available"] >= 6
    # The old failure ("Nutrition information was not detected") must be gone
    assert not any(
        "Nutrition information was not detected" in w for w in data["warnings"]
    )
    # No invented values for lines the panel does not print
    assert data["nutrition"]["fiber_g"] is None


# ---------------------------------------------------------------------------
# 8. Persistent OCR worker: one paddle thread for the process lifetime,
#    plus honest fail-fast when a pass stalls (live-server hang containment)
# ---------------------------------------------------------------------------
def test_ocr_worker_serialises_concurrent_passes(monkeypatch):
    import src.ocr.ocr_engine as oe

    active = {"now": 0, "max": 0}

    def fake_predict(_image):
        active["now"] += 1
        active["max"] = max(active["max"], active["now"])
        time.sleep(0.05)
        active["now"] -= 1
        return [{"rec_texts": ["ok"], "rec_scores": [0.99], "dt_polys": []}]

    monkeypatch.setattr(oe, "_predict_raw", fake_predict)
    monkeypatch.setattr(oe, "_OCR_WEDGED", False)  # also restores original

    results = [None, None]

    def call(i):
        results[i] = oe._run_ocr_on_image(object())

    threads = [threading.Thread(target=call, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert results[0] and results[1]
    assert results[0][0] == ["ok"]
    assert active["max"] == 1, "paddle calls must never overlap"


def test_ocr_watchdog_fails_fast_instead_of_hanging(monkeypatch):
    import src.ocr.ocr_engine as oe

    blocked = threading.Event()   # released at the end so the worker recovers

    def stuck_predict(_image):
        blocked.wait(10)
        return [{"rec_texts": ["late"], "rec_scores": [0.9], "dt_polys": []}]

    monkeypatch.setattr(oe, "_predict_raw", stuck_predict)
    monkeypatch.setattr(oe, "_ocr_pass_timeout", lambda: 0.3)
    monkeypatch.setattr(oe, "_OCR_WEDGED", False)
    monkeypatch.setattr(oe, "_OCR_WEDGED_REASON", "")

    try:
        # 1. A stalled pass raises promptly instead of blocking forever
        t0 = time.perf_counter()
        with pytest.raises((TimeoutError, RuntimeError)):
            oe._run_ocr_on_image(object())
        assert time.perf_counter() - t0 < 5, "watchdog must fire quickly"
        assert oe._OCR_WEDGED is True

        # 2. Subsequent requests fail fast with an actionable message
        with pytest.raises(RuntimeError, match="restart the server"):
            oe._run_ocr_on_image(object())
    finally:
        blocked.set()   # let the worker finish its stuck job

    # The worker thread itself must survive a stalled job
    time.sleep(0.3)
    assert oe._OCR_WORKER is not None and oe._OCR_WORKER.is_alive()


# ---------------------------------------------------------------------------
# Progress status endpoint: real stages, no simulated percentages
# ---------------------------------------------------------------------------
def _post_image_with_id(client, request_id, payload=None, filename="label.jpg"):
    if payload is None:
        payload = REAL_IMAGE.read_bytes()
    return client.post(
        "/api/analyze-image",
        data={
            "image": (io.BytesIO(payload), filename),
            "request_id": request_id,
        },
        content_type="multipart/form-data",
    )


def test_status_endpoint_rejects_missing_invalid_and_unknown_ids(client):
    # Missing request_id
    r = client.get("/api/analyze-image/status")
    assert r.status_code == 400
    assert r.get_json()["success"] is False

    # Too short (regex requires >= 8 chars)
    r = client.get("/api/analyze-image/status?request_id=short")
    assert r.status_code == 400

    # Illegal characters
    r = client.get("/api/analyze-image/status?request_id=bad!chars%20xx")
    assert r.status_code == 400

    # Well-formed but never seen -> 404 (client keeps last known stage)
    r = client.get("/api/analyze-image/status?request_id=deadbeefdeadbeef")
    assert r.status_code == 404
    body = r.get_json()
    assert body["success"] is False
    assert body["status"] == "not_found"


def test_progress_reaches_done_with_ordered_stages(client, monkeypatch):
    monkeypatch.setattr(
        routes, "extract_text",
        lambda path, apply_thresh=False: _stub_ocr(NUTRITION_OCR_TEXT),
    )
    rid = "reqdone0000000001"
    response = _post_image_with_id(client, rid)
    assert response.status_code == 200
    assert response.get_json()["success"] is True

    r = client.get("/api/analyze-image/status",
                   query_string={"request_id": rid})
    assert r.status_code == 200
    data = r.get_json()
    assert data["success"] is True
    assert data["request_id"] == rid
    assert data["stage"] == "done"
    assert data["label"] == "Finishing up"

    # Every real stage the pipeline enters is present, in pipeline order
    history = [s["stage"] for s in data["history"]]
    for expected in ("received", "reading_label", "extracting", "grading",
                     "done"):
        assert expected in history, f"missing stage {expected} in {history}"
    indexes = [history.index(s) for s in
               ("received", "reading_label", "extracting", "grading", "done")]
    assert indexes == sorted(indexes), f"stages out of order: {history}"

    # Each history entry carries real clock data (epoch + elapsed seconds)
    for entry in data["history"]:
        assert entry["at"] > 0
        assert entry["seconds"] >= 0


def test_progress_surfaces_error_stage_on_ocr_failure(client, monkeypatch):
    def boom(_path, apply_thresh=False):
        raise RuntimeError("OCR engine wedged; restart the server")

    monkeypatch.setattr(routes, "extract_text", boom)
    rid = "reqfail0000000001"
    response = _post_image_with_id(client, rid)
    assert response.status_code == 500
    assert response.get_json()["success"] is False

    r = client.get("/api/analyze-image/status",
                   query_string={"request_id": rid})
    assert r.status_code == 200
    status = r.get_json()
    assert status["stage"] == "error"
    assert status["label"] == "Analysis stopped"


def test_mid_flight_status_reports_reading_label_with_ocr_state(app, client,
                                                                monkeypatch):
    release = threading.Event()
    entered = threading.Event()

    def slow_ocr(_path, apply_thresh=False):
        entered.set()
        release.wait(10)
        return _stub_ocr(NUTRITION_OCR_TEXT)

    monkeypatch.setattr(routes, "extract_text", slow_ocr)
    # Simulate a busy OCR worker so the enrichment path is exercised with
    # real worker state (queue depth / active-pass clock).
    monkeypatch.setattr(routes, "ocr_status", lambda: {
        "queue_depth": 2, "busy": True, "active_s": 3.2,
        "wedged": False, "wedged_reason": "", "worker_alive": True,
    })

    rid = "reqmid00000000001"
    result = {}
    bg_client = app.test_client()   # separate client: test_client isn't
    #                                thread-safe, and werkzeug serves each
    #                                request on its own thread in production

    def upload():
        result["response"] = _post_image_with_id(bg_client, rid)

    t = threading.Thread(target=upload)
    t.start()
    try:
        assert entered.wait(10), "stubbed OCR never ran"
        r = client.get("/api/analyze-image/status",
                       query_string={"request_id": rid})
        assert r.status_code == 200
        data = r.get_json()
        assert data["stage"] == "reading_label"
        assert data["label"] == "Reading nutrition label"
        # Live OCR worker state is surfaced, not invented
        assert "OCR pass running" in data["detail"] or \
            "ahead" in data["detail"]
    finally:
        release.set()
        t.join(timeout=30)

    assert result["response"].status_code == 200

    final = client.get("/api/analyze-image/status",
                       query_string={"request_id": rid}).get_json()
    assert final["stage"] == "done"


def test_upload_without_request_id_still_works(client, monkeypatch):
    # request_id is optional: the pipeline must not require it
    monkeypatch.setattr(
        routes, "extract_text",
        lambda path, apply_thresh=False: _stub_ocr(NUTRITION_OCR_TEXT),
    )
    response = post_image(client)
    assert response.status_code == 200
    assert response.get_json()["success"] is True
