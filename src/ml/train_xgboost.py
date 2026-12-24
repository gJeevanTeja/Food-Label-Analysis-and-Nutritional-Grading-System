"""
train_xgboost.py — XGBoost as a third candidate for food-grade classification
=============================================================================

Purpose
-------
Train an XGBoost classifier on the project's existing ML datasets (no
synthetic data, no new training examples) and compare it with the existing
Random Forest and the SVM under an IDENTICAL evaluation protocol:

    - same input CSV and target column (`grade`)
    - same feature columns (EXCLUDE_COLUMNS dropped, target excluded)
    - same LabelEncoder, same 75/25 split (test_size=0.25, random_state=42,
      stratified only when every class has >= 2 samples) — the split is
      produced by src.ml.train_svm.prepare_data, i.e. literally the same
      helper used for the RF vs SVM comparison, so ALL THREE models are
      scored on the SAME test rows
    - same missing-value policy: SimpleImputer(median) INSIDE the pipeline,
      fitted only on training folds (never on the test set)
    - same fixed seed everywhere (RANDOM_STATE = 42)

Why a pipeline step for imputation when XGBoost handles NaN natively?
    Fairness: the RF and SVM pipelines both use a train-fitted median
    imputer as their first step. Keeping the identical preprocessing makes
    the three-way comparison attributable to the algorithm, not to
    differences in missing-value handling. The imputer lives inside the
    Pipeline, so it is fitted only on training folds / the train split.

XGBoost configuration
---------------------
    Pipeline: SimpleImputer(median) -> XGBClassifier (hist gradient boosting)
    estimator: ImbalancedAwareXGBClassifier (src/ml/xgb_estimator.py) — a
               thin XGBClassifier subclass that computes inverse-frequency
               SAMPLE WEIGHTS from the labels of each individual fit call
               (see below).

    - random_state=42, n_jobs=1 → deterministic training runs.
    - No StandardScaler: tree splits are threshold-based, so scaling is
      irrelevant for trees (the RF comparison pipeline likewise has none).

Class imbalance
---------------
    Grades are strongly imbalanced (rare grades are NOT removed — dropping
    them would inflate every metric). `scale_pos_weight` only applies to
    binary objectives, so imbalance is handled with multiclass-safe
    inverse-frequency sample weights:

        weight(c) = n_train_samples / (n_classes * n_samples_in_class)

    The weights are computed inside `fit()` from the labels of THAT fit
    call. During cross-validation / GridSearchCV each fold therefore gets
    weights derived only from its own training rows — leak-free by
    construction, and the held-out test set never influences them.

Hyper-parameter tuning
----------------------
    Grid: max_depth in {3, 6} x n_estimators in {100, 300}
          x learning_rate in {0.05, 0.1}   (8 combinations)
    Search: GridSearchCV, stratified K-fold, scoring = balanced_accuracy,
            fitted on the TRAIN split only (identical procedure to the SVM
            tuning in train_svm.py).

    Feasibility rule (checked and PRINTED before tuning) — same as SVM:
      - a class with a single example makes stratified CV impossible —
        a fold cannot contain a sample of a class that has only one member
        in the whole training set;
      - therefore tuning only runs when min training class count >= 2 and
        the computed fold count >= 2. Otherwise a conservative, documented
        default (max_depth=3, n_estimators=200, learning_rate=0.1 — shallow
        trees to limit overfitting on tiny data) is used and the reason is
        written to stdout and to the artifact metadata.

Artifacts written (Random Forest and SVM artifacts are NEVER touched):
    models/food_grade_xgboost_pipeline.joblib — fitted XGBoost pipeline
                                                (imputer + classifier)
    models/xgboost_model_metadata.json        — config, features, classes,
                                                metrics
    reports/xgboost_results.json              — full three-way comparison
                                                records (XGB vs RF vs SVM)

Usage:
    python -m src.ml.train_xgboost                 # train + compare + save
    python -m src.ml.train_xgboost --dataset ocr   # OCR-only (no artifact save)
    python -m src.ml.train_xgboost --no-save       # evaluate only
"""

