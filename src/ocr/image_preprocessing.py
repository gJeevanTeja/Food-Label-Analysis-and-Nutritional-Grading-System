"""
image_preprocessing.py — Image Preprocessing for FoodSense AI
==============================================================
Provides modular preprocessing functions for food label images
before OCR. Does NOT overwrite original files.

Pipeline applied by default:
  1. Resize (downscale huge phone photos, upscale small images)
  2. Grayscale conversion
  3. CLAHE contrast enhancement
  4. Gaussian noise reduction
  5. (Optional) Adaptive thresholding for binarization

Usage:
    from src.ocr.image_preprocessing import preprocess_for_ocr
    img = preprocess_for_ocr("/path/to/label.jpg", apply_thresh=False)
    # img is a BGR numpy array ready for PaddleOCR
"""

import cv2
import numpy as np
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Target minimum dimension for OCR — images smaller than this are upscaled.
# PaddleOCR performs best on images at least 600px tall.
#
# Phone cameras deliver 8-50 MP photos (e.g. 3024x4032 = 12 MP). Feeding
# those at full resolution to PaddleOCR makes every detection/recognition
# pass very slow on CPU (measured: see reports/image_analysis_debug_report.md)
# without improving text legibility, because the detector downsamples again
# internally. Larger working images are therefore downscaled to this cap on
# the LONGER side. 1600px keeps label text comfortably above the recognition
# height while cutting per-pass OCR time by several times on phone photos.
# ---------------------------------------------------------------------------
_MIN_OCR_DIMENSION = 600
_MAX_SCALE_FACTOR = 3.0  # don't upscale excessively (performance + distortion)
_MAX_OCR_DIMENSION = 1600  # cap for the LONGER side of very large photos


def resize_image(image: np.ndarray, scale_percent: int = None) -> np.ndarray:
    """
    Resize image to a sensible working size for OCR.

    Behaviour (no scale_percent given):
      - Longer side above _MAX_OCR_DIMENSION (phone photos): DOWNSCALE to the
        cap using INTER_AREA (preserves thin text better than cubic).
      - Shorter side below _MIN_OCR_DIMENSION (small crops): UPSCALE so the
        shorter side reaches the minimum, capped at _MAX_SCALE_FACTOR and
        never beyond _MAX_OCR_DIMENSION on the longer side.
      - Otherwise: unchanged.

    Args:
        image (np.ndarray): Input image.
        scale_percent (int, optional): Explicit percentage scale (e.g., 150 = 1.5x).

    Returns:
        np.ndarray: Resized image.
    """
    h, w = image.shape[:2]

    if scale_percent is not None:
        factor = scale_percent / 100.0
    else:
        shorter = min(h, w)
        longer = max(h, w)
        if longer > _MAX_OCR_DIMENSION:
            factor = _MAX_OCR_DIMENSION / longer
        elif shorter < _MIN_OCR_DIMENSION:
            factor = min(
                _MIN_OCR_DIMENSION / shorter,
                _MAX_SCALE_FACTOR,
                _MAX_OCR_DIMENSION / longer,
            )
        else:
            factor = 1.0  # already in the ideal working range

    if abs(factor - 1.0) < 0.01:
        return image  # skip resize if essentially no change

    new_w = max(1, int(w * factor))
    new_h = max(1, int(h * factor))
    # INTER_AREA for downscaling (keeps small text crisp), INTER_CUBIC for
    # upscaling small images (matches previous behaviour).
    interpolation = cv2.INTER_AREA if factor < 1.0 else cv2.INTER_CUBIC
    resized = cv2.resize(image, (new_w, new_h), interpolation=interpolation)
    logger.debug(
        "resize_image: %dx%d -> %dx%d (factor %.3f)", w, h, new_w, new_h, factor
    )
    return resized


def convert_to_grayscale(image: np.ndarray) -> np.ndarray:
    """
    Convert a BGR color image to grayscale.
    Handles images already in grayscale.
    """
    if len(image.shape) == 2:
        return image  # already grayscale
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def enhance_contrast(image: np.ndarray) -> np.ndarray:
    """
    Enhance contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization).
    CLAHE works well for non-uniform lighting on food packaging.

    Args:
        image (np.ndarray): Grayscale image.

    Returns:
        np.ndarray: Contrast-enhanced grayscale image.
    """
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(image)


