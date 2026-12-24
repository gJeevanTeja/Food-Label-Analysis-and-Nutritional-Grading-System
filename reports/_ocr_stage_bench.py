"""
_ocr_stage_bench.py — per-stage PaddleOCR benchmark (performance audit)

Measures, for each fixture image and each predict() configuration:
  - engine init (one-time, reported once per process)
  - image preprocessing (resize/CLAHE/denoise) — per upload
  - document orientation classification
  - document unwarping (UVDoc)
  - text detection
  - text-line orientation classification
  - text recognition
  - total predict() time
plus OCR quality (regions, confidence, chars) and downstream extraction
(nutrition coverage, ingredients/allergens) so a faster configuration can be
rejected if it loses extraction quality.

Usage:
  python reports/_ocr_stage_bench.py --images small,phone --configs baseline
  python reports/_ocr_stage_bench.py --images small,phone --configs baseline,det960
  python reports/_ocr_stage_bench.py --list

All results are appended to a JSON file (--out) and printed as JSON lines.
"""

import argparse
import inspect
import json
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

T_INIT = time.perf_counter()
from src.ocr import ocr_engine as oe                      # noqa: E402
from src.ocr.image_preprocessing import preprocess_for_ocr  # noqa: E402
from src.text_processing.clean_ocr_text import clean_text  # noqa: E402
from src.analysis.nutrition_extractor import extract_nutrition  # noqa: E402
from src.analysis.ingredient_additive_extractor import extract_features  # noqa: E402
ENGINE_INIT_S = time.perf_counter() - T_INIT

IMAGES = {
    "small": os.path.join(ROOT, "data", "raw", "food_labels", "3229820100234_nutrition.jpg"),
    "ingredients": os.path.join(ROOT, "data", "raw", "food_labels", "4014400925319_ingredients.jpg"),
    "maggie": os.path.join(ROOT, "app", "uploads", "f57a86f42a_maggie-500x500.webp"),
    "phone": os.path.join(ROOT, "app", "uploads", "488d4fe47d_1000195944.jpg"),
    "screenshot": os.path.join(ROOT, "app", "uploads", "83237a9478_Screenshot_2026-10-07_205926.png"),
    "hi12mp": os.path.join(ROOT, "app", "uploads", "826213013a_phone_sharp_12mp.jpg"),
    "exif6": os.path.join(ROOT, "app", "uploads", "f28a5e8cf9_phone_exif_orient6.jpg"),
    "blurry": os.path.join(ROOT, "app", "uploads", "652c2b8875_blurry_label.jpg"),
}

# ---------------------------------------------------------------------------
# Engines: "v6medium" is the module-level engine in src.ocr.ocr_engine
# (lang='en' -> PP-OCRv6_medium_det/rec — the current production choice).
# Other keys construct a SECOND PaddleOCR instance (constructor-level args
# like ocr_version cannot be changed per predict() call). Alternate engines
# download their model files on first creation if they are not cached.
# ---------------------------------------------------------------------------
ENGINES = {
    "v6medium": None,
    # PP-OCRv4 fully-mobile en models + all aux stages off + det capped.
    "v4mobile": {
        "lang": "en",
        "ocr_version": "PP-OCRv4",
        "enable_mkldnn": False,
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
        "text_det_limit_side_len": 960,
        "text_det_limit_type": "max",
    },
    # PP-OCRv5: server det + mobile rec for lang='en'
    "v5mixed": {
        "lang": "en",
        "ocr_version": "PP-OCRv5",
        "enable_mkldnn": False,
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
        "text_det_limit_side_len": 960,
        "text_det_limit_type": "max",
    },
    # Hybrid: mobile det (10-40x faster, measured) + medium rec (keeps the
    # v6-medium recognition quality that mobile rec lost on our fixtures)
    "hybrid_fast": {
        "text_detection_model_name": "PP-OCRv4_mobile_det",
        "text_recognition_model_name": "PP-OCRv6_medium_rec",
        "enable_mkldnn": False,
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
    },
    # Same hybrid but with the doc preprocessor initialized at CONSTRUCTION
    # (predict-time overrides cannot add it: the sub-pipeline only exists if
    # it was created during __init__)
    "hybriddoc": {
        "text_detection_model_name": "PP-OCRv4_mobile_det",
        "text_recognition_model_name": "PP-OCRv6_medium_rec",
        "enable_mkldnn": False,
        "use_doc_orientation_classify": True,
        "use_doc_unwarping": True,
        "use_textline_orientation": False,
    },
    # Same hybrid but with per-crop text-line orientation kept (maggie
    # ablation showed textline orientation affects extraction quality)
    "hybrid_tl": {
        "text_detection_model_name": "PP-OCRv4_mobile_det",
        "text_recognition_model_name": "PP-OCRv6_medium_rec",
        "enable_mkldnn": False,
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": True,
    },
}

