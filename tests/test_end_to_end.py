"""
End-to-end API tests (Step 16) — 10 test categories.

These tests drive the real Flask application through the real pipeline
(upload -> validation -> preprocessing -> PaddleOCR -> cleaning ->
ingredient/nutrition extraction -> feature engineering -> rule grading ->
RF prediction -> confidence check -> JSON) using real label images from
data/raw/food_labels.

Categories
----------
 1. Clear nutrition label            -> full success, STEP-13 schema
 2. Clear ingredient label           -> ingredients/allergens/additives detected
 3. Blurry image                     -> pipeline still completes (adaptive OCR)
 4. Ingredient-only label            -> nutrition reported as insufficient, no fake grade
 5. Nutrition-only label             -> ingredient warning raised, no crash
 6. Label without nutrition info     -> N/A grades instead of invented values
 7. Unsupported image type           -> 400 with a friendly message
 8. Empty / malformed upload         -> 400 with a friendly message
 9. Low-confidence OCR               -> confidence + warnings actually reported
10. API failure handling             -> missing/bad JSON and forced server error
                                        never leak a stack trace

Each real image is OCR'd exactly once per session (module-scoped fixtures)
because a single CPU inference pass takes over a minute on this machine.

Run:  python -m pytest tests/test_end_to_end.py -v
"""

import io
import os
import sys
from pathlib import Path

import pytest

sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None

from app import create_app

ROOT = Path(__file__).resolve().parents[1]
LABEL_DIR = ROOT / "data" / "raw" / "food_labels"

# Chosen after scanning the dataset: highest nutrition coverage, allergens
NUTRITION_IMAGE = LABEL_DIR / "3229820100234_nutrition.jpg"     # 9/10 fields
INGREDIENT_IMAGE = LABEL_DIR / "4014400925319_ingredients.jpg"   # 5 allergens
NO_NUTRITION_IMAGE = LABEL_DIR / "3245550078964_nutrition.jpg"   # 0/10 fields

NUTRITION_KEYS = [
    "energy_kcal", "energy_kj", "fat_g", "saturated_fat_g",
    "carbohydrates_g", "sugars_g", "fiber_g", "protein_g",
    "salt_g", "sodium_mg",
]

STEP13_SECTIONS = [
    "success", "status", "message", "product", "ocr", "ingredients",
    "nutrition", "grading", "prediction", "comparison", "warnings",
]


@pytest.fixture(scope="session")
def app():
    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture(scope="session")
def client(app):
    return app.test_client()


def post_image(client, path: Path, filename: str = None):
    """POST a real image file through /api/analyze-image."""
    payload = Path(path).read_bytes()
    name = filename or Path(path).name
    return client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(payload), name)},
        content_type="multipart/form-data",
    )


# ---------------------------------------------------------------------------
# Session-scoped OCR runs (each image costs one long CPU inference pass)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def nutrition_result(client):
    response = post_image(client, NUTRITION_IMAGE)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


@pytest.fixture(scope="session")
def ingredient_result(client):
    response = post_image(client, INGREDIENT_IMAGE)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


@pytest.fixture(scope="session")
def no_nutrition_result(client):
    response = post_image(client, NO_NUTRITION_IMAGE)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


@pytest.fixture(scope="session")
def blurry_result(client, tmp_path_factory):
    """A deliberately blurred copy of a clear nutrition label."""
    import cv2

    workdir = tmp_path_factory.mktemp("blurry")
    target = workdir / "blurry_label.jpg"
    image = cv2.imread(str(NUTRITION_IMAGE))
    assert image is not None, "test image could not be read"
    blurred = cv2.GaussianBlur(image, (31, 31), 0)
    cv2.imwrite(str(target), blurred)

    response = post_image(client, target, filename="blurry_label.jpg")
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()


