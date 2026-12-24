"""
_live_results_render_check.py — live end-to-end check for the results-page redesign.

Starts the real Flask app (main.py) on port 5081 with server stdout logged to a
file (an undrained stdout pipe can block logging — see image_analysis_debug_report
§5.3), then:

  1. uploads a nutrition label that analyses successfully,
     polling GET /api/analyze-image/status while it runs (real stage evidence),
  2. uploads a label whose nutrition panel mostly cannot be read (missing values),
  3. saves both full JSON responses for rendering the REAL payloads in the page
     (window.FoodSense.populateResults) and for report verification.

Run:  .\\venv\\Scripts\\python.exe -u reports\\_live_results_render_check.py
"""

import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.parse
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 5081
BASE = f"http://127.0.0.1:{PORT}"
SUCCESS_IMG = os.path.join(ROOT, "data", "raw", "food_labels",
                           "3229820100234_nutrition.jpg")
MISSING_IMG = os.path.join(ROOT, "data", "raw", "food_labels",
                           "3245550078964_nutrition.jpg")
OUT_DIR = os.path.join(ROOT, "reports")
SERVER_LOG = os.path.join(OUT_DIR, "_live_results_server.log")


def wait_health(timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(1.0)
    return False


def post_image(path, request_id, timeout=360):
    """Multipart POST; returns (status_code, dict, wall_s, stage_samples)."""
    boundary = "----b" + uuid.uuid4().hex
    with open(path, "rb") as fh:
        payload = fh.read()
    fname = os.path.basename(path)
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{fname}"\r\n'
        f"Content-Type: image/jpeg\r\n\r\n"
    ).encode() + payload + f"\r\n--{boundary}\r\n".encode() + (
        f'Content-Disposition: form-data; name="request_id"\r\n\r\n'
        f"{request_id}\r\n--{boundary}--\r\n"
    ).encode()
    req = urllib.request.Request(
        BASE + "/api/analyze-image", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    stages = []
    stop = False

    def poll():
        while not stop:
            try:
                q = urllib.parse.urlencode({"request_id": request_id})
                with urllib.request.urlopen(
                        BASE + "/api/analyze-image/status?" + q, timeout=3) as r:
                    d = json.loads(r.read().decode())
                item = (round(time.time() - t0, 1), d.get("stage"),
                        d.get("label"), (d.get("ocr") or {}).get("busy"),
                        (d.get("ocr") or {}).get("queue_depth"))
                if not stages or stages[-1][1:] != item[1:]:
                    stages.append(item)
            except Exception as exc:  # pragma: no cover - diagnostics only
                stages.append((round(time.time() - t0, 1), "poll-error",
                               str(exc)[:60], None, None))
            time.sleep(0.4)

    t0 = time.time()
    import threading
    p = threading.Thread(target=poll, daemon=True)
    p.start()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode()
            code = r.status
    finally:
        stop = True
        p.join(timeout=3)
    wall = time.time() - t0
    return code, json.loads(raw), round(wall, 2), stages


def main():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["FLASK_PORT"] = str(PORT)  # main.py reads FLASK_PORT (default 5000)
    log_fh = open(SERVER_LOG, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "main.py")],
        cwd=ROOT, env=env, stdout=log_fh, stderr=subprocess.STDOUT,
    )
    summary = {"server_log": SERVER_LOG}
    try:
        if not wait_health():
            raise RuntimeError("server did not become healthy")
        print("server healthy", flush=True)

        rid1 = "livsuccess00000001"
        code1, data1, wall1, stages1 = post_image(SUCCESS_IMG, rid1)
        summary["success"] = {
            "image": os.path.basename(SUCCESS_IMG), "http": code1,
            "wall_s": wall1, "stages": stages1,
            "nutrition_status": data1.get("nutrition", {}).get("extraction_status"),
            "coverage": data1.get("nutrition", {}).get("extraction_coverage"),
            "grade": (data1.get("grading") or {}).get("grade"),
            "rule": (data1.get("grading") or {}).get("rule_based_grade"),
            "score": (data1.get("grading") or {}).get("score"),
            "warnings": data1.get("warnings"),
        }
        with open(os.path.join(OUT_DIR, "_live_success_response.json"),
                  "w", encoding="utf-8") as fh:
            json.dump(data1, fh, ensure_ascii=False, indent=2)

        rid2 = "livemissing0000001"
        code2, data2, wall2, stages2 = post_image(MISSING_IMG, rid2)
        summary["missing"] = {
            "image": os.path.basename(MISSING_IMG), "http": code2,
            "wall_s": wall2, "stages": stages2,
            "nutrition_status": data2.get("nutrition", {}).get("extraction_status"),
            "coverage": data2.get("nutrition", {}).get("extraction_coverage"),
            "grade": (data2.get("grading") or {}).get("grade"),
            "warnings": data2.get("warnings"),
        }
        with open(os.path.join(OUT_DIR, "_live_insufficient_response.json"),
                  "w", encoding="utf-8") as fh:
            json.dump(data2, fh, ensure_ascii=False, indent=2)

        # terminal status reads (done state + unknown request id)
        try:
            q = urllib.parse.urlencode({"request_id": rid1})
            with urllib.request.urlopen(
                    BASE + "/api/analyze-image/status?" + q, timeout=5) as r:
                summary["terminal_status"] = json.loads(r.read().decode())
        except Exception as exc:
            summary["terminal_status_error"] = str(exc)
        try:
            q = urllib.parse.urlencode({"request_id": "doesnotexist0000"})
            with urllib.request.urlopen(
                    BASE + "/api/analyze-image/status?" + q, timeout=5) as r:
                summary["unknown_status"] = json.loads(r.read().decode())
        except Exception as exc:
            summary["unknown_status_error"] = str(exc)

        print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
        with open(os.path.join(OUT_DIR, "_live_results_check.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
    finally:
        # Windows: CTRL_BREAK_EVENT to a non-group child is a silent no-op
        # (measured), so terminate directly, then RE-WAIT to reap the child
        # (an unreaped child at interpreter exit is what produced a spurious
        # non-zero exit code after all outputs were already written).
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=15)
        except Exception:
            pass
        try:
            log_fh.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