_ENGINE_CACHE = {}
_ENGINE_INIT_S = {}


def get_engine(engine_key):
    """Return the PaddleOCR wrapper for an engine key, creating it once."""
    if engine_key in ("v6medium", None):
        return oe.ocr
    if engine_key not in _ENGINE_CACHE:
        from paddleocr import PaddleOCR
        t0 = time.perf_counter()
        _ENGINE_CACHE[engine_key] = PaddleOCR(**ENGINES[engine_key])
        _ENGINE_INIT_S[engine_key] = time.perf_counter() - t0
        print(f"ENGINE[{engine_key}]_INIT_S="
              f"{_ENGINE_INIT_S[engine_key]:.2f}", flush=True)
    return _ENGINE_CACHE[engine_key]


CONFIGS = {
    # current production behaviour (module-level PaddleOCR defaults)
    "baseline": {"engine": "v6medium", "predict": {}},
    # unwarping off, doc orientation kept
    "no_unwarp": {"engine": "v6medium", "predict": {
        "use_doc_orientation_classify": True, "use_doc_unwarping": False}},
    # whole doc preprocessor (orientation + unwarping) off
    "no_doc": {"engine": "v6medium", "predict": {
        "use_doc_orientation_classify": False, "use_doc_unwarping": False}},
    # doc preprocessor + per-crop text-line orientation off
    "no_doc_notl": {"engine": "v6medium", "predict": {
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
    }},
    # standard PP-OCR det input cap (pipeline YAML ships limit 64/min = full res)
    "det960": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 960, "text_det_limit_type": "max"}},
    "det960_no_doc_notl": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 960,
        "text_det_limit_type": "max",
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
    }},
    "det1200_no_doc_notl": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 1200,
        "text_det_limit_type": "max",
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
    }},
    # mobile-model engines (constructor args baked in, see ENGINES)
    "v4mobile": {"engine": "v4mobile", "predict": {}},
    "v5mixed": {"engine": "v5mixed", "predict": {}},
    "hybrid_fast": {"engine": "hybrid_fast", "predict": {}},
    "hybrid_tl": {"engine": "hybrid_tl", "predict": {}},
    # Production candidate: keep the v6-medium det+rec models (identical
    # extraction quality to baseline), doc preprocessor off, text-line
    # orientation kept (maggie evidence), det input capped at 960.
    "prod_v6": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 960,
        "text_det_limit_type": "max",
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": True,
    }},
    # Doc preprocessor KEPT (maggie: orientation+unwarp restores 8/10
    # coverage), textline orientation OFF (proven output-identical on
    # small/phone and no effect on maggie), det capped at 960.
    "prod_doc": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 960,
        "text_det_limit_type": "max",
        "use_doc_orientation_classify": True,
        "use_doc_unwarping": True,
        "use_textline_orientation": False,
    }},
    # Fastest candidate with quality evidence: mobile det (10-40x faster)
    # + medium rec + doc preprocessor kept, textline off.
    "hybrid_doc": {"engine": "hybriddoc", "predict": {}},
    # Safest candidate: exactly the baseline stage set (doc preprocessor +
    # textline orientation on) with only the det input capped at 960.
    "prod_full": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 960,
        "text_det_limit_type": "max",
        "use_doc_orientation_classify": True,
        "use_doc_unwarping": True,
        "use_textline_orientation": True,
    }},
    # Same as prod_full but capped at 1200: small's working image is
    # 573x1200, so a 1200 cap leaves small/ingredients/maggie at baseline
    # det resolution while still trimming the 1600px phone photo.
    "prod_v1200": {"engine": "v6medium", "predict": {
        "text_det_limit_side_len": 1200,
        "text_det_limit_type": "max",
        "use_doc_orientation_classify": True,
        "use_doc_unwarping": True,
        "use_textline_orientation": True,
    }},
}

# ---------------------------------------------------------------------------
# Stage timing instrumentation: wrap the pipeline's model objects so every
# predict() call reports where the wall time went.
# ---------------------------------------------------------------------------
_STAGE_T = {}


class _Timed:
    __slots__ = ("_obj", "_name")

    def __init__(self, obj, name):
        self._obj = obj
        self._name = name

    def __call__(self, *args, **kwargs):
        t0 = time.perf_counter()
        result = self._obj(*args, **kwargs)
        if inspect.isgenerator(result):
            result = list(result)
        _STAGE_T[self._name] = _STAGE_T.get(self._name, 0.0) + (
            time.perf_counter() - t0
        )
        return result


def _wrap(obj, attr, name):
    if obj is None:
        return
    target = getattr(obj, attr, None)
    if target is None or isinstance(target, _Timed):
        return
    try:
        setattr(obj, attr, _Timed(target, name))
    except Exception as exc:      # pragma: no cover - defensive
        print(f"warn: could not wrap {attr}: {exc}")


