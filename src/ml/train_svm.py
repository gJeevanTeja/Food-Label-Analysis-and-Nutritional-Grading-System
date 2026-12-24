"""
train_svm.py — SVM (RBF) training and fair comparison against Random Forest
============================================================================

Purpose
-------
Train a Support Vector Machine classifier on the project's existing ML
datasets (no synthetic data, no new training examples) and compare it with
the existing Random Forest under an IDENTICAL evaluation protocol:

    - same input CSV and target column (`grade`)
    - same feature columns (EXCLUDE_COLUMNS dropped, target excluded)
    - same LabelEncoder, same 75/25 split (test_size=0.25, random_state=42,
      stratified only when every class has >= 2 samples — identical to
      src/ml/train_model.py so the test rows match the baseline experiment)
    - same missing-value policy: SimpleImputer(median) INSIDE the pipeline,
      fitted only on training folds (never on the test set)
    - same fixed seed everywhere (RANDOM_STATE = 42)

SVM configuration
-----------------
    Pipeline: SimpleImputer(median) -> StandardScaler -> classifier
    classifier: CalibratedClassifierCV(SVC(kernel="rbf",
                                           C=..., gamma=...,
                                           class_weight="balanced",
                                           random_state=42),
                                       ensemble=False)

    - StandardScaler is required for the RBF kernel and lives inside the
      pipeline, so it is fitted on training data only.
    - class_weight="balanced" compensates for the strong grade imbalance.
    - CalibratedClassifierCV (Platt sigmoid) provides predict_proba without
      presenting raw decision_function scores as probabilities. Calibration
      on a tiny dataset is unreliable — this limitation is recorded in the
      artifact metadata and surfaced as a prediction warning.

Hyper-parameter tuning
----------------------
    Grid: C in {0.1, 1, 10} x gamma in {"scale", 0.1}  (6 combinations)
    Search: GridSearchCV, stratified K-fold, scoring = balanced_accuracy,
            fitted on the TRAIN split only.

    Feasibility rule (checked and PRINTED before tuning):
      - a class with a single example makes stratified CV impossible —
        a fold cannot contain a sample of a class that has only one member
        in the whole training set;
      - therefore tuning only runs when min training class count >= 2 and
        the computed fold count >= 2. Otherwise a conservative, documented
        default (C=1.0, gamma="scale", i.e. library defaults) is used and
        the reason is written to stdout and to the artifact metadata.

Artifacts written (Random Forest artifacts are NEVER touched):
    models/food_grade_svm_pipeline.joblib   — fitted SVM pipeline
                                              (imputer + scaler + classifier)
    models/svm_model_metadata.json          — config, features, classes, metrics
    reports/svm_vs_rf_results.json          — full SVM vs RF comparison records

Usage:
    python -m src.ml.train_svm                # train + compare + save artifacts
    python -m src.ml.train_svm --dataset ocr  # OCR-only experiment (no artifact save)
"""

from __future__ import annotations

import argparse
import json
import logging
import warnings
from pathlib import Path

import joblib
import pandas as pd

from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import (
    GridSearchCV,
    StratifiedKFold,
    cross_validate,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.svm import SVC

from src.ml.feature_schema import EXCLUDE_COLUMNS, TARGET_COLUMN

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]

OCR_FILE = BASE_DIR / "data" / "processed" / "ml_dataset.csv"
EXTENDED_FILE = BASE_DIR / "data" / "processed" / "extended_ml_dataset.csv"

MODEL_DIR = BASE_DIR / "models"
SVM_MODEL_FILE = MODEL_DIR / "food_grade_svm_pipeline.joblib"
SVM_METADATA_FILE = MODEL_DIR / "svm_model_metadata.json"

REPORT_DIR = BASE_DIR / "reports"
RESULTS_FILE = REPORT_DIR / "svm_vs_rf_results.json"

RANDOM_STATE = 42
TEST_SIZE = 0.25
SMALL_DATASET_WARNING_THRESHOLD = 50

# Small, reasonable tuning grid (6 combinations)
SVM_PARAM_GRID = {
    "classifier__estimator__C": [0.1, 1.0, 10.0],
    "classifier__estimator__gamma": ["scale", 0.1],
}
TUNING_SCORING = "balanced_accuracy"

# Conservative configuration used when tuning is not feasible
DEFAULT_SVM_C = 1.0
DEFAULT_SVM_GAMMA = "scale"


