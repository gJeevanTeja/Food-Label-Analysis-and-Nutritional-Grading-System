"""
ocr_engine.py — PaddleOCR Engine for FoodSense AI
===================================================
Provides robust OCR text extraction from food label images.

Key features:
- Adaptive preprocessing: tries multiple strategies and picks the one
  yielding more detected text regions (not artificially perfect).
- Confidence tracking per-region.
- Structured result with preprocessing method recorded.
- Graceful error handling without exposing stack traces.
"""

import os
import logging
import queue
import threading
import time

from paddleocr import PaddleOCR
from src.ocr.image_preprocessing import (
    preprocess_for_ocr,
    preprocess_original,
    preprocess_sharpened,
)

# Configure logging
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Initialize PaddleOCR once at module level (expensive operation).
# use_textline_orientation=True helps with rotated / skewed text on packaging
# (replaces the deprecated use_angle_cls — paddleocr 3.7 treats the two as
# mutually exclusive).
# lang='en' — English primary; add more languages if needed.
# enable_mkldnn=False for compatibility on systems without MKL-DNN.
#
# Production pipeline configuration (measured, see
# reports/_ocr_stage_bench_results.json and reports/image_analysis_debug_report.md):
#   - v6-medium det + rec kept: the only det/rec pair that reproduced baseline
#     nutrition extraction on all four fixtures (small 9/10, phone 8/10,
#     maggie 8/10, ingredients section identical). Mobile det/rec variants
#     were measurably faster but LOST fields (documented in the report).
#   - doc orientation + unwarping ON: required for maggie (8/10 vs 5/10).
#   - textline orientation ON: identical output on small/phone, +0 on maggie.
#   - det input capped at 1200 px (long side): trims the 1600 px phone photo
#     (-30% predict) while leaving small/ingredients/maggie at baseline det
#     resolution (quality parity on every fixture).
# ---------------------------------------------------------------------------
try:
    ocr = PaddleOCR(
        lang='en',
        enable_mkldnn=False,
        use_doc_orientation_classify=True,
        use_doc_unwarping=True,
        use_textline_orientation=True,
    )
    logger.info("PaddleOCR initialized successfully.")
except Exception as e:
    logger.error(f"Failed to initialize PaddleOCR: {e}")
    ocr = None

# Per-call detection input cap — passed to predict() exactly as the winning
# benchmark config did ("prod_v1200"): limit_type="max" caps the LONG side at
# 1200 px regardless of working-image size.
_PREDICT_KWARGS = {
    'text_det_limit_side_len': 1200,
    'text_det_limit_type': 'max',
}

# ---------------------------------------------------------------------------
# Thread safety / hang containment for Paddle inference.
#
# Evidence (live-server repro, 2026-10-22): the werkzeug dev server runs each
# request in a NEW thread. After a large phone-photo request, a later request
# from a different thread wedged the whole process — request 3 logged
# "Analyzing upload ..." and never finished (300 s+ client timeout), and even
# validation-only requests that never touch OCR stopped getting responses.
# The SAME call sequence in ONE thread (15+ measured runs including the large
# image, repeats and blanks) never wedged, and 6 small-image requests from
# separate threads never wedged either.
#
# Therefore every predict() call is routed through ONE persistent worker
# thread for the process lifetime — Paddle always runs in the single-thread
# usage pattern that never exhibited the wedge, no matter how request threads
# come and go. A per-pass watchdog (OCR_PASS_TIMEOUT_S) fails the request
# honestly instead of hanging it, and marks the engine unavailable so later
# requests fail fast with an actionable message rather than queueing forever.
# ---------------------------------------------------------------------------
_OCR_LOCK = threading.Lock()          # guards worker start-up
_OCR_JOBS = None                      # queue.Queue created on first use
_OCR_WORKER = None
_OCR_WEDGED = False
_OCR_WEDGED_REASON = ""
_OCR_ACTIVE_JOB = None                # job currently inside native inference
_OCR_ACTIVE_SINCE = 0.0               # perf_counter timestamp of job start


