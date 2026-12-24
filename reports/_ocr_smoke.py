"""Standalone OCR smoke test — memory-frugal settings.

Runs the project's real OCR engine (src/ocr/ocr_engine.py) on one saved
label image and prints a summary. Used only for environment verification
during the frontend audit; it changes no application code.
"""
import os
import sys
import time

# Constrain native thread pools BEFORE importing paddle (memory frugality
# on a small-RAM machine; does not alter OCR logic or results).
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.ocr.ocr_engine import extract_text  # noqa: E402

image = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(__file__), "..", "app", "uploads",
    "e5ed3efb73_3175680011480_nutrition.jpg",
)
started = time.perf_counter()
result = extract_text(image)
elapsed = time.perf_counter() - started

print("STATUS:", result.get("status"))
print("ERROR:", result.get("error"))
print("REGIONS:", result.get("num_regions"))
print("CONFIDENCE:", result.get("confidence"))
print("PREPROCESSING:", result.get("preprocessing_method"))
print("ELAPSED_S:", round(elapsed, 1))
print("TEXT_HEAD:", (result.get("text") or "")[:400].replace("\n", " | "))
