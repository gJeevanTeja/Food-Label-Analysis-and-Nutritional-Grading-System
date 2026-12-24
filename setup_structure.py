import os
import json

folders_with_gitkeep = [
    'app/templates',
    'app/static/css',
    'app/static/js',
    'app/static/images',
    'app/static/icons',
    'data/raw/food_labels',
    'data/raw/nutritional_data',
    'data/raw/ingredient_database',
    'data/processed/preprocessed_images',
    'data/processed/ocr_output',
    'data/processed/cleaned_text',
    'data/processed/extracted_features',
    'data/models',
    'uploads',
    'logs'
]

other_folders = [
    'app/routes',
    'src/ocr',
    'src/nlp',
    'src/analysis',
    'src/ml',
    'src/database',
    'src/utils',
    'notebooks',
    'tests',
    'configs',
    'docs/architecture',
    'docs/dataset',
    'docs/methodology',
    'docs/testing',
    'docs/presentation'
]

empty_files = [
    'app/__init__.py',
    'app/routes/__init__.py',
    'src/__init__.py',
    'src/ocr/__init__.py',
    'src/ocr/image_preprocessing.py',
    'src/ocr/ocr_engine.py',
    'src/ocr/text_cleaning.py',
    'src/nlp/__init__.py',
    'src/nlp/ingredient_extractor.py',
    'src/nlp/allergen_detector.py',
    'src/nlp/ingredient_normalizer.py',
    'src/analysis/__init__.py',
    'src/analysis/nutrition_analyzer.py',
    'src/analysis/additive_detector.py',
    'src/analysis/health_scorer.py',
    'src/analysis/recommendation_engine.py',
    'src/ml/__init__.py',
    'src/ml/feature_engineering.py',
    'src/ml/dataset_builder.py',
    'src/ml/model_training.py',
    'src/ml/model_evaluation.py',
    'src/ml/prediction.py',
    'src/database/__init__.py',
    'src/database/models.py',
    'src/database/database.py',
    'src/database/repository.py',
    'src/utils/__init__.py',
    'tests/__init__.py',
    'tests/test_preprocessing.py',
    'tests/test_ocr.py',
    'tests/test_nlp.py',
    'tests/test_nutrition.py',
    'tests/test_additives.py',
    'tests/test_ml.py',
    'tests/test_api.py',
    'configs/config.yaml',
    'configs/logging.yaml'
]

notebooks = [
    'notebooks/01_dataset_exploration.ipynb',
    'notebooks/02_image_preprocessing.ipynb',
    'notebooks/03_ocr_experiments.ipynb',
    'notebooks/04_nlp_experiments.ipynb',
    'notebooks/05_feature_engineering.ipynb',
    'notebooks/06_ml_training.ipynb'
]

notebook_content = {
    "cells": [],
    "metadata": {},
    "nbformat": 4,
    "nbformat_minor": 5
}

for f in folders_with_gitkeep:
    os.makedirs(f, exist_ok=True)
    with open(os.path.join(f, '.gitkeep'), 'w') as fh:
        pass

for f in other_folders:
    os.makedirs(f, exist_ok=True)

for f in empty_files:
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'w') as fh:
        pass

for nb in notebooks:
    os.makedirs(os.path.dirname(nb), exist_ok=True)
    with open(nb, 'w') as fh:
        json.dump(notebook_content, fh)
