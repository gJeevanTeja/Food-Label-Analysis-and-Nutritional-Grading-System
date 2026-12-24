"""
main.py — FoodSense AI entry point.

    python main.py                 # http://127.0.0.1:5000
    FLASK_DEBUG=1 python main.py   # Flask reloader + debugger (dev only)

The interactive debugger must stay OFF outside development: it can expose
stack traces (and worse) to whoever can reach the port.
"""

import logging
import os

from src.utils.logger import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

from app import create_app            # noqa: E402  (logging configured first)

app = create_app()

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))

    logger.info(
        "Starting FoodSense AI web app at http://%s:%s (debug=%s)",
        host, port, debug_mode,
    )
    app.run(debug=debug_mode, host=host, port=port)