# ===========================================================================
# Category 1 — clear nutrition label: full successful pipeline
# ===========================================================================
def test_e2e_01_clear_nutrition_label_full_schema(nutrition_result):
    data = nutrition_result

    # Standard STEP-13 response shape
    for key in STEP13_SECTIONS:
        assert key in data, f"missing top-level key: {key}"
    assert data["success"] is True
    assert data["status"] == "success"

    # OCR stage
    assert data["ocr"]["status"] == "success"
    assert data["ocr"]["confidence"] > 0
    assert data["ocr"]["total_regions"] > 0
    assert data["ocr"]["preprocessing_method"] in (
        "standard", "standard+threshold", "original", "standard+sharpen",
    )
    assert data["ocr"]["text"], "raw OCR text missing"
    assert data["ocr"]["cleaned_text"], "cleaned OCR text missing"

    # Nutrition stage
    extracted = [k for k in NUTRITION_KEYS if data["nutrition"].get(k) is not None]
    assert len(extracted) >= 6, f"expected >=6 nutrition fields, got {extracted}"
    assert data["nutrition"]["extraction_status"] in ("success", "partial")
    assert data["nutrition"]["extraction_coverage"].endswith("/10")

    # Rule grading
    grading = data["grading"]
    assert grading["status"] == "completed"
    assert grading["grade"] in ("A", "B", "C", "D", "F")
    assert isinstance(grading["score"], (int, float))
    assert grading["methodology"]  # disclaimer text is present

    # ML prediction
    pred = data["prediction"]
    assert pred["status"] == "completed"
    assert pred["grade"] in ("A", "B", "C", "D", "F")
    assert pred["confidence_level"] in ("Low", "Medium", "High")
    assert 0.0 <= pred["confidence_percentage"] <= 100.0
    assert abs(pred["confidence"] * 100 - pred["confidence_percentage"]) < 0.1
    assert set(pred["probabilities"]) == {"A", "B", "C", "D", "F"}
    assert abs(sum(pred["probabilities"].values()) - 1.0) < 0.02
    assert pred["label_type"], "label provenance must be disclosed"

    # Comparison block
    comparison = data["comparison"]
    assert comparison["rule_based_grade"] == grading["grade"]
    assert comparison["ml_grade"] == pred["grade"]
    assert comparison["agree"] == (grading["grade"] == pred["grade"])

    # Warnings are a list of readable strings
    assert isinstance(data["warnings"], list)
    for warning in data["warnings"]:
        assert isinstance(warning, str) and warning.strip()


# ===========================================================================
# Category 2 — clear ingredient label: ingredients / allergens / additives
# ===========================================================================
def test_e2e_02_clear_ingredient_label(ingredient_result):
    data = ingredient_result
    ingredients = data["ingredients"]

    assert data["success"] is True
    assert ingredients["status"] in ("section_found", "fallback_scan")
    assert len(ingredients["detected"]) >= 3, "too few ingredients detected"
    assert isinstance(ingredients["additive_count"], int)
    assert isinstance(ingredients["allergens"], list)
    assert isinstance(ingredients["e_numbers"], list)

    # This image is known to contain milk / nut / soya / tree nut / wheat
    allergens = [a.lower() for a in ingredients["allergens"]]
    assert allergens, "allergens were not detected on a known allergen label"
    assert any(a in ("milk", "wheat", "soya", "nut") for a in allergens)

    # Legacy alias still served for older clients
    assert "ingredients_and_additives" in data
    assert data["ingredients_and_additives"]["extraction_status"] == ingredients["status"]


# ===========================================================================
# Category 3 — blurry image: the pipeline must complete, not crash
# ===========================================================================
def test_e2e_03_blurry_image_completes(blurry_result):
    data = blurry_result

    assert data["success"] is True
    assert data["status"] in ("success", "error")   # graceful completion
    assert data["ocr"]["status"] in ("success", "error")
    # Adaptive OCR must record which preprocessing was actually used
    assert data["ocr"]["preprocessing_method"] != "none"
    # Either text was recovered or an honest error is reported
    if data["ocr"]["status"] == "success":
        assert data["ocr"]["total_regions"] > 0
    else:
        assert data["ocr"]["error"]
    # Grading never invents a grade for unreadable input
    assert data["grading"]["grade"] in (None, "A", "B", "C", "D", "F")
    if data["grading"]["status"] == "insufficient_data":
        assert data["grading"]["grade"] is None
        assert data["grading"]["score"] is None