def ocr_status() -> dict:
    """
    Live engine state for the /api/analyze-image/status endpoint.

    Everything here is real worker state (queue depth, active-pass clock,
    wedge flag) — the frontend never shows fabricated progress:
        queue_depth  queued + running jobs (0 when idle)
        busy         True while a job is inside Paddle inference
        active_s     seconds the current pass has been running (0 if idle)
        wedged       True after a pass exceeded OCR_PASS_TIMEOUT_S
        worker_alive the persistent worker thread is alive
    """
    jobs = _OCR_JOBS
    queue_depth = jobs.qsize() if jobs is not None else 0
    active = _OCR_ACTIVE_JOB is not None
    return {
        "queue_depth": queue_depth,
        "busy": active,
        "active_s": round(time.perf_counter() - _OCR_ACTIVE_SINCE, 1)
        if active else 0.0,
        "wedged": bool(_OCR_WEDGED),
        "wedged_reason": _OCR_WEDGED_REASON,
        "worker_alive": bool(_OCR_WORKER and _OCR_WORKER.is_alive()),
    }


def _ocr_pass_timeout() -> float:
    """Seconds a single OCR pass may take before the request is failed
    honestly (env `OCR_PASS_TIMEOUT_S`, default 300, floor 30)."""
    raw = os.environ.get("OCR_PASS_TIMEOUT_S", "300")
    try:
        value = float(raw)
    except ValueError:
        return 300.0
    return max(30.0, value)


def _predict_raw(image) -> list:
    """The actual Paddle call — executed ONLY on the worker thread.
    Materialises predict()'s lazy result generator inside the worker.
    The 1200 px det cap is applied per call (same as the measured
    "prod_v1200" benchmark configuration)."""
    return list(ocr.predict(image, **_PREDICT_KWARGS))


class _OcrJob:
    __slots__ = ("image", "done", "result", "error")

    def __init__(self, image):
        self.image = image
        self.done = threading.Event()
        self.result = None
        self.error = None


def _ocr_worker_loop(jobs) -> None:
    global _OCR_ACTIVE_JOB, _OCR_ACTIVE_SINCE
    while True:
        job = jobs.get()
        if job is None:
            return
        _OCR_ACTIVE_JOB = job
        _OCR_ACTIVE_SINCE = time.perf_counter()
        try:
            job.result = _predict_raw(job.image)
        except BaseException as exc:   # the worker must never die
            job.error = exc
        finally:
            _OCR_ACTIVE_JOB = None
            job.done.set()


def _ensure_ocr_worker() -> "queue.Queue":
    global _OCR_WORKER, _OCR_JOBS
    with _OCR_LOCK:
        if _OCR_JOBS is None:
            _OCR_JOBS = queue.Queue()
        if _OCR_WORKER is None or not _OCR_WORKER.is_alive():
            _OCR_WORKER = threading.Thread(
                target=_ocr_worker_loop, args=(_OCR_JOBS,),
                name="paddle-ocr-worker", daemon=True,
            )
            _OCR_WORKER.start()
    return _OCR_JOBS


def _run_ocr_on_image(processed_image) -> tuple[list, list, list]:
    """
    Internal: run PaddleOCR on a preprocessed image array via the persistent
    OCR worker thread. Returns (texts, confidences, boxes).
    Raises (TimeoutError / RuntimeError) instead of blocking forever when the
    OCR engine stalls — the route turns that into an honest error response.
    """
    global _OCR_WEDGED, _OCR_WEDGED_REASON

    if _OCR_WEDGED:
        raise RuntimeError(
            "OCR engine is not responding (a previous OCR pass stalled for "
            f"{_OCR_WEDGED_REASON}); restart the server to recover. "
            "No OCR result can be produced until then."
        )

    jobs = _ensure_ocr_worker()
    job = _OcrJob(processed_image)
    jobs.put(job)

    timeout = _ocr_pass_timeout()
    if not job.done.wait(timeout):
        _OCR_WEDGED = True
        _OCR_WEDGED_REASON = f"{timeout:.0f}s single-pass limit"
        logger.critical(
            "OCR pass did not finish within %.0fs — marking the OCR engine "
            "as unavailable; later requests will fail fast until the server "
            "is restarted.", timeout,
        )
        raise TimeoutError(
            f"OCR pass did not finish within {timeout:.0f}s — the OCR "
            "engine appears to be stalled; restart the server."
        )

    if job.error is not None:
        raise job.error

    results = job.result

    texts = []
    confidences = []
    boxes = []

    for res_dict in results:
        if not res_dict or 'rec_texts' not in res_dict:
            continue

        rec_texts = res_dict.get('rec_texts', [])
        rec_scores = res_dict.get('rec_scores', [])
        dt_polys = res_dict.get('dt_polys', [])

        for i in range(len(rec_texts)):
            text = rec_texts[i]
            conf = float(rec_scores[i]) if i < len(rec_scores) else 0.0
            box = dt_polys[i] if i < len(dt_polys) else []

            if text and text.strip():  # skip empty detections
                texts.append(text)
                confidences.append(conf)
                boxes.append(box)

    return texts, confidences, boxes