from __future__ import annotations

import argparse
import json
import logging
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.impute import SimpleImputer
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline

from src.ml.xgb_estimator import ImbalancedAwareXGBClassifier
from src.ml.train_svm import (
    DEFAULT_SVM_C,
    DEFAULT_SVM_GAMMA,
    EXTENDED_FILE,
    MODEL_DIR,
    OCR_FILE,
    RANDOM_STATE,
    REPORT_DIR,
    SMALL_DATASET_WARNING_THRESHOLD,
    TEST_SIZE,
    build_rf_pipeline,
    build_svm_pipeline,
    cross_validate_model,
    evaluate_model,
    prepare_data,
    tune_svm,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]

XGB_MODEL_FILE = MODEL_DIR / "food_grade_xgboost_pipeline.joblib"
XGB_METADATA_FILE = MODEL_DIR / "xgboost_model_metadata.json"

XGB_RESULTS_FILE = REPORT_DIR / "xgboost_results.json"

# Small, reasonable tuning grid (8 combinations)
XGB_PARAM_GRID = {
    "classifier__max_depth": [3, 6],
    "classifier__n_estimators": [100, 300],
    "classifier__learning_rate": [0.05, 0.1],
}
TUNING_SCORING = "balanced_accuracy"

# Conservative configuration used when tuning is not feasible
DEFAULT_XGB_PARAMS = {
    "max_depth": 3,
    "n_estimators": 200,
    "learning_rate": 0.1,
}


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
# NOTE: the ImbalancedAwareXGBClassifier class itself lives in
# src/ml/xgb_estimator.py so that the joblib artifact records a stable
# import path and can be loaded by the Flask service and tests.


def build_xgboost_pipeline(**params) -> Pipeline:
    """
    XGBoost serving pipeline: median imputation -> gradient boosting.

    The imputer is a pipeline step, so it is fitted only on the data the
    model is trained on (inside every CV fold and on the train split only
    for the final model) — never on the test set.

    Any keyword arguments (e.g. from the tuning grid) override the
    conservative defaults.
    """
    settings = {**DEFAULT_XGB_PARAMS, **params}
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("classifier", ImbalancedAwareXGBClassifier(
            random_state=RANDOM_STATE,
            n_jobs=1,               # deterministic training
            **settings,
        )),
    ])