# ---------------------------------------------------------------------------
# Pipelines
# ---------------------------------------------------------------------------
def build_svm_pipeline(C: float = DEFAULT_SVM_C,
                       gamma: str | float = DEFAULT_SVM_GAMMA) -> Pipeline:
    """
    SVM serving pipeline: median imputation -> standardisation -> RBF SVM.

    Imputer and scaler are pipeline steps, so they are fitted only on the
    data they are trained on (inside every CV fold and on the train split
    only for the final model) — never on the test set.
    """
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("classifier", CalibratedClassifierCV(
            SVC(kernel="rbf",
                C=C,
                gamma=gamma,
                class_weight="balanced",
                random_state=RANDOM_STATE),
            ensemble=False,
        )),
    ])


def build_rf_pipeline() -> Pipeline:
    """
    Random Forest baseline — configuration IDENTICAL to the one used by
    src/ml/train_model.py so the comparison is fair and reproducible:
    median imputer (no scaling needed for trees) + 200 trees, depth 8,
    balanced class weights, fixed seed.
    """
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("classifier", RandomForestClassifier(
            n_estimators=200,
            max_depth=8,
            random_state=RANDOM_STATE,
            class_weight="balanced",
        )),
    ])


# ---------------------------------------------------------------------------
# Data preparation (split logic identical to train_model.py)
# ---------------------------------------------------------------------------
def _load_dataset(dataset: str) -> tuple[pd.DataFrame, str, str, str]:
    """
    Returns (df, input_file_path, dataset_label, label_type).
    """
    if dataset == "ocr":
        input_file = OCR_FILE
        label = ("OCR-extracted products (20 rows), rule-based labels "
                 "— SMALL, heavily imbalanced dataset")
        label_type = "rule_based_label"
    elif dataset == "extended":
        input_file = EXTENDED_FILE
        label = ("OCR products + food_products_500 rule-labeled rows "
                 "(PSEUDO-LABELS for the 500-row subset)")
        label_type = "pseudo_label_rule_based"
    else:
        raise ValueError(f"Unknown dataset: {dataset}")

    if not input_file.exists():
        raise FileNotFoundError(str(input_file))

    return pd.read_csv(input_file), str(input_file), label, label_type


def prepare_data(dataset: str) -> dict:
    """
    Load one dataset and produce the train/test split used by BOTH models.

    Returns a JSON-serialisable dict with X/y frames, encoder, split arrays
    and all class-distribution / CV-feasibility information (also printed).
    """
    df, input_file, dataset_label, label_type = _load_dataset(dataset)
    df = df.drop(columns=[c for c in EXCLUDE_COLUMNS if c in df.columns])

    print(f"\n{'=' * 66}")
    print(f"SVM experiment dataset : {dataset}")
    print(f"Input file             : {input_file}")
    print(f"Label type             : {label_type}")
    print(f"Rows                   : {len(df)}")

    # ------------------------------------------------------------------
    # Features and target
    # ------------------------------------------------------------------
    df[TARGET_COLUMN] = df[TARGET_COLUMN].astype(str).str.strip()
    df = df.dropna(subset=[TARGET_COLUMN])
    df = df[~df[TARGET_COLUMN].isin(["nan", "", "None"])]

    feature_columns = [c for c in df.columns if c != TARGET_COLUMN]
    for col in feature_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    X = df[feature_columns]
    y = df[TARGET_COLUMN]

    label_encoder = LabelEncoder()
    y_encoded = label_encoder.fit_transform(y)
    class_names = [str(c) for c in label_encoder.classes_]

    # ------------------------------------------------------------------
    # Class distribution (printed explicitly, as required)
    # ------------------------------------------------------------------
    class_counts = y.value_counts().sort_index()
    print(f"\nFeatures ({len(feature_columns)}): {feature_columns}")
    print("Samples per class:")
    for grade, count in class_counts.items():
        print(f"  Grade {grade}: {count} samples")
    min_class_count = int(class_counts.min())
    singleton_classes = [str(g) for g, c in class_counts.items() if c < 2]

    # ------------------------------------------------------------------
    # Train / test split — identical logic to train_model.py
    # ------------------------------------------------------------------
    can_stratify = min_class_count >= 2
    if can_stratify:
        stratify_val = y_encoded
        print(f"\nStratified {int((1 - TEST_SIZE) * 100)}/{int(TEST_SIZE * 100)} "
              f"split (smallest class has {min_class_count} samples).")
    else:
        stratify_val = None
        print(f"\nClass(es) {singleton_classes} have only 1 sample each:")
        print("  - Stratified splitting is IMPOSSIBLE: a stratified split or")
        print("    fold must place a sample of every class into both sides,")
        print("    and a class with a single example cannot be in two places.")
        print("  - Reliable stratified evaluation across ALL grades is")
        print("    therefore impossible on this dataset. Some grades will be")
        print("    absent from the test set; this is reported, not hidden.")
        print("  - Rare grades are NOT removed — dropping them would inflate")
        print("    every metric.")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_encoded, test_size=TEST_SIZE, random_state=RANDOM_STATE,
        stratify=stratify_val,
    )
    print(f"Train set: {len(X_train)} rows")
    print(f"Test set : {len(X_test)} rows")

    train_counts = pd.Series(y_train).value_counts()
    min_train_class_count = int(train_counts.min())

    # ------------------------------------------------------------------
    # Cross-validation feasibility
    # ------------------------------------------------------------------
    cv_notes: list[str] = []
    cv_splits = 0
    if can_stratify and len(X_train) >= 20:
        cv_splits = int(min(5, min_class_count))
        if cv_splits < 2:
            cv_splits = 0
    if cv_splits >= 2:
        print(f"{cv_splits}-fold stratified cross-validation on the TRAIN split "
              f"(min class count in train: {min_train_class_count}).")
    else:
        msg = ("Cross-validation skipped: a class has a single example, so no "
               "stratified fold structure exists that gives every class a "
               "presence in every fold. Any CV number on this split would be "
               "meaningless and is therefore not reported.")
        print(msg)
        cv_notes.append(msg)

    return {
        "dataset": dataset,
        "input_file": input_file,
        "dataset_label": dataset_label,
        "label_type": label_type,
        "X": X,
        "y": y,
        "y_encoded": y_encoded,
        "X_train": X_train,
        "X_test": X_test,
        "y_train": y_train,
        "y_test": y_test,
        "feature_columns": feature_columns,
        "label_encoder": label_encoder,
        "class_names": class_names,
        "grade_distribution": {str(g): int(c) for g, c in class_counts.items()},
        "min_class_count": min_class_count,
        "min_train_class_count": min_train_class_count,
        "singleton_classes": singleton_classes,
        "can_stratify": bool(can_stratify),
        "cv_splits": cv_splits,
        "cv_notes": cv_notes,
        "rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
    }


