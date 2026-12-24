"""
logger.py — central logging configuration for FoodSense AI (Step 20)

What it does
------------
* One call to ``setup_logging()`` configures the root logger with:
    - a console handler (INFO) so CLI runs show progress, and
    - a rotating file handler writing ``logs/foodsense.log`` (5 MB x 3
      backups) so API and pipeline behaviour can be inspected after the fact.
* Third-party libraries that talk too much (PaddleOCR, PIL, urllib3, ...)
  are filtered out of the file so the log stays readable.
* The call is idempotent: importing it twice, or calling it from the Flask
  app *and* from a CLI script, never duplicates handlers.
* ``get_logger(name)`` is kept for backwards compatibility and simply
  returns a configured logger.

Log levels used by this project:
    INFO    normal pipeline progress (stage started/finished, rows written)
    WARNING recoverable problems (weak OCR, rejected upload, missing section)
    ERROR   failures that are reported to the caller (model unavailable, crash)

Nothing user-identifying or secret is ever logged; the file stays local.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "foodsense.log"

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Noisy third-party loggers kept out of our handlers
QUIET_LOGGERS = (
    "paddle", "ppocr", "ppstructure", "PIL", "matplotlib",
    "urllib3", "filelock", "asyncio", "charset_normalizer",
)

_configured = False


class _ProjectOnlyFilter(logging.Filter):
    """Drop records that come from third-party libraries."""

    def filter(self, record: logging.LogRecord) -> bool:
        name = record.name
        return not any(name == q or name.startswith(q + ".") for q in QUIET_LOGGERS)


def setup_logging(
    level: str = "INFO",
    log_to_file: bool = True,
    force: bool = False,
) -> logging.Logger:
    """
    Configure logging once for the whole process.

    Args:
        level: root level ("DEBUG", "INFO", "WARNING", ...).
        log_to_file: also write to logs/foodsense.log.
        force: re-apply even if already configured (used by tests).

    Returns:
        The configured root logger.
    """
    global _configured
    root = logging.getLogger()

    if _configured and not force:
        return root

    # Idempotent: drop handlers we installed earlier
    for handler in list(root.handlers):
        if getattr(handler, "_foodsense_handler", False):
            root.removeHandler(handler)
            try:
                handler.close()
            except Exception:                       # pragma: no cover
                pass

    numeric_level = getattr(logging, str(level).upper(), logging.INFO)
    root.setLevel(numeric_level)
    project_filter = _ProjectOnlyFilter()

    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    console = logging.StreamHandler(stream=sys.stderr)
    console.setFormatter(formatter)
    console.addFilter(project_filter)
    console._foodsense_handler = True               # type: ignore[attr-defined]
    root.addHandler(console)

    if log_to_file:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            file_handler.addFilter(project_filter)
            file_handler._foodsense_handler = True   # type: ignore[attr-defined]
            root.addHandler(file_handler)
        except OSError as exc:                       # pragma: no cover
            root.warning("Could not open log file %s: %s", LOG_FILE, exc)

    _configured = True
    return root


def get_logger(name: str) -> logging.Logger:
    """Return a logger that is connected to the project logging setup."""
    setup_logging()
    return logging.getLogger(name)


def is_configured() -> bool:
    return _configured