def sharpen_image(image: np.ndarray) -> np.ndarray:
    """
    Apply a mild sharpening kernel to enhance text edges.
    Useful for slightly blurry food label images.

    Args:
        image (np.ndarray): Grayscale image.

    Returns:
        np.ndarray: Sharpened image.
    """
    kernel = np.array([
        [ 0, -1,  0],
        [-1,  5, -1],
        [ 0, -1,  0]
    ], dtype=np.float32)
    sharpened = cv2.filter2D(image, -1, kernel)
    return sharpened


def reduce_noise(image: np.ndarray) -> np.ndarray:
    """
    Reduce noise using Gaussian Blur.
    Mild blur (3x3) removes high-frequency noise while preserving text edges.

    Args:
        image (np.ndarray): Grayscale image.

    Returns:
        np.ndarray: Noise-reduced image.
    """
    return cv2.GaussianBlur(image, (3, 3), 0)


def apply_thresholding(image: np.ndarray) -> np.ndarray:
    """
    Binarize the image using adaptive thresholding.
    Handles varying lighting across the image (common on packaging).

    Args:
        image (np.ndarray): Grayscale image.

    Returns:
        np.ndarray: Binarized (black and white) image.
    """
    binary = cv2.adaptiveThreshold(
        image,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        11,
        2
    )
    return binary


def _to_bgr_3channel(image: np.ndarray) -> np.ndarray:
    """Convert a grayscale image to 3-channel BGR (required by PaddleOCR)."""
    if len(image.shape) == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image


def preprocess_for_ocr(image_path: str, apply_thresh: bool = False) -> np.ndarray:
    """
    Read an image and apply the standard preprocessing pipeline.

    Pipeline:
        1. Resize (working-size cap for huge photos, auto-scale for small)
        2. Grayscale
        3. CLAHE contrast enhancement
        4. Gaussian noise reduction
        5. (Optional) Adaptive thresholding
        6. Convert back to 3-channel BGR for PaddleOCR

    Does NOT modify the original file.

    Args:
        image_path (str): Path to the image file.
        apply_thresh (bool): Apply thresholding step.

    Returns:
        np.ndarray: Preprocessed BGR image array.

    Raises:
        ValueError: If the image cannot be read.
    """
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(
            f"Could not read image from '{image_path}'. "
            "Check that the file exists and is a valid image (JPG/PNG/WEBP)."
        )

    image = resize_image(image)
    image = convert_to_grayscale(image)
    image = enhance_contrast(image)
    image = reduce_noise(image)

    if apply_thresh:
        image = apply_thresholding(image)

    image = _to_bgr_3channel(image)
    return image


def preprocess_sharpened(image_path: str) -> np.ndarray:
    """
    Sharpened variant of the standard pipeline (extra OCR candidate).

    Pipeline:
        1. Resize
        2. Grayscale
        3. CLAHE contrast enhancement
        4. Unsharp / sharpen kernel (helps slightly blurry labels)
        5. Gaussian noise reduction
        6. Convert to 3-channel BGR

    Only run by the adaptive OCR engine when the standard results look weak,
    so it does not slow down every image.

    Args:
        image_path (str): Path to the image file.

    Returns:
        np.ndarray: Preprocessed BGR image array.

    Raises:
        ValueError: If the image cannot be read.
    """
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(
            f"Could not read image from '{image_path}'."
        )

    image = resize_image(image)
    image = convert_to_grayscale(image)
    image = enhance_contrast(image)
    image = sharpen_image(image)
    image = reduce_noise(image)
    image = _to_bgr_3channel(image)
    return image


def preprocess_original(image_path: str) -> np.ndarray:
    """
    Read the raw image with minimal preprocessing (just resize + grayscale).
    Used as a comparison baseline in adaptive OCR selection.

    Args:
        image_path (str): Path to the image file.

    Returns:
        np.ndarray: Minimally processed BGR image array.

    Raises:
        ValueError: If the image cannot be read.
    """
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(
            f"Could not read image from '{image_path}'."
        )
    image = resize_image(image)
    image = _to_bgr_3channel(image)
    return image