def _ocr_time_budget() -> float:
    """
    Elapsed seconds after which NO FURTHER (extra) OCR passes are launched.

    The first pass always runs — without it there is no result at all. When
    the first pass was already slow or the image is hard, skipping the
    up-to-3 extra candidates keeps the total request time bounded so the
    Flask response arrives within the frontend timeout (4 min) with margin.
    Extra passes are best-effort quality improvements, never a requirement.

    Env `OCR_TIME_BUDGET_S` (default 90, must be >= 0).
    """
    raw = os.environ.get("OCR_TIME_BUDGET_S", "90")
    try:
        value = float(raw)
    except ValueError:
        return 90.0
    return max(0.0, value)


def _score_result(texts: list, confidences: list) -> float:
    """
    Score an OCR result for quality comparison.
    Higher is better. Combines:
    - Number of detected text regions
    - Average confidence
    - Total text length (proxy for information density)
    """
    if not texts:
        return 0.0
    avg_conf = sum(confidences) / len(confidences)
    total_chars = sum(len(t) for t in texts)
    # Weighted score: regions count heavily, confidence and chars moderately
    return (len(texts) * 2.0) + (avg_conf * 5.0) + (total_chars * 0.01)


def _is_weak(texts: list, confidences: list) -> bool:
    """
    Decide whether an OCR result is too weak to trust.

    'Weak' means either very few text regions were detected or the average
    region confidence is low. This is a heuristic quality gate, NOT a claim
    that the OCR is correct — it only decides whether it is worth running
    extra (slower) preprocessing candidates.
    """
    if not texts:
        return True
    if len(texts) < 4:
        return True
    avg_conf = sum(confidences) / len(confidences)
    return avg_conf < 0.75