def install_stage_timings(engine_key="v6medium"):
    engine = get_engine(engine_key)
    if engine is None:
        raise RuntimeError("OCR engine failed to initialize")
    pipe = engine.paddlex_pipeline
    inner = getattr(pipe, "_pipeline", pipe)
    _wrap(inner, "text_det_model", "text_detection")
    _wrap(inner, "textline_orientation_model", "textline_orientation")
    _wrap(inner, "text_rec_model", "text_recognition")
    dpp = getattr(inner, "doc_preprocessor_pipeline", None)
    if dpp is not None:
        dpp_inner = getattr(dpp, "_pipeline", dpp)
        _wrap(dpp_inner, "doc_ori_classify_model", "doc_orientation")
        _wrap(dpp_inner, "doc_unwarping_model", "doc_unwarping")


NUTRITION_KEYS = [
    "energy_kcal", "energy_kj", "fat_g", "saturated_fat_g",
    "carbohydrates_g", "sugars_g", "fiber_g", "protein_g",
    "salt_g", "sodium_mg",
]


def quality_block(texts, scores):
    joined = "\n".join(texts)
    cleaned = clean_text(joined)
    nutrition = extract_nutrition(cleaned)
    features = extract_features(cleaned)
    fields = [
        k for k in NUTRITION_KEYS
        if str(nutrition.get(k, "")).strip() not in ("", "nan")
    ]
    return {
        "regions": len(texts),
        "avg_conf": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "chars": sum(len(t) for t in texts),
        "nutrition_coverage": nutrition.get("extraction_coverage"),
        "nutrition_status": nutrition.get("extraction_status"),
        "nutrition_fields": fields,
        "ingredient_status": features.get("extraction_status"),
        "ingredients": features.get("detected_ingredients"),
        "allergens": features.get("allergen_terms"),
        "e_numbers": features.get("detected_e_numbers"),
        "text": joined,
    }


def run_one(image_key, config_key):
    path = IMAGES[image_key]
    cfg = CONFIGS[config_key]
    engine_key = cfg.get("engine", "v6medium")
    kwargs = cfg.get("predict", {})
    engine = get_engine(engine_key)
    install_stage_timings(engine_key)   # idempotent wrap
    _STAGE_T.clear()

    t0 = time.perf_counter()
    image = preprocess_for_ocr(path)
    preprocess_s = time.perf_counter() - t0
    from PIL import Image
    with Image.open(path) as im:
        orig_size = [im.height, im.width]
    working_size = list(image.shape[:2])

    t0 = time.perf_counter()
    results = list(engine.predict(image, **kwargs))
    predict_s = time.perf_counter() - t0

    texts, scores = [], []
    for res in results:
        if not res or "rec_texts" not in res:
            continue
        for i, t in enumerate(res.get("rec_texts", [])):
            if t and t.strip():
                texts.append(t)
                scores.append(float(res.get("rec_scores", [])[i])
                              if i < len(res.get("rec_scores", [])) else 0.0)

    record = {
        "image": image_key,
        "image_file": os.path.basename(path),
        "config": config_key,
        "engine": engine_key,
        "config_kwargs": kwargs,
        "orig_size": orig_size,
        "working_size": working_size,
        "preprocess_s": round(preprocess_s, 3),
        "predict_s": round(predict_s, 3),
        "stages_s": {k: round(v, 3) for k, v in sorted(_STAGE_T.items())},
        "engine_init_s": round(_ENGINE_INIT_S.get(engine_key,
                                                  ENGINE_INIT_S), 3),
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    record.update(quality_block(texts, scores))
    return record


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="small")
    ap.add_argument("--configs", default="baseline")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__),
                                                  "_ocr_stage_bench_results.json"))
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    if args.list:
        print("images:", ", ".join(IMAGES))
        print("configs:", ", ".join(CONFIGS))
        return

    image_keys = [k.strip() for k in args.images.split(",") if k.strip()]
    config_keys = [k.strip() for k in args.configs.split(",") if k.strip()]
    for k in image_keys:
        assert k in IMAGES, f"unknown image {k}"
    for k in config_keys:
        assert k in CONFIGS, f"unknown config {k}"

    install_stage_timings()
    print(f"ENGINE_INIT_S={ENGINE_INIT_S:.2f}", flush=True)

    records = []
    for rep in range(args.repeat):
        for image_key in image_keys:
            for config_key in config_keys:
                rec = run_one(image_key, config_key)
                rec["repeat"] = rep + 1
                records.append(rec)
                slim = {k: v for k, v in rec.items() if k != "text"}
                print(json.dumps(slim), flush=True)

    existing = []
    if os.path.exists(args.out):
        try:
            with open(args.out, "r", encoding="utf-8") as fh:
                existing = json.load(fh)
        except Exception:
            existing = []
    existing.extend(records)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(existing, fh, indent=1)
    print(f"saved {len(records)} records -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