# ---------------------------------------------------------------------------
# Tuning
# ---------------------------------------------------------------------------
def tune_svm(X_train, y_train, cv_splits: int, min_train_class_count: int):
    """
    Tune C/gamma with stratified GridSearchCV on the TRAIN split only.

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
            f"default configuration is used instead (C={DEFAULT_SVM_C}, "
            f"gamma={DEFAULT_SVM_GAMMA!r} — the scikit-learn defaults)."
        )
        print(f"\nSVM tuning skipped. {reason}")
        return ({
            "performed": False,
            "reason": reason,
            "grid": SVM_PARAM_GRID,
            "scoring": TUNING_SCORING,
            "cv_folds": 0,
            "best_params": {"classifier__estimator__C": DEFAULT_SVM_C,
                            "classifier__estimator__gamma": DEFAULT_SVM_GAMMA},
            "best_cv_score": None,
        }, None)

    print(f"\nTuning SVM on the TRAIN split only: {SVM_PARAM_GRID}")
    print(f"  GridSearchCV: {grid_folds}-fold stratified, "
          f"scoring={TUNING_SCORING}, test set untouched")

    search = GridSearchCV(
        build_svm_pipeline(),
        SVM_PARAM_GRID,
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
        if isinstance(value, bool):
            return value
        return float(value) if isinstance(value, (int, float)) else value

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
        "grid": SVM_PARAM_GRID,
        "scoring": TUNING_SCORING,
        "cv_folds": int(grid_folds),
        "best_params": best,
        "best_cv_score": round(float(search.best_score_), 4),
        "cv_results_summary": summary,
    }, search.best_estimator_)


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def evaluate_model(pipeline, X_test, y_test, class_names: list[str]) -> dict:
    """
    Hold-out evaluation: accuracy, balanced accuracy, macro/weighted F1,
    per-class precision/recall/F1 and the confusion matrix.

    NOTE on balanced accuracy with rare classes: classes absent from the
    test split contribute no recall value, so balanced accuracy is the mean
    recall over the classes PRESENT in y_true (scikit-learn semantics). The
    per-class table and the support column make this visible.
    """
    y_pred = pipeline.predict(X_test)

    labels = list(range(len(class_names)))
    with warnings.catch_warnings():
        # "y_pred contains classes not in y_true" is expected when rare
        # grades are absent from the (tiny) test split — reported explicitly
        # via classes_absent_from_test instead of warned about.
        warnings.simplefilter("ignore")
        named_report = classification_report(
            y_test, y_pred,
            labels=labels,
            target_names=class_names,
            zero_division=0,
            output_dict=True,
        )
        balanced_acc = balanced_accuracy_score(y_test, y_pred)
    per_class = [
        {
            "grade": name,
            "precision": round(float(named_report[name]["precision"]), 4),
            "recall": round(float(named_report[name]["recall"]), 4),
            "f1": round(float(named_report[name]["f1-score"]), 4),
            "support": int(named_report[name]["support"]),
        }
        for name in class_names
    ]

    absent = [c["grade"] for c in per_class if c["support"] == 0]

    return {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_acc), 4),
        "precision_macro": round(float(precision_score(
            y_test, y_pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(
            y_test, y_pred, average="macro", zero_division=0)), 4),
        "f1_macro": round(float(f1_score(
            y_test, y_pred, average="macro", zero_division=0)), 4),
        "f1_weighted": round(float(f1_score(
            y_test, y_pred, average="weighted", zero_division=0)), 4),
        "per_class": per_class,
        "classes_absent_from_test": absent,
        "confusion_matrix": confusion_matrix(
            y_test, y_pred, labels=labels).tolist(),
        "classification_report_text": classification_report(
            y_test, y_pred, labels=labels, target_names=class_names,
            zero_division=0),
        "n_test_samples": int(len(y_test)),
    }


def cross_validate_model(build_fn, X_train, y_train, cv_splits: int) -> dict | None:
    """
    Stratified cross-validation on the TRAIN split only (never the test set).
    Returns accuracy and balanced_accuracy mean/std, or None when not feasible.
    """
    if cv_splits < 2:
        return None
    cv = StratifiedKFold(n_splits=cv_splits, shuffle=True,
                         random_state=RANDOM_STATE)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        scores = cross_validate(build_fn(), X_train, y_train, cv=cv,
                                scoring=["accuracy", "balanced_accuracy"],
                                n_jobs=-1)
    return {
        "cv_folds": int(cv_splits),
        "cv_accuracy_mean": round(float(scores["test_accuracy"].mean()), 4),
        "cv_accuracy_std": round(float(scores["test_accuracy"].std()), 4),
        "cv_balanced_accuracy_mean": round(
            float(scores["test_balanced_accuracy"].mean()), 4),
        "cv_balanced_accuracy_std": round(
            float(scores["test_balanced_accuracy"].std()), 4),
        "note": "Cross-validation on the TRAIN split only — this is NOT an "
                "independent test result.",
    }


# ---------------------------------------------------------------------------
# Experiment
# ---------------------------------------------------------------------------
def run_experiment(dataset: str, save_artifacts: bool = False):
    """
    Train + evaluate SVM and Random Forest on one dataset, under the same
    split and evaluation protocol.

    Returns (record: dict, svm_pipeline: Pipeline).
    """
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
    # 1. SVM: tune (when feasible) and fit on the TRAIN split only
    # ------------------------------------------------------------------
    tuning_info, svm_pipeline = tune_svm(
        X_train, y_train, data["cv_splits"], data["min_train_class_count"],
    )

    if svm_pipeline is None:
        # tuning not feasible -> conservative documented defaults
        svm_pipeline = build_svm_pipeline()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            svm_pipeline.fit(X_train, y_train)

    # ------------------------------------------------------------------
    # 2. Random Forest baseline — identical split, same protocol
    # ------------------------------------------------------------------
    rf_pipeline = build_rf_pipeline()
    rf_pipeline.fit(X_train, y_train)

    # ------------------------------------------------------------------
    # 3. Hold-out evaluation on the untouched test set
    # ------------------------------------------------------------------
    svm_metrics = evaluate_model(svm_pipeline, X_test, y_test, class_names)
    rf_metrics = evaluate_model(rf_pipeline, X_test, y_test, class_names)

    # ------------------------------------------------------------------
    # 4. Cross-validation on the TRAIN split (only where feasible)
    # ------------------------------------------------------------------
    best_params = tuning_info.get("best_params", {})
    svm_C = float(best_params.get("classifier__estimator__C", DEFAULT_SVM_C))
    svm_gamma = best_params.get("classifier__estimator__gamma", DEFAULT_SVM_GAMMA)

    svm_cv = cross_validate_model(
        lambda: build_svm_pipeline(C=svm_C, gamma=svm_gamma),
        X_train, y_train, data["cv_splits"],
    )
    rf_cv = cross_validate_model(build_rf_pipeline, X_train, y_train,
                                 data["cv_splits"])

    # ------------------------------------------------------------------
    # 5. Print summary
    # ------------------------------------------------------------------
    for name, metrics, cvres in (("SVM", svm_metrics, svm_cv),
                                 ("Random Forest", rf_metrics, rf_cv)):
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

    delta_acc = round(svm_metrics["accuracy"] - rf_metrics["accuracy"], 4)
    delta_f1 = round(svm_metrics["f1_macro"] - rf_metrics["f1_macro"], 4)
    print(f"\nDelta (SVM - RF): accuracy {delta_acc:+.4f}, "
          f"macro-F1 {delta_f1:+.4f} on {svm_metrics['n_test_samples']} test rows")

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
        "svm_config": {
            "kernel": "rbf",
            "class_weight": "balanced",
            "pipeline": ["SimpleImputer(strategy='median')",
                         "StandardScaler()",
                         "CalibratedClassifierCV(SVC, ensemble=False)"],
            "C": svm_C,
            "gamma": svm_gamma,
            "tuning": tuning_info,
        },
        "rf_config": {
            "pipeline": ["SimpleImputer(strategy='median')",
                         "RandomForestClassifier(n_estimators=200, "
                         "max_depth=8, class_weight='balanced', "
                         "random_state=42)"],
        },
        "svm_test_metrics": svm_metrics,
        "rf_test_metrics": rf_metrics,
        "svm_cv": svm_cv,
        "rf_cv": rf_cv,
        "delta_svm_minus_rf": {"accuracy": delta_acc, "f1_macro": delta_f1},
        "saved_artifacts": bool(save_artifacts),
    }

    if save_artifacts:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(svm_pipeline, SVM_MODEL_FILE)

        metadata = {
            "model_name": "SVM",
            "model_artifact": SVM_MODEL_FILE.name,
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
            "svm_config": record["svm_config"],
            "test_metrics": {k: v for k, v in svm_metrics.items()
                             if k not in ("classification_report_text",)},
            "rf_reference_metrics_on_same_split": {
                k: v for k, v in rf_metrics.items()
                if k not in ("classification_report_text",)},
            "probability_note": (
                "Probabilities come from Platt-sigmoid calibration "
                "(CalibratedClassifierCV), NOT from raw SVM decision scores. "
                "Calibration fitted on a small dataset is unreliable — treat "
                "probabilities as indicative only."
            ),
            "limitations": [
                f"Dataset size: {data['rows']} rows "
                f"(train {data['train_rows']}, test {data['test_rows']}).",
                "Labels are rule-based (a surrogate target), not external "
                "ground truth.",
                "Class imbalance: smallest class has "
                f"{data['min_class_count']} sample(s).",
                "Accuracy means 'agreement with the project rule grader on "
                "held-out rows', not real-world nutritional correctness.",
                "With a single-example class, stratified CV/tuning is "
                "impossible on the OCR dataset — conservative defaults were "
                "used there.",
                "ML predictions are supplementary to the deterministic "
                "rule-based grade.",
            ],
        }
        with open(SVM_METADATA_FILE, "w", encoding="utf-8") as fh:
            json.dump(metadata, fh, indent=2)
        record["saved_artifacts"] = True
        print(f"\nSVM pipeline saved to: {SVM_MODEL_FILE}")
        print(f"SVM metadata saved to: {SVM_METADATA_FILE}")

    return record, svm_pipeline


def run_all(save_artifacts: bool = True) -> dict:
    """
    Run every experiment with data available. The artifact is saved from the
    PRIMARY dataset (extended preferred — the same dataset the deployed
    Random Forest uses) so both serving models share the identical feature
    set. The Random Forest artifact is never written by this module.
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
            logger.error("SVM experiment '%s' failed: %s", dataset, exc)
            records[dataset] = {"dataset": dataset, "error": str(exc)}

    if not records:
        print("No training dataset found.")
        return {}

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_by": "python -m src.ml.train_svm",
        "random_state": RANDOM_STATE,
        "test_size": TEST_SIZE,
        "primary_dataset": primary,
        "experiments": records,
    }
    with open(RESULTS_FILE, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    print(f"\nSVM vs RF results saved to: {RESULTS_FILE}")

    return records


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train the FoodSense AI SVM model and compare it with "
                    "the Random Forest baseline.")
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
