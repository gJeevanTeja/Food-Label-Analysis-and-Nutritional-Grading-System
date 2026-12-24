"""
analysis_routes.py — Flask API for FoodSense AI

Endpoints
---------
GET  /api/analyze        JSON-only grade prediction from supplied features
POST /api/analyze-image  Full pipeline: image -> OCR -> extraction -> grading

POST /api/analyze-image pipeline (matches the project architecture):
    image validation -> safe save -> PaddleOCR -> OCR cleaning ->
    ingredient/additive/allergen extraction -> nutrition extraction ->
    feature engineering -> rule-based grading -> ML prediction ->
    confidence evaluation -> structured JSON

Error policy: never return a Python stack trace to the client. Every failure
is logged server-side with `logger.*` and answered with a short, human
readable message.
"""

import logging
import re
import threading
import time
import uuid
from pathlib import Path

import cv2
from flask import Blueprint, jsonify, request, current_app
from werkzeug.utils import secure_filename

from src.ocr.ocr_engine import extract_text, ocr_status
from src.text_processing.clean_ocr_text import clean_text
from src.analysis.ingredient_additive_extractor import extract_features
from src.analysis.nutrition_extractor import extract_nutrition
from src.analysis.nutrition_grader import grade_product
from src.ml.feature_schema import build_feature_row
from src.ml.predict_grade import FoodGradePredictor, ModelNotAvailable

logger = logging.getLogger(__name__)

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api")

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024          # 10 MB

# Nutrition fields required before an ML prediction is attempted
REQUIRED_NUTRITION_FIELDS = [
    "energy_kj",
    "fat_g",
    "saturated_fat_g",
    "carbohydrates_g",
    "sugars_g",
    "protein_g",
    "salt_g",
]

# Minimum number of extracted nutrition values needed to attempt ML prediction
MIN_FIELDS_FOR_PREDICTION = 3

NUTRITION_KEYS = [
    "energy_kcal", "energy_kj", "fat_g", "saturated_fat_g",
    "carbohydrates_g", "sugars_g", "fiber_g", "protein_g",
    "salt_g", "sodium_mg",
]

# Lazily created on first use (loading joblib is expensive)
_predictor = None
_predictor_error = None

# ---------------------------------------------------------------------------
# Real per-request progress (optional, additive API).
#
# The client may send a `request_id` form field with the upload. The route
# records the REAL pipeline stage it is currently in, and the browser polls
# GET /api/analyze-image/status?request_id=... while the upload is in flight.
# Stages are only ever set when the backend actually enters that stage —
# no percentages are simulated.
# ---------------------------------------------------------------------------
PROGRESS_TTL_S = 600.0          # keep finished entries 10 min for late polls
PROGRESS_MAX_ENTRIES = 500
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

STAGE_LABELS = {
    "received": "Preparing image",
    "reading_label": "Reading nutrition label",
    "extracting": "Extracting nutrition data",
    "grading": "Calculating grade",
    "done": "Finishing up",
    "error": "Analysis stopped",
}

_progress_lock = threading.Lock()
_progress: dict = {}             # request_id -> progress record


def _progress_set(request_id: str, stage: str, detail: str = "") -> None:
    """Record that the pipeline entered `stage` (real, not estimated)."""
    if not request_id:
        return
    now = time.time()
    with _progress_lock:
        # Prune expired entries so the registry cannot grow unbounded.
        stale = [
            key for key, rec in _progress.items()
            if now - rec["updated_at"] > PROGRESS_TTL_S
        ]
        for key in stale:
            _progress.pop(key, None)
        if len(_progress) >= PROGRESS_MAX_ENTRIES and request_id not in _progress:
            # Drop the oldest record rather than growing without limit.
            oldest = min(_progress, key=lambda k: _progress[k]["updated_at"])
            _progress.pop(oldest, None)
        record = _progress.get(request_id)
        started_at = record["started_at"] if record else now
        history = record["history"] if record else []
        # Real transition log: stage, wall-clock, seconds since previous stage
        seconds = round(now - record["updated_at"], 3) if record else 0.0
        history = history + [{
            "stage": stage,
            "at": now,
            "seconds": seconds,
        }]
        _progress[request_id] = {
            "stage": stage,
            "label": STAGE_LABELS.get(stage, stage),
            "detail": detail,
            "started_at": started_at,
            "updated_at": now,
            "history": history[-20:],   # bounded
        }