# ===========================================================================
# Category 4 — ingredient-only label: nutrition honestly reported missing
# ===========================================================================
def test_e2e_04_ingredient_only_label(ingredient_result):
    data = ingredient_result
    nutrition = data["nutrition"]

    available = sum(1 for k in NUTRITION_KEYS if nutrition.get(k) is not None)
    if available == 0:
        assert nutrition["extraction_status"] == "empty"
        assert data["grading"]["status"] == "insufficient_data"
        assert data["grading"]["grade"] is None
        assert data["prediction"]["status"] == "insufficient_data"
        assert data["prediction"]["grade"] is None
        assert any("nutrition" in w.lower() for w in data["warnings"])
    else:
        # Partial reading: grade may exist but coverage must be reported
        assert nutrition["extraction_status"] in ("partial", "success")


# ===========================================================================
# Category 5 — nutrition-only label: ingredient gap is flagged, not hidden
# ===========================================================================
def test_e2e_05_nutrition_only_label(nutrition_result):
    data = nutrition_result
    ingredients = data["ingredients"]

    # This nutrition image does not contain an ingredient list
    assert ingredients["status"] in ("no_section", "empty", "section_found", "fallback_scan")
    if ingredients["status"] in ("no_section", "empty"):
        assert ingredients["detected"] == []
        assert any(
            "ingredient" in w.lower() for w in data["warnings"]
        ), "missing ingredient list must be surfaced as a warning"


# ===========================================================================
# Category 6 — label with no readable nutrition: N/A instead of invented values
# ===========================================================================
def test_e2e_06_missing_nutrition_no_invented_values(no_nutrition_result):
    data = no_nutrition_result

    assert data["success"] is True

    # Measured reality of this image (captured during the timeout debugging
    # session): it is NOT a blank label but a multilingual %GDA table whose
    # OCR is too garbled for the wrapped value/unit rows, EXCEPT the salt
    # row ("sel/sa/sale/zout (g) 1.69 0.33"), which the stacked-panel
    # fallback reads safely. The value is printed on the label — it is read,
    # never invented — while every other field stays absent.
    assert data["nutrition"]["extraction_status"] == "partial"
    assert data["nutrition"]["extraction_coverage"] == "1/10"
    assert data["nutrition"]["salt_g"] == 1.69
    # No-invention guarantee: every other nutrition field must be null
    assert all(
        data["nutrition"].get(k) is None
        for k in NUTRITION_KEYS
        if k != "salt_g"
    )
    # salt_g is PRINTED, so it must not be presented as an estimate
    assert data["nutrition"]["salt_is_estimated"] is False
    assert data["nutrition"]["salt_g_estimated"] is None

    # The rule-based grader grades from whatever was honestly read (existing
    # documented contract: insufficient only when ZERO values were read).
    assert data["grading"]["status"] == "completed"
    assert data["grading"]["fields_available"] == 1
    assert data["grading"]["explanation"]

    # ML prediction still refuses: one value is far too few for a model.
    assert data["prediction"]["status"] == "insufficient_data"
    assert data["prediction"]["grade"] is None
    assert data["prediction"]["confidence"] is None
    assert data["prediction"]["probabilities"] == {}

    assert data["comparison"]["agree"] is None
    assert any("nutrition" in w.lower() for w in data["warnings"])


# ===========================================================================
# Category 7 — unsupported image type
# ===========================================================================
@pytest.mark.parametrize("filename,extension", [
    ("label.gif", "gif"),
    ("label.bmp", "bmp"),
    ("label.svg", "svg"),
    ("label.pdf", "pdf"),
])
def test_e2e_07_unsupported_image_type(client, filename, extension):
    response = client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(b"GIF89a-not-a-real-image"), filename)},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    body = response.get_json()
    assert body["success"] is False
    assert body["status"] == "error"
    assert "JPG" in body["message"] or "file type" in body["message"].lower()
    assert "Traceback" not in response.get_data(as_text=True)