# ---------------------------------------------------------------------------
# Tuning (train split only, same feasibility rule as the SVM)
# ---------------------------------------------------------------------------
def tune_xgboost(X_train, y_train, cv_splits: int, min_train_class_count: int):
    """
    Tune max_depth / n_estimators / learning_rate with stratified
    GridSearchCV on the TRAIN split only.

    Returns (tuning_info, fitted_pipeline_or_None).
    tuning_info always documents whether tuning happened and why.
    """
    grid_folds = min(cv_splits, min_train_class_count)

    if grid_folds < 2:
        reason = (
            "Not feasible: the training split contains a class with only "
            f"{min_train_class_count} sample(s), so stratified "
            "cross-validation for hyper-parameter selection cannot be "
            "performed without a fold lacking that class. A conservative "
            f"default configuration is used instead (max_depth="
            f"{DEFAULT_XGB_PARAMS['max_depth']}, n_estimators="
            f"{DEFAULT_XGB_PARAMS['n_estimators']}, learning_rate="
            f"{DEFAULT_XGB_PARAMS['learning_rate']} — shallow trees chosen "
            "to limit overfitting on tiny data)."
        )
        print(f"\nXGBoost tuning skipped. {reason}")
        return ({
            "performed": False,
            "reason": reason,
            "grid": XGB_PARAM_GRID,
            "scoring": TUNING_SCORING,
            "cv_folds": 0,
            "best_params": {
                f"classifier__{k}": v for k, v in DEFAULT_XGB_PARAMS.items()
            },
            "best_cv_score": None,
        }, None)

    print(f"\nTuning XGBoost on the TRAIN split only: {XGB_PARAM_GRID}")
    print(f"  GridSearchCV: {grid_folds}-fold stratified, "
          f"scoring={TUNING_SCORING}, test set untouched")

    search = GridSearchCV(
        build_xgboost_pipeline(),
        XGB_PARAM_GRID,
        cv=StratifiedKFold(n_splits=grid_folds, shuffle=True,
                           random_state=RANDOM_STATE),
        scoring=TUNING_SCORING,
        n_jobs=-1,
        refit=True,
    )
    with warnings.catch_warnings():
        # tiny-class fold warnings are expected and already documented
        warnings.simplefilter("ignore")
        search.fit(X_train, y_train)

    def _plain(value):
        # keep ints as ints — XGBoost rejects float max_depth / n_estimators
        if isinstance(value, (bool, str)):
            return value
        if isinstance(value, (int, np.integer)):
            return int(value)
        if isinstance(value, (float, np.floating)):
            return float(value)
        return value

    best = {k: _plain(v) for k, v in search.best_params_.items()}
    print(f"  Best params: {best}")
    print(f"  Best CV {TUNING_SCORING}: {search.best_score_:.4f}")

    cv_results = search.cv_results_
    summary = [
        {
            "params": {k: _plain(v) for k, v in cv_results["params"][i].items()},
            "mean_test_score": round(float(cv_results["mean_test_score"][i]), 4),
            "std_test_score": round(float(cv_results["std_test_score"][i]), 4),
            "rank": int(cv_results["rank_test_score"][i]),
        }
        for i in range(len(cv_results["params"]))
    ]

    return ({
        "performed": True,
        "reason": "Stratified cross-validation was feasible; parameters "
                  "selected on the TRAIN split only (test set untouched).",
        "grid": XGB_PARAM_GRID,
        "scoring": TUNING_SCORING,
        "cv_folds": int(grid_folds),
        "best_params": best,
        "best_cv_score": round(float(search.best_score_), 4),
        "cv_results_summary": summary,
    }, search.best_estimator_)


def _plain_params(best_params: dict) -> dict:
    """Strip the 'classifier__' prefix so params can rebuild a pipeline."""
    return {
        k.split("__", 1)[1]: v
        for k, v in best_params.items()
        if k.startswith("classifier__")
    }


