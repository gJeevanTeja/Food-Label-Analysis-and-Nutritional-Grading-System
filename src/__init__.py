"""FoodSense AI — source package.

Importing any ``src.*`` module configures project logging once
(see src/utils/logger.py), so every CLI entry point and the Flask app
write to logs/foodsense.log without extra setup.
"""

from src.utils.logger import setup_logging

setup_logging()