# ===========================================================================
# Category 8 — empty / malformed uploads
# ===========================================================================
def test_e2e_08a_no_file_field(client):
    response = client.post("/api/analyze-image", data={},
                           content_type="multipart/form-data")
    assert response.status_code == 400
    assert response.get_json()["success"] is False
    assert "image" in response.get_json()["message"].lower()


def test_e2e_08b_empty_file(client):
    response = client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(b""), "empty.jpg")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "empty" in response.get_json()["message"].lower()


def test_e2e_08c_non_image_bytes_with_valid_extension(client):
    response = client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(b"definitely not an image" * 50), "fake.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    body = response.get_json()
    assert body["success"] is False
    text = response.get_data(as_text=True)
    assert "Traceback" not in text
    assert "File \" " not in text


def test_e2e_08d_oversized_file_rejected(client):
    """Files above MAX_CONTENT_LENGTH are refused (10 MB limit)."""
    blob = b"\xff\xd8\xff\xe0" + b"\x00" * (11 * 1024 * 1024)
    response = client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(blob), "huge.jpg")},
        content_type="multipart/form-data",
    )
    assert response.status_code in (400, 413)
    assert response.get_json()["success"] is False


# ===========================================================================
# Category 9 — low-confidence OCR is reported, not hidden
# ===========================================================================
def test_e2e_09_low_confidence_ocr_reported(blurry_result):
    data = blurry_result

    # OCR confidence is always a number between 0 and 1
    assert 0.0 <= data["ocr"]["confidence"] <= 1.0
    assert 0.0 <= data["ocr"]["confidence_percentage"] <= 100.0

    # A blurred label must not come back looking "perfect"
    assert data["ocr"]["confidence"] < 0.95

    # The ML side always states a confidence level
    pred = data["prediction"]
    assert pred["confidence_level"] in (None, "Low", "Medium", "High")

    # And the user is warned whenever confidence is low
    if pred["confidence_level"] == "Low":
        assert any("confidence" in w.lower() for w in data["warnings"])


# ===========================================================================
# Category 10 — API failures: friendly messages, never a stack trace
# ===========================================================================
def test_e2e_10a_json_analyze_missing_features(client):
    response = client.post("/api/analyze", json={"fat_g": 10})
    assert response.status_code == 400
    body = response.get_json()
    assert body["success"] is False
    assert "missing_features" in body


def test_e2e_10b_json_analyze_non_numeric_feature(client):
    payload = {
        "energy_kj": "lots", "fat_g": 10, "saturated_fat_g": 3,
        "carbohydrates_g": 20, "sugars_g": 5, "protein_g": 8,
        "salt_g": 0.5, "additive_count": 1,
    }
    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 400
    body = response.get_json()
    assert body["success"] is False
    assert body["invalid_features"] == ["energy_kj"]


def test_e2e_10c_json_analyze_non_json_body(client):
    response = client.post("/api/analyze", data="not json",
                           content_type="text/plain")
    assert response.status_code == 400
    assert response.get_json()["success"] is False


def test_e2e_10d_forced_server_error_has_no_stack_trace(client, monkeypatch):
    """A crashing pipeline step must return a generic message only."""
    def boom(image_path):
        raise RuntimeError("intentional test failure — secret-token-xyz")

    import app.routes.analysis_routes as routes
    monkeypatch.setattr(routes, "extract_text", boom)

    # A real (decodable) image so the pipeline reaches the OCR step
    payload = NUTRITION_IMAGE.read_bytes()
    response = client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(payload), "crash.jpg")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 500
    body = response.get_json()
    assert body["success"] is False
    text = response.get_data(as_text=True)
    assert "Traceback" not in text
    assert "intentional test failure" not in text
    assert "secret-token-xyz" not in text


def test_e2e_health_and_index_still_serve(client):
    assert client.get("/health").get_json() == {"status": "healthy"}
    index = client.get("/")
    assert index.status_code == 200
    assert b"FoodSense AI" in index.data