# ---------------------------------------------------------------------------
# Experiment
# ---------------------------------------------------------------------------
def run_experiment(dataset: str, save_artifacts: bool = False):
    """
    Train + evaluate XGBoost, Random Forest and SVM on one dataset, under
    the same split and evaluation protocol (all three are re-fit here on
    the identical X_train/X_test so the record is self-contained).

    Returns (record: dict, xgb_pipeline: Pipeline).
    """
    print("=" * 66)
    print(f"XGBoost three-way experiment — dataset: {dataset}")
    print("(prepare_data below is the shared split helper used by the RF vs")
    print(" SVM comparison; its header line refers to that shared helper.)")
    data = prepare_data(dataset)

    if data["rows"] < SMALL_DATASET_WARNING_THRESHOLD:
        print(f"\n*** WARNING: Small dataset ({data['rows']} rows) ***")
        print("  - All metrics are unstable; a single different test row can")
        print("    move accuracy by many percentage points.")
        print("  - Results are NOT suitable for production claims.")
        print("  - The rule-based grader remains the primary grading method.")

    X_train, X_test = data["X_train"], data["X_test"]
    y_train, y_test = data["y_train"], data["y_test"]
    class_names = data["class_names"]

    # ------------------------------------------------------------------
    # 1. XGBoost: tune (when feasible) and fit on the TRAIN split only
    # ------------------------------------------------------------------
    tuning_info, xgb_pipeline = tune_xgboost(
        X_train, y_train, data["cv_splits"], data["min_train_class_count"],
    )

    if xgb_pipeline is None:
        # tuning not feasible -> conservative documented defaults
        xgb_pipeline = build_xgboost_pipeline()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            xgb_pipeline.fit(X_train, y_train)

    # ------------------------------------------------------------------
    # 2. Random Forest and SVM baselines — identical split, same protocol
    #    (re-fit here so all three live in one record measured on the very
    #     same test rows in one process)
    # ------------------------------------------------------------------
    rf_pipeline = build_rf_pipeline()
    rf_pipeline.fit(X_train, y_train)

    svm_tuning, svm_pipeline = tune_svm(
        X_train, y_train, data["cv_splits"], data["min_train_class_count"],
    )
    if svm_pipeline is None:
        svm_pipeline = build_svm_pipeline()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            svm_pipeline.fit(X_train, y_train)

    # ------------------------------------------------------------------
    # 3. Hold-out evaluation on the untouched test set
    # ------------------------------------------------------------------
    xgb_metrics = evaluate_model(xgb_pipeline, X_test, y_test, class_names)
    rf_metrics = evaluate_model(rf_pipeline, X_test, y_test, class_names)
    svm_metrics = evaluate_model(svm_pipeline, X_test, y_test, class_names)

    # ------------------------------------------------------------------
    # 4. Cross-validation on the TRAIN split (only where feasible)
    # ------------------------------------------------------------------
    best_xgb_params = _plain_params(tuning_info.get("best_params", {}))
    best_svm_params = svm_tuning.get("best_params", {})
    svm_C = float(best_svm_params.get("classifier__estimator__C", DEFAULT_SVM_C))
    svm_gamma = best_svm_params.get("classifier__estimator__gamma",
                                    DEFAULT_SVM_GAMMA)

    xgb_cv = cross_validate_model(
        lambda: build_xgboost_pipeline(**best_xgb_params),
        X_train, y_train, data["cv_splits"],
    )
    rf_cv = cross_validate_model(build_rf_pipeline, X_train, y_train,
                                 data["cv_splits"])
    svm_cv = cross_validate_model(
        lambda: build_svm_pipeline(C=svm_C, gamma=svm_gamma),
        X_train, y_train, data["cv_splits"],
    )

    # ------------------------------------------------------------------
    # 5. Print summary
    # ------------------------------------------------------------------
    for name, metrics, cvres in (("XGBoost", xgb_metrics, xgb_cv),
                                 ("Random Forest", rf_metrics, rf_cv),
                                 ("SVM", svm_metrics, svm_cv)):
        print(f"\n--- {name} (hold-out test, {metrics['n_test_samples']} rows) ---")
        print(f"  Accuracy            : {metrics['accuracy']:.4f}")
        print(f"  Balanced accuracy   : {metrics['balanced_accuracy']:.4f}")
        print(f"  Precision (macro)   : {metrics['precision_macro']:.4f}")
        print(f"  Recall (macro)      : {metrics['recall_macro']:.4f}")
        print(f"  F1 (macro)          : {metrics['f1_macro']:.4f}")
        print(f"  F1 (weighted)       : {metrics['f1_weighted']:.4f}")
        if cvres:
            print(f"  CV accuracy (train) : {cvres['cv_accuracy_mean']:.4f} "
                  f"+/- {cvres['cv_accuracy_std']:.4f} "
                  f"({cvres['cv_folds']}-fold, NOT an independent test result)")
        else:
            print("  CV accuracy (train) : not feasible for this dataset")
        print(f"  Confusion matrix (rows=true, cols=pred, labels {class_names}):")
        for row in metrics["confusion_matrix"]:
            print(f"    {row}")
        if metrics["classes_absent_from_test"]:
            print(f"  Classes absent from the test split: "
                  f"{metrics['classes_absent_from_test']} — no metric computable")

    delta_vs_rf = {
        "accuracy": round(xgb_metrics["accuracy"] - rf_metrics["accuracy"], 4),
        "f1_macro": round(xgb_metrics["f1_macro"] - rf_metrics["f1_macro"], 4),
    }
    delta_vs_svm = {
        "accuracy": round(xgb_metrics["accuracy"] - svm_metrics["accuracy"], 4),
        "f1_macro": round(xgb_metrics["f1_macro"] - svm_metrics["f1_macro"], 4),
    }
    print(f"\nDelta (XGB - RF)   : accuracy {delta_vs_rf['accuracy']:+.4f}, "
          f"macro-F1 {delta_vs_rf['f1_macro']:+.4f} "
          f"on {xgb_metrics['n_test_samples']} test rows")
    print(f"Delta (XGB - SVM)  : accuracy {delta_vs_svm['accuracy']:+.4f}, "
          f"macro-F1 {delta_vs_svm['f1_macro']:+.4f} "
          f"on {xgb_metrics['n_test_samples']} test rows")

    effective_xgb_params = {**DEFAULT_XGB_PARAMS, **best_xgb_params}
    xgb_config = {
        "estimator": "XGBClassifier (hist gradient boosting)",
        "class_imbalance_handling": (
            "inverse-frequency sample weights computed from the labels of "
            "each individual fit call (train folds only; scale_pos_weight "
            "is binary-only). Rare grades were NOT removed."
        ),
        "pipeline": ["SimpleImputer(strategy='median')",
                     "ImbalancedAwareXGBClassifier(random_state=42, n_jobs=1)"],
        "max_depth": effective_xgb_params["max_depth"],
        "n_estimators": effective_xgb_params["n_estimators"],
        "learning_rate": effective_xgb_params["learning_rate"],
        "random_state": RANDOM_STATE,
        "tuning": tuning_info,
    }

    record = {
        "dataset": data["dataset"],
        "input_file": data["input_file"],
        "dataset_label": data["dataset_label"],
        "label_type": data["label_type"],
        "rows": data["rows"],
        "train_rows": data["train_rows"],
        "test_rows": data["test_rows"],
        "features": data["feature_columns"],
        "grade_classes": class_names,
        "grade_distribution": data["grade_distribution"],
        "min_class_count": data["min_class_count"],
        "min_train_class_count": data["min_train_class_count"],
        "singleton_classes": data["singleton_classes"],
        "stratified_split": data["can_stratify"],
        "cv_splits": data["cv_splits"],
        "cv_notes": data["cv_notes"],
        "xgboost_config": xgb_config,
        "rf_config": {
            "pipeline": ["SimpleImputer(strategy='median')",
                         "RandomForestClassifier(n_estimators=200, "
                         "max_depth=8, class_weight='balanced', "
                         "random_state=42)"],
        },
        "svm_config": {
            "kernel": "rbf",
            "class_weight": "balanced",
            "pipeline": ["SimpleImputer(strategy='median')",
                         "StandardScaler()",
                         "CalibratedClassifierCV(SVC, ensemble=False)"],
            "C": svm_C,
            "gamma": svm_gamma,
            "tuning": svm_tuning,
        },
        "xgboost_test_metrics": xgb_metrics,
        "rf_test_metrics": rf_metrics,
        "svm_test_metrics": svm_metrics,
        "xgboost_cv": xgb_cv,
        "rf_cv": rf_cv,
        "svm_cv": svm_cv,
        "delta_xgboost_minus_rf": delta_vs_rf,
        "delta_xgboost_minus_svm": delta_vs_svm,
        "saved_artifacts": bool(save_artifacts),
    }

    if save_artifacts:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(xgb_pipeline, XGB_MODEL_FILE)

        metadata = {
            "model_name": "XGBoost",
            "model_artifact": XGB_MODEL_FILE.name,
            "dataset": data["dataset"],
            "dataset_label": data["dataset_label"],
            "input_file": data["input_file"],
            "label_type": data["label_type"],
            "label_description": (
                "Target 'grade' is produced by this project's rule-based "
                "grader. It is NOT external ground truth and NOT Nutri-Score."
            ),
            "total_rows": data["rows"],
            "train_rows": data["train_rows"],
            "test_rows": data["test_rows"],
            "features": data["feature_columns"],
            "grade_classes": class_names,
            "xgboost_config": xgb_config,
            "test_metrics": {k: v for k, v in xgb_metrics.items()
                             if k not in ("classification_report_text",)},
            "rf_reference_metrics_on_same_split": {
                k: v for k, v in rf_metrics.items()
                if k not in ("classification_report_text",)},
            "svm_reference_metrics_on_same_split": {
                k: v for k, v in svm_metrics.items()
                if k not in ("classification_report_text",)},
            "probability_note": (
                "Probabilities are the softmax outputs of the gradient-"
                "boosting objective (multi:softprob) — real class "
                "probabilities of the model, but NOT calibrated reliability "
                "estimates. Treat confidence as indicative only."
            ),
            "limitations": [
                f"Dataset size: {data['rows']} rows "
                f"(train {data['train_rows']}, test {data['test_rows']}).",
                "Labels are rule-based (a surrogate target), not external "
                "ground truth.",
                "Class imbalance: smallest class has "
                f"{data['min_class_count']} sample(s); rare grades were kept "
                "and handled with per-fit inverse-frequency sample weights.",
                "Accuracy means 'agreement with the project rule grader on "
                "held-out rows', not real-world nutritional correctness.",
                "Hyper-parameter selection relies on CV over a small grid "
                "and is fragile on this data size; the hold-out test split "
                "is reported separately.",
                "Probabilities are uncalibrated softmax outputs.",
                "ML predictions are supplementary to the deterministic "
                "rule-based grade.",
            ],
        }
        with open(XGB_METADATA_FILE, "w", encoding="utf-8") as fh:
            json.dump(metadata, fh, indent=2)
        record["saved_artifacts"] = True
        print(f"\nXGBoost pipeline saved to: {XGB_MODEL_FILE}")
        print(f"XGBoost metadata saved to: {XGB_METADATA_FILE}")

    return record, xgb_pipeline


