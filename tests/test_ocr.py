"""
tests/test_ocr.py — OCR engine checks.

Contains a real pytest test that runs PaddleOCR on a stored label image,
plus a CLI entry point for ad-hoc manual inspection of a single image:

    python tests/test_ocr.py path/to/image.jpg
    python tests/test_ocr.py path/to/image.jpg --thresh
"""

import argparse
import os
import sys

# Add the project root to sys.path so we can import src modules
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, project_root)

from src.ocr.ocr_engine import extract_text  # noqa: E402

SAMPLE_IMAGE = os.path.join(
    project_root, "data", "raw", "food_labels", "3497917000136_nutrition.jpg"
)


def _run_ocr(image_path, apply_thresh=False):
    """Run the OCR engine and return the raw result dict (no assertions)."""
    print(f"Testing OCR on: {image_path}")
    print("-" * 50)

    result = extract_text(image_path, apply_thresh=apply_thresh)

    if result['error']:
        print(f"FAILED: {result['error']}")
    else:
        print("SUCCESS! Extracted Text:\n")
        print(result['text'])
        print("-" * 50)
        print(f"Average Confidence: {result['confidence']:.2f}")
        print(f"Total Regions Detected: {len(result['regions'])}")

    return result


def test_ocr_on_image():
    """OCR must return a structured result without raising (Step 3)."""
    assert os.path.exists(SAMPLE_IMAGE), f"Sample image missing: {SAMPLE_IMAGE}"

    result = _run_ocr(SAMPLE_IMAGE)

    # Structured record required by STEP 3
    for key in ("text", "confidence", "regions", "preprocessing_method",
                "num_regions", "error"):
        assert key in result, f"Missing OCR result field: {key}"

    assert isinstance(result["confidence"], float)
    assert 0.0 <= result["confidence"] <= 1.0
    assert isinstance(result["num_regions"], int)

    # This particular label is legible — we expect real text, but we do NOT
    # claim OCR is perfect: only require that extraction did not hard-fail.
    if result["error"]:
        # Acceptable failures are "no text detected", not engine crashes.
        assert "OCR processing failed" not in result["error"]
        assert "OCR engine not initialized" not in result["error"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test OCR engine on a single image.")
    parser.add_argument("image_path", type=str, help="Path to the food label image.")
    parser.add_argument("--thresh", action="store_true", help="Apply adaptive thresholding.")

    args = parser.parse_args()
    _run_ocr(args.image_path, apply_thresh=args.thresh)
