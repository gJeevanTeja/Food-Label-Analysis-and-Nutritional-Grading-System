"""
_live_e2e.py — live verification of /api/analyze-image through the REAL
Flask test client (same WSGI stack the browser hits) and the REAL OCR
pipeline. Used by the frontend-redesign audit for Phase 9 verification.

Each invocation handles one image (one OCR pass) to keep memory low on
this small-RAM machine, plus every non-OCR validation scenario which is
cheap and runs in the same process.

Usage:
    python reports/_live_e2e.py errors      # upload validation, no OCR
    python reports/_live_e2e.py <image>     # full pipeline for one image

Exit code 0 = all checks passed. Output is PASS/FAIL per check.
"""
import io
import os
import sys
import time

# Memory-frugal native thread pools (verified to avoid the Paddle native
# access violation on this 8 GB machine). Does not alter OCR logic.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app  # noqa: E402

NUTRITION_KEYS = [
    "energy_kcal", "energy_kj", "fat_g", "saturated_fat_g",
    "carbohydrates_g", "sugars_g", "fiber_g", "protein_g",
    "salt_g", "sodium_mg",
]

failures = []
checks = 0


def check(cond, label):
    global checks
    checks += 1
    if cond:
        print(f"  PASS: {label}")
    else:
        print(f"  FAIL: {label}")
        failures.append(label)


def make_client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def post(client, payload, filename):
    return client.post(
        "/api/analyze-image",
        data={"image": (io.BytesIO(payload), filename)},
        content_type="multipart/form-data",
    )


def run_error_scenarios(client):
    print("== Upload validation scenarios (no OCR) ==")

    r = client.post("/api/analyze-image", data={}, content_type="multipart/form-data")
    check(r.status_code == 400 and r.get_json()["success"] is False
          and "image" in r.get_json()["message"].lower(),
          "missing file field -> 400, friendly message")

    r = post(client, b"", "empty.jpg")
    check(r.status_code == 400 and "empty" in r.get_json()["message"].lower(),
          "empty file -> 400 'empty'")

    r = post(client, b"GIF89a-not-a-real-image", "label.gif")
    check(r.status_code == 400 and "JPG" in r.get_json()["message"],
          "disallowed extension (.gif) -> 400 listing allowed types")

    r = post(client, b"definitely not an image" * 50, "fake.png")
    check(r.status_code == 400 and "Traceback" not in r.get_data(as_text=True),
          "non-image bytes with valid extension -> 400, no stack trace")

    r = post(client, b"\xff\xd8\xff\xe0" + b"\x00" * (11 * 1024 * 1024), "huge.jpg")
    check(r.status_code in (400, 413) and r.get_json()["success"] is False,
          "11 MB file -> 400/413 rejected")

    r = client.get("/")
    check(r.status_code == 200 and b"FoodSense AI" in r.data, "home page renders")
    check(b"static/css/style.css" in r.data, "home page links style.css")
    check(b"static/js/app.js" in r.data, "home page links app.js")

    r = client.get("/static/css/style.css")
    check(r.status_code == 200, "style.css served (200)")
    r = client.get("/static/js/app.js")
    check(r.status_code == 200, "app.js served (200)")

    r = client.get("/health")
    check(r.status_code == 200 and r.get_json() == {"status": "healthy"},
          "/health healthy")


def run_image(client, path, dump_path=None):
    from pathlib import Path
    p = Path(path)
    payload = p.read_bytes()
    print(f"== Full pipeline: {p.name} ({len(payload)} bytes) ==")
    started = time.perf_counter()
    r = post(client, payload, p.name)
    elapsed = time.perf_counter() - started
    print(f"  (pipeline took {elapsed:.1f}s)")
    check(r.status_code == 200, "HTTP 200")
    data = r.get_json()
    if not data:
        print("  FAIL: response is not JSON")
        failures.append("json body")
        return

    if dump_path:
        import json
        with open(dump_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        print(f"  INFO: response dumped to {dump_path}")

    check(data["success"] is True, "success=true")
    for key in ("success", "status", "message", "product", "ocr", "ingredients",
                "nutrition", "grading", "prediction", "comparison", "warnings"):
        check(key in data, f"STEP-13 section present: {key}")

    ocr = data["ocr"]
    print(f"  INFO: ocr regions={ocr.get('total_regions')} "
          f"conf={ocr.get('confidence')} status={ocr.get('status')}")

    nut = data["nutrition"]
    present = [k for k in NUTRITION_KEYS if nut.get(k) is not None]
    print(f"  INFO: nutrition coverage {nut.get('extraction_coverage')} "
          f"status={nut.get('extraction_status')} fields={present}")
    check(all(isinstance(nut.get(k), (int, float)) or nut.get(k) is None
              for k in NUTRITION_KEYS), "nutrition values are numeric or null (never text)")
    check(nut.get("extraction_status") in ("success", "partial", "empty"),
          "extraction_status valid")

    g = data["grading"]
    print(f"  INFO: rule grade={g.get('grade')} score={g.get('score')} "
          f"status={g.get('status')}")
    if g["status"] == "insufficient_data":
        check(g["grade"] is None and g["score"] is None,
              "insufficient data -> no invented grade/score")
    else:
        check(g["grade"] in ("A", "B", "C", "D", "F"),
              "grade in A-F when data available")

    ing = data["ingredients"]
    print(f"  INFO: ingredients status={ing.get('status')} "
          f"detected={ing.get('detected')} allergens={ing.get('allergens')} "
          f"e_numbers={ing.get('e_numbers')}")
    check(isinstance(ing.get("detected"), list) and isinstance(ing.get("allergens"), list),
          "ingredients/allergens are lists")
    check(all(isinstance(w, str) for w in data["warnings"]), "warnings are strings")
    check("Traceback" not in r.get_data(as_text=True), "no stack trace in body")

    # Every value the frontend renders must be JSON-serialisable primitives
    check(data["prediction"]["probabilities"] in ({}, None)
          or isinstance(data["prediction"]["probabilities"], dict),
          "prediction probabilities are a dict")


def main():
    client = make_client()
    dump_path = None
    if "--dump" in sys.argv:
        dump_path = sys.argv[sys.argv.index("--dump") + 1]
    if len(sys.argv) < 2 or sys.argv[1] == "errors":
        run_error_scenarios(client)
    else:
        run_image(client, sys.argv[1], dump_path)

    print(f"\n{checks - len(failures)}/{checks} checks passed")
    if failures:
        print("FAILED:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