def _progress_snapshot(request_id: str):
    with _progress_lock:
        record = _progress.get(request_id)
        return dict(record) if record else None


def get_predictor():
    """Return the singleton FoodGradePredictor (loads the model once)."""
    global _predictor, _predictor_error
    if _predictor is None:
        _predictor = FoodGradePredictor()
        if not _predictor.available:
            _predictor_error = _predictor.error
            logger.error(f"ML predictor unavailable: {_predictor_error}")
    return _predictor


def allowed_file(filename: str) -> bool:
    """Only jpg / jpeg / png / webp are accepted."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def _as_number(value):
    """CSV/API value -> float, or None (missing is never turned into 0)."""
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if value == "" or value.lower() in {"nan", "none", "null"}:
            return None
        value = value.replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:            # NaN
        return None
    return number


def _split_list(value) -> list:
    """Comma separated extractor output -> trimmed list (empty if blank)."""
    if not value:
        return []
    return [item.strip() for item in str(value).split(",") if item.strip()]


def _guess_barcode(filename: str):
    """
    Derive a product identifier from the uploaded filename when possible
    (e.g. '8420756010320_nutrition.jpg' -> '8420756010320').

    Returns None when the name carries no numeric id — nothing is invented.
    """
    stem = Path(filename).stem
    match = re.match(r"^(\d{8,14})", stem)
    return match.group(1) if match else None


def _nutrition_payload(nutrition: dict) -> dict:
    """Normalised nutrition block: missing values are None (JSON null)."""
    payload = {}
    for key in NUTRITION_KEYS:
        payload[key] = _as_number(nutrition.get(key))

    salt_estimated = _as_number(nutrition.get("salt_g_estimated"))
    payload["salt_g_estimated"] = salt_estimated
    payload["salt_is_estimated"] = (
        payload["salt_g"] is None and salt_estimated is not None
    )
    payload["extraction_status"] = nutrition.get("extraction_status", "empty")
    payload["extraction_coverage"] = nutrition.get("extraction_coverage", "0/10")
    payload["extraction_confidence"] = nutrition.get("extraction_confidence", 0.0)
    return payload


def _grade_from_rules(nutrition: dict, ingredient_features: dict) -> dict:
    """
    Run the deterministic rule-based grader.

    Returns grade=None/status='insufficient_data' when the label produced no
    usable nutrition information — the grader must not award a default grade
    to an unreadable label.
    """
    nutrition_count = sum(
        1 for key in NUTRITION_KEYS if _as_number(nutrition.get(key)) is not None
    )

    if nutrition_count == 0:
        return {
            "grade": None,
            "score": None,
            "status": "insufficient_data",
            "explanation": "No nutrition values could be read from this image.",
            "methodology": "project-specific rule-based grading (not medically authoritative)",
            "fields_available": 0,
        }

    row = {key: nutrition.get(key, "") for key in NUTRITION_KEYS}
    row["sodium_mg"] = nutrition.get("sodium_mg", "")
    row["additive_count"] = ingredient_features.get("additive_count", 0)

    score, grade, explanation = grade_product(row)

    return {
        "grade": grade,
        "score": score,
        "status": "completed",
        "explanation": explanation,
        "methodology": "project-specific rule-based grading (not medically authoritative)",
        "fields_available": nutrition_count,
    }


def _predict_with_ml(nutrition: dict, ingredient_features: dict) -> dict:
    """
    Run the ML model when enough nutrition values exist.

    Any model problem is converted into a status instead of an exception so
    one broken model never fails the whole request.
    """
    predictor = get_predictor()

    if not predictor.available:
        return {
            "grade": None,
            "confidence": None,
            "confidence_percentage": None,
            "confidence_level": None,
            "probabilities": {},
            "status": "model_unavailable",
            "warnings": ["Machine learning model is not available."],
        }

    available = sum(
        1 for key in NUTRITION_KEYS if _as_number(nutrition.get(key)) is not None
    )
    if available < MIN_FIELDS_FOR_PREDICTION:
        return {
            "grade": None,
            "confidence": None,
            "confidence_percentage": None,
            "confidence_level": None,
            "probabilities": {},
            "status": "insufficient_data",
            "warnings": [
                f"Only {available} nutrition value(s) were read — too few for a "
                "meaningful ML prediction."
            ],
        }

    try:
        features = build_feature_row(nutrition, ingredient_features)
        result = predictor.predict(features)
        result["status"] = "completed"
        return result
    except ModelNotAvailable as exc:
        logger.error(f"ML prediction unavailable: {exc}")
        return {
            "grade": None,
            "confidence": None,
            "confidence_percentage": None,
            "confidence_level": None,
            "probabilities": {},
            "status": "model_unavailable",
            "warnings": ["Machine learning model is not available."],
        }
    except Exception:
        logger.exception("ML prediction failed")
        return {
            "grade": None,
            "confidence": None,
            "confidence_percentage": None,
            "confidence_level": None,
            "probabilities": {},
            "status": "error",
            "warnings": ["ML prediction failed for this image."],
        }


def _compare_grades(rule_grade, ml_grade):
    """Step 11: report agreement/disagreement instead of silently choosing."""
    if rule_grade and ml_grade:
        agree = rule_grade == ml_grade
        message = (
            "Rule-based and ML predictions agree."
            if agree else
            "Rule-based and ML predictions differ."
        )
        return {
            "rule_based_grade": rule_grade,
            "ml_grade": ml_grade,
            "agree": agree,
            "message": message,
            "explanation": (
                "The rule-based grade is deterministic and reproducible from the "
                "published thresholds; the ML grade is learned from rule-generated "
                "training data and carries its own confidence."
            ),
        }

    return {
        "rule_based_grade": rule_grade,
        "ml_grade": ml_grade,
        "agree": None,
        "message": "Comparison unavailable — one of the two grades is missing.",
        "explanation": "",
    }


def nutrition_data_complete(nutrition_features: dict) -> bool:
    """True when every required nutrition field was extracted."""
    return all(
        str(nutrition_features.get(field, "")).strip() not in ("", "nan")
        for field in REQUIRED_NUTRITION_FIELDS
    )


def prepare_model_features(nutrition_features, ingredient_features):
    """Build the ML feature row (raw + derived) for a single product."""
    return build_feature_row(nutrition_features, ingredient_features)


# ---------------------------------------------------------------------------
# JSON-only feature prediction (kept for programmatic use)
# ---------------------------------------------------------------------------
@analysis_bp.route("/analyze", methods=["POST"])
def analyze():
    try:
        data = request.get_json(silent=True)

        if not data:
            return jsonify({
                "success": False,
                "status": "error",
                "message": "Request body must contain JSON data.",
            }), 400

        required_features = [
            "energy_kj", "fat_g", "saturated_fat_g", "carbohydrates_g",
            "sugars_g", "protein_g", "salt_g", "additive_count",
        ]
        missing_features = [f for f in required_features if f not in data]

        if missing_features:
            return jsonify({
                "success": False,
                "status": "error",
                "message": "Missing required features.",
                "missing_features": missing_features,
            }), 400

        # Reject non-numeric values instead of silently dropping them
        bad_features = [
            f for f in required_features
            if data.get(f) is not None and _as_number(data.get(f)) is None
        ]
        if bad_features:
            return jsonify({
                "success": False,
                "status": "error",
                "message": "Numeric values are required for these features.",
                "invalid_features": bad_features,
            }), 400

        features = {f: data.get(f) for f in required_features}
        result = get_predictor().predict(features)

        return jsonify({
            "success": True,
            "status": "success",
            "prediction": result,
        }), 200

    except ModelNotAvailable as exc:
        logger.error(f"Prediction rejected, model unavailable: {exc}")
        return jsonify({
            "success": False,
            "status": "error",
            "message": "Machine learning model is not available.",
        }), 503
    except Exception:
        logger.exception("Unexpected error in /api/analyze")
        return jsonify({
            "success": False,
            "status": "error",
            "message": "An unexpected error occurred while processing the request.",
        }), 500


# ---------------------------------------------------------------------------
# Real progress for an in-flight image analysis (optional; additive API)
# ---------------------------------------------------------------------------
@analysis_bp.route("/analyze-image/status", methods=["GET"])
def analyze_image_status():
    """
    Return the REAL pipeline stage of an in-flight analysis request.

    The client supplies the request_id it generated for the upload. 404 means
    "unknown/expired id" — callers keep showing their last known stage.
    """
    request_id = request.args.get("request_id", "")
    if not _REQUEST_ID_RE.match(request_id):
        return jsonify({
            "success": False,
            "status": "error",
            "message": "A valid request_id is required.",
        }), 400

    record = _progress_snapshot(request_id)
    if record is None:
        return jsonify({
            "success": False,
            "status": "not_found",
            "message": "No active analysis with that request_id.",
        }), 404

    detail = record.get("detail", "")
    if record["stage"] == "reading_label":
        # Enrich with live OCR worker state (queue depth / active pass).
        try:
            state = ocr_status()
        except Exception:                     # pragma: no cover - defensive
            state = {}
        if state.get("wedged"):
            detail = "OCR engine is not responding"
        elif state.get("queue_depth", 0) > 1:
            detail = (
                f"waiting for the OCR engine "
                f"({state['queue_depth'] - 1} image(s) ahead)"
            )
        elif state.get("busy"):
            active_s = state.get("active_s", 0.0)
            detail = f"OCR pass running ({active_s:.0f}s)" if active_s >= 2 \
                else "OCR pass running"

    now = time.time()
    return jsonify({
        "success": True,
        "status": "success",
        "request_id": request_id,
        "stage": record["stage"],
        "label": record["label"],
        "detail": detail,
        "elapsed_s": round(now - record["started_at"], 1),
        "updated_ago_s": round(now - record["updated_at"], 2),
        "history": record.get("history", []),
    }), 200


# ---------------------------------------------------------------------------
# Full image pipeline
# ---------------------------------------------------------------------------
@analysis_bp.route("/analyze-image", methods=["POST"])
def analyze_image():
    # 1. File present?
    if "image" not in request.files:
        return jsonify({
            "success": False,
            "status": "error",
            "message": "No image file provided. Please choose an image first.",
        }), 400

    image = request.files["image"]

    # 2. A file was actually selected?
    if not image.filename:
        return jsonify({
            "success": False,
            "status": "error",
            "message": "No image selected.",
        }), 400

    # 3. Extension allowed?
    if not allowed_file(image.filename):
        logger.warning(f"Rejected upload with unsupported extension: {image.filename}")
        return jsonify({
            "success": False,
            "status": "error",
            "message": (
                "Unsupported file type. Use JPG, JPEG, PNG, or WEBP. "
                "If your phone saves HEIC photos, export/share them as JPEG first "
                "(e.g. iPhone: Settings > Camera > Formats > Most Compatible)."
            ),
        }), 400

    # 4. Size within limits (also enforced by MAX_CONTENT_LENGTH)
    image.seek(0, 2)
    size = image.tell()
    image.seek(0)
    if size == 0:
        return jsonify({
            "success": False,
            "status": "error",
            "message": "The uploaded file is empty.",
        }), 400
    if size > MAX_IMAGE_BYTES:
        logger.warning(f"Rejected oversized upload: {size} bytes")
        return jsonify({
            "success": False,
            "status": "error",
            "message": "Image is too large. Maximum size is 10 MB.",
        }), 400

    # 5. Save with a safe, collision-free name
    original_name = secure_filename(image.filename)
    if not original_name:
        return jsonify({
            "success": False,
            "status": "error",
            "message": "Invalid file name.",
        }), 400

    # Optional client-generated id for real progress reporting
    request_id = request.form.get("request_id", "") or ""
    if not _REQUEST_ID_RE.match(request_id):
        request_id = ""
    _progress_set(request_id, "received")

    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    upload_folder.mkdir(parents=True, exist_ok=True)

    saved_name = f"{uuid.uuid4().hex[:10]}_{original_name}"
    image_path = upload_folder / saved_name
    image.save(image_path)
    started_at = time.perf_counter()
    logger.info(f"Analyzing upload '{saved_name}' ({size} bytes)")

    try:
        # 6. Confirm the saved bytes really are an image
        t_start = time.perf_counter()
        if cv2.imread(str(image_path)) is None:
            _progress_set(request_id, "error", "file could not be decoded")
            logger.warning(f"Uploaded file is not a decodable image: {original_name}")
            return jsonify({
                "success": False,
                "status": "error",
                "message": "The file could not be read as an image.",
            }), 400

        # 7. OCR
        t_decode = time.perf_counter()
        _progress_set(request_id, "reading_label")
        ocr_result = extract_text(str(image_path))
        ocr_text = ocr_result.get("text", "") or ""
        ocr_error = ocr_result.get("error")
        ocr_timings = ocr_result.get("timings") or {}
        t_ocr = time.perf_counter()

        # 8. OCR cleaning
        _progress_set(request_id, "extracting")
        cleaned_ocr_text = clean_text(ocr_text)
        t_clean = time.perf_counter()

        # 9. Ingredient / additive / allergen extraction
        ingredient_features = extract_features(cleaned_ocr_text)
        t_ingredients = time.perf_counter()

        # 10. Nutrition extraction
        nutrition_features = extract_nutrition(cleaned_ocr_text)
        t_nutrition = time.perf_counter()

        # 11. Rule-based grading
        _progress_set(request_id, "grading")
        grading = _grade_from_rules(nutrition_features, ingredient_features)
        t_grading = time.perf_counter()

        # 12. ML prediction + confidence
        prediction = _predict_with_ml(nutrition_features, ingredient_features)
        t_ml = time.perf_counter()

        # Per-stage timings (additive response field — never replaces data).
        # Lets the server log and the client see WHERE time was spent.
        stage_timings = {
            "decode_check_s": round(t_decode - t_start, 3),
            "ocr_s": round(t_ocr - t_decode, 3),
            "cleaning_s": round(t_clean - t_ocr, 3),
            "ingredients_s": round(t_ingredients - t_clean, 3),
            "nutrition_s": round(t_nutrition - t_ingredients, 3),
            "grading_s": round(t_grading - t_nutrition, 3),
            "ml_s": round(t_ml - t_grading, 3),
            "total_pipeline_s": round(t_ml - t_start, 3),
            "ocr_passes": ocr_result.get("passes_run"),
            "ocr_passes_s": ocr_result.get("timings", {}).get("passes_s", {}),
            "ocr_budget_s": ocr_timings.get("budget_s"),
            "ocr_budget_reached": ocr_timings.get("budget_reached", False),
            "image_size": ocr_result.get("image_size"),
            "ocr_working_size": ocr_result.get("working_size"),
        }

        # 13. Rule vs ML comparison
        comparison = _compare_grades(grading["grade"], prediction.get("grade"))

        # ------------------------------------------------------------------
        # Assemble the standard response (STEP 13 schema)
        # ------------------------------------------------------------------
        warnings_list = list(prediction.get("warnings", []))
        if ocr_error:
            warnings_list.append(f"OCR problem: {ocr_error}")
        if ocr_timings.get("budget_reached"):
            warnings_list.append(
                "OCR time limit reached — alternative image-processing "
                "variants were skipped to return a result. If nothing could "
                "be read, try a sharper photo of the label."
            )
        if grading["status"] == "insufficient_data":
            warnings_list.append(
                "Nutrition information was not detected on this label."
            )
        elif nutrition_features.get("extraction_status") == "partial":
            warnings_list.append(
                "Only part of the nutrition table could be read — "
                f"coverage {nutrition_features.get('extraction_coverage', '?')}."
            )
        if ingredient_features.get("extraction_status") in ("no_section", "empty"):
            warnings_list.append(
                "No reliable ingredient list was detected on this label."
            )
        if comparison["agree"] is False:
            warnings_list.append("Rule-based and ML predictions differ.")

        response = {
            "success": True,
            "status": "success",
            "message": (
                "Analysis completed."
                if not ocr_error else
                "Analysis completed with OCR warnings."
            ),
            "product": {
                "barcode": _guess_barcode(original_name),
                "image": original_name,
                "saved_as": saved_name,
            },
            "ocr": {
                "text": ocr_text,
                "cleaned_text": cleaned_ocr_text,
                "confidence": ocr_result.get("confidence", 0.0),
                "confidence_percentage": round(
                    float(ocr_result.get("confidence", 0.0)) * 100, 1
                ),
                "total_regions": ocr_result.get("num_regions", 0),
                "preprocessing_method": ocr_result.get("preprocessing_method", ""),
                "error": ocr_error,
                "status": "success" if not ocr_error else "error",
            },
            "ingredients": {
                "detected": _split_list(ingredient_features.get("detected_ingredients"))
                if ingredient_features.get("detected_ingredients") != "No reliable ingredients detected"
                else [],
                "e_numbers": _split_list(ingredient_features.get("detected_e_numbers")),
                "additives": _split_list(
                    ingredient_features.get("detected_additive_categories")
                ),
                "allergens": _split_list(ingredient_features.get("allergen_terms")),
                "additive_count": ingredient_features.get("additive_count", 0),
                "status": ingredient_features.get("extraction_status", ""),
                "raw": ingredient_features,
            },
            "nutrition": _nutrition_payload(nutrition_features),
            "grading": grading,
            "prediction": {
                "grade": prediction.get("grade"),
                "confidence": prediction.get("confidence"),
                "confidence_percentage": prediction.get("confidence_percentage"),
                "confidence_level": prediction.get("confidence_level"),
                "probabilities": prediction.get("probabilities", {}),
                "status": prediction.get("status", ""),
                "label_type": prediction.get("label_type"),
                "feature_coverage": prediction.get("feature_coverage"),
            },
            "comparison": comparison,
            "warnings": warnings_list,
            "timings": stage_timings,
            # ---- legacy aliases (kept so older clients keep working) ----
            "ingredients_and_additives": ingredient_features,
            "grading_status": grading["status"],
            "prediction_warnings": prediction.get("warnings", []),
        }

        if ocr_error:
            logger.warning(f"OCR issue for {saved_name}: {ocr_error}")

        elapsed = time.perf_counter() - started_at
        _progress_set(request_id, "done")
        logger.info(
            "Analyzed %s in %.1fs | ocr=%.1fs (%d pass(es), %d regions, "
            "conf %.2f, %s) | clean=%.2fs | ingredients=%.2fs | nutrition=%.2fs "
            "| grading=%.2fs | ml=%.2fs | nutrition=%s %s | ingredients=%s | "
            "rule=%s | ml_grade=%s (%s) | warnings=%d",
            saved_name,
            elapsed,
            stage_timings["ocr_s"],
            stage_timings["ocr_passes"] or 0,
            ocr_result.get("num_regions", 0),
            float(ocr_result.get("confidence", 0.0)),
            ocr_result.get("preprocessing_method", "?"),
            stage_timings["cleaning_s"],
            stage_timings["ingredients_s"],
            stage_timings["nutrition_s"],
            stage_timings["grading_s"],
            stage_timings["ml_s"],
            nutrition_features.get("extraction_status", "?"),
            nutrition_features.get("extraction_coverage", "?"),
            ingredient_features.get("extraction_status", "?"),
            grading.get("grade"),
            prediction.get("grade"),
            prediction.get("status", "?"),
            len(warnings_list),
        )

        return jsonify(response), 200

    except Exception:
        # Never expose a stack trace to the client
        _progress_set(request_id, "error")
        logger.exception(f"Image analysis failed for {saved_name}")
        return jsonify({
            "success": False,
            "status": "error",
            "message": "The image could not be analyzed. Please try another image.",
        }), 500