def run_all(save_artifacts: bool = True) -> dict:
    """
    Run every experiment with data available. The artifact is saved from the
    PRIMARY dataset (extended preferred — the same dataset the deployed
    Random Forest uses) so all serving models share the identical feature
    set. Random Forest and SVM artifacts are never written by this module.
    """
    records: dict[str, dict] = {}

    primary = "extended" if EXTENDED_FILE.exists() else "ocr"

    for dataset in ("ocr", "extended"):
        path = OCR_FILE if dataset == "ocr" else EXTENDED_FILE
        if not path.exists():
            print(f"\nSkipping '{dataset}' experiment — file not found: {path}")
            continue
        try:
            record, _ = run_experiment(
                dataset, save_artifacts=save_artifacts and dataset == primary,
            )
            records[dataset] = record
        except Exception as exc:      # pragma: no cover
            logger.error("XGBoost experiment '%s' failed: %s", dataset, exc)
            records[dataset] = {"dataset": dataset, "error": str(exc)}

    if not records:
        print("No training dataset found.")
        return {}

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_by": "python -m src.ml.train_xgboost",
        "random_state": RANDOM_STATE,
        "test_size": TEST_SIZE,
        "primary_dataset": primary,
        "experiments": records,
    }
    with open(XGB_RESULTS_FILE, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    print(f"\nXGBoost three-way results saved to: {XGB_RESULTS_FILE}")

    return records


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train the FoodSense AI XGBoost model and compare it "
                    "with the Random Forest and SVM under an identical "
                    "protocol.")
    parser.add_argument(
        "--dataset",
        choices=["ocr", "extended", "all"],
        default="all",
        help="Which experiment to run (default: all available datasets)",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Evaluate only — do not write any model artifact",
    )
    args = parser.parse_args()

    if args.dataset == "all":
        run_all(save_artifacts=not args.no_save)
    else:
        run_experiment(args.dataset, save_artifacts=not args.no_save)


if __name__ == "__main__":
    main()