def extract_text(image_path: str, apply_thresh: bool = False) -> dict:
    """
    Extract text from a food label image using PaddleOCR.

    Strategy (adaptive, lazy — extra passes only when needed):
    1. Run the standard preprocessing pipeline (grayscale + CLAHE + noise
       reduction) ONCE and inspect the result.
    2. If the result is strong (>= 4 text regions and average confidence
       >= 0.75), stop there: one OCR pass, best latency.
    3. Only when the result is weak, try the additional (slower) candidates —
       thresholded, raw, sharpened — and keep the best of all four with the
       same 10% quality margin as before.
    4. Record which preprocessing was chosen plus per-pass timings.

    Args:
        image_path (str): Absolute or relative path to the image file.
        apply_thresh (bool): If True, forces thresholding (bypasses adaptive selection).

    Returns:
        dict with keys:
            text (str): All extracted text joined by newlines.
            confidence (float): Average confidence across all regions [0.0–1.0].
            regions (list): Each region dict with 'box', 'text', 'confidence'.
            preprocessing_method (str): Which preprocessing was used.
            num_regions (int): Number of text regions detected.
            error (str | None): Error message if extraction failed, else None.
            passes_run (int): How many OCR passes were executed (1..4).
            timings (dict): Per-pass OCR seconds and the OCR total.
            image_size (list|None): [height, width] of the uploaded image.
            working_size (list|None): [height, width] fed to PaddleOCR.
    """
    result_dict = {
        'text': '',
        'confidence': 0.0,
        'regions': [],
        'preprocessing_method': 'none',
        'num_regions': 0,
        'error': None,
        'passes_run': 0,
        'timings': {'passes_s': {}, 'ocr_total_s': 0.0},
        'image_size': None,
        'working_size': None,
    }

    if ocr is None:
        result_dict['error'] = "OCR engine not initialized."
        logger.error("OCR engine not initialized — cannot process images.")
        return result_dict

    if not os.path.exists(image_path):
        result_dict['error'] = f"Image file not found: {image_path}"
        logger.warning(f"Image not found: {image_path}")
        return result_dict

    try:
        # Record the ORIGINAL image size from the header only (no decode) so
        # responses/logs show what the working-size cap was applied to.
        try:
            from PIL import Image as _PILImage
            with _PILImage.open(image_path) as _im:
                result_dict['image_size'] = [_im.height, _im.width]
        except Exception:  # pragma: no cover - header read is best-effort
            pass

        t_extract = time.perf_counter()
        pass_timings = {}

        def _run_pass(name: str, processed_image):
            """Run one OCR pass and record how long it took."""
            t0 = time.perf_counter()
            texts_p, confs_p, boxes_p = _run_ocr_on_image(processed_image)
            pass_timings[name] = round(time.perf_counter() - t0, 3)
            return texts_p, confs_p, boxes_p

        budget_s = _ocr_time_budget()
        budget_reached = False

        if apply_thresh:
            # Caller explicitly requested thresholding
            processed = preprocess_for_ocr(image_path, apply_thresh=True)
            result_dict['working_size'] = list(processed.shape[:2])
            texts, confidences, boxes = _run_pass("standard+threshold", processed)
            chosen_method = "standard+threshold"
        else:
            # Pass 1: the standard pipeline — usually sufficient.
            processed_standard = preprocess_for_ocr(image_path, apply_thresh=False)
            result_dict['working_size'] = list(processed_standard.shape[:2])
            texts, confidences, boxes = _run_pass("standard", processed_standard)
            score = _score_result(texts, confidences)
            chosen_method = "standard"

            # Pass 2 (only when Pass 1 produced a weak result): try the
            # thresholded, raw and sharpened variants, keeping the best of
            # all four. Strong results stop after a single OCR run.
            if _is_weak(texts, confidences):
                best = (score, texts, confidences, boxes, chosen_method)
                extras = (
                    ("standard+threshold",
                     lambda path: preprocess_for_ocr(path, apply_thresh=True)),
                    ("original", preprocess_original),
                    ("standard+sharpen", preprocess_sharpened),
                )
                for method_name, preprocessor in extras:
                    # Time budget: do not launch another full OCR pass once
                    # the request has already spent its budget — the best
                    # result so far is returned (honestly flagged upstream).
                    if time.perf_counter() - t_extract >= budget_s:
                        budget_reached = True
                        logger.info(
                            "OCR time budget (%.0fs) reached for %s — "
                            "skipping remaining candidate passes.",
                            budget_s, os.path.basename(image_path),
                        )
                        break
                    try:
                        candidate_img = preprocessor(image_path)
                        texts_c, confs_c, boxes_c = _run_pass(method_name, candidate_img)
                    except Exception as cand_err:      # pragma: no cover - defensive
                        logger.debug(f"Candidate '{method_name}' failed: {cand_err}")
                        continue

                    score_c = _score_result(texts_c, confs_c)
                    if score_c > best[0] * 1.10:
                        best = (score_c, texts_c, confs_c, boxes_c, method_name)
                        logger.debug(
                            f"Adaptive OCR: '{method_name}' better "
                            f"(score {score_c:.2f})"
                        )

                score, texts, confidences, boxes, chosen_method = best

            logger.debug(
                f"Adaptive OCR: '{chosen_method}' chosen (score {score:.2f})"
            )

        result_dict['preprocessing_method'] = chosen_method
        result_dict['passes_run'] = len(pass_timings)
        result_dict['timings'] = {
            'passes_s': pass_timings,
            'ocr_total_s': round(sum(pass_timings.values()), 3),
            'elapsed_s': round(time.perf_counter() - t_extract, 3),
            'budget_s': budget_s,
            'budget_reached': budget_reached,
        }
        logger.info(
            "OCR %s: %d pass(es) in %.2fs (%s%s)",
            os.path.basename(image_path),
            len(pass_timings),
            sum(pass_timings.values()),
            chosen_method,
            ", budget reached" if budget_reached else "",
        )

        if texts:
            result_dict['text'] = '\n'.join(texts)
            result_dict['confidence'] = sum(confidences) / len(confidences)
            result_dict['num_regions'] = len(texts)
            result_dict['regions'] = [
                {'box': box, 'text': text, 'confidence': float(conf)}
                for text, conf, box in zip(texts, confidences, boxes)
            ]
        else:
            result_dict['error'] = "No text detected in image."
            logger.info(f"No text detected in: {image_path}")

    except ValueError as ve:
        # Raised by image_preprocessing when image cannot be read
        result_dict['error'] = f"Image preprocessing failed: {str(ve)}"
        logger.error(f"Preprocessing error for {image_path}: {ve}")
    except Exception as e:
        result_dict['error'] = f"OCR processing failed: {str(e)}"
        logger.error(f"OCR error for {image_path}: {e}", exc_info=True)

    return result_dict
