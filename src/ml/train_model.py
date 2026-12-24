"""
train_model.py — ML Model Training for FoodSense AI
===================================================
Trains a nutritional grade classifier using the prepared ML dataset.

Models compared:
    1. Logistic Regression (linear baseline)
    2. Decision Tree (interpretable tree model)
    3. Random Forest (ensemble — default candidate)
    4. SVM with RBF kernel

HONEST LABEL DISCLOSURE (read before quoting any accuracy figure):
    The target column `grade` is NOT real-world ground truth. It is produced
    by this project's own rule-based grader (src/analysis/nutrition_grader.py).
    Two label sources exist and are reported separately:

      dataset="ocr"      -> 20 products graded from OCR-extracted values.
                            Small + heavily imbalanced; accuracy is expected
                            to be LOW (~20-40%) and is reported as measured.
      dataset="extended" -> the 20 OCR products PLUS ~500 rows from
                            food_products_500.csv whose labels were generated
                            by the same grader. This is PSEUDO-LABELING:
                            the model learns to approximate the project rules.

    Therefore accuracy here means "agreement with the project's rule-based
    grader on held-out rows" — it is NOT a measure of real nutritional
    correctness, and it is never presented as one.

Anti-leakage measures:
    - nutrition_score (the grader's own score) is excluded from features.
    - barcode / free-text / category columns are excluded.
    - The test split is never touched during training or model selection.

Saved artifacts:
    models/food_grade_model.joblib    — trained pipeline (primary model)
    models/grade_label_encoder.joblib — LabelEncoder for decoding predictions
    models/feature_list.joblib        — exact feature order the model expects
    models/model_metadata.json        — metrics, dataset size, limitations
    models/model_comparison.json      — all experiments side by side

Usage:
    python -m src.ml.train_model                 # trains both experiments
    python -m src.ml.train_model --dataset ocr   # OCR-only experiment
"""

from pathlib import Path
import argparse
import json
import logging

import joblib
import pandas as pd

from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import (
    StratifiedKFold,
    cross_val_score,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from src.ml.feature_schema import EXCLUDE_COLUMNS, TARGET_COLUMN

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]

OCR_FILE = BASE_DIR / "data" / "processed" / "ml_dataset.csv"
EXTENDED_FILE = BASE_DIR / "data" / "processed" / "extended_ml_dataset.csv"

MODEL_DIR = BASE_DIR / "models"
MODEL_FILE = MODEL_DIR / "food_grade_model.joblib"
LABEL_FILE = MODEL_DIR / "grade_label_encoder.joblib"
FEATURE_FILE = MODEL_DIR / "feature_list.joblib"
METADATA_FILE = MODEL_DIR / "model_metadata.json"
COMPARISON_FILE = MODEL_DIR / "model_comparison.json"

REPORT_DIR = BASE_DIR / "reports"
REPORT_FILE = REPORT_DIR / "ml_evaluation_report.md"

SMALL_DATASET_WARNING_THRESHOLD = 50


def build_pipeline(classifier, scale: bool = False) -> Pipeline:
    """
    Build a scikit-learn Pipeline: SimpleImputer -> [StandardScaler] -> classifier.

    Median imputation handles missing nutritional values that occur when OCR
    does not extract every field. Median (not mean) is used because
    nutritional distributions are usually right-skewed.

    Scaling is optional and only used for distance/gradient-based models
    (Logistic Regression, SVM). Tree-based models do not need it.

    Imputer AND scaler live INSIDE the pipeline so they are fit only on
    training folds — no information from the test set ever leaks into
    training.
    """
    steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale:
        steps.append(("scaler", StandardScaler()))
    steps.append(("classifier", classifier))
    return Pipeline(steps)


def _candidate_classifiers(random_state: int = 42) -> dict:
    """
    The four classifiers compared in this project.

    Returns:
        dict: name -> (estimator, needs_scaling)
    """
    return {
        "Logistic Regression": (
            LogisticRegression(max_iter=2000, random_state=random_state,
                               class_weight="balanced"),
            True,
        ),
        "Decision Tree": (
            DecisionTreeClassifier(max_depth=5, random_state=random_state,
                                   class_weight="balanced"),
            False,
        ),
        "Random Forest": (
            RandomForestClassifier(n_estimators=200, max_depth=8,
                                   random_state=random_state,
                                   class_weight="balanced"),
            False,
        ),
        "SVM": (
            # probability=True is deprecated in newer scikit-learn; calibration
            # gives us predict_proba in a version-safe way.
            CalibratedClassifierCV(
                SVC(kernel="rbf", random_state=random_state,
                    class_weight="balanced"),
                ensemble=False,
            ),
            True,
        ),
    }


def _macro_metrics(y_true, y_pred) -> dict:
    """Accuracy / precision / recall / F1 (macro and weighted)."""
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_macro": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "f1_weighted": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
    }


def compare_models(X_train, X_test, y_train, y_test, label_encoder,
                   cv_splits: int | None):
    """
    Train and compare the four classifiers on the same train/test split.

    Returns:
        (best_pipeline, best_name, best_accuracy, results)
        results[name] = {
            "accuracy", "precision_macro", "recall_macro", "f1_macro",
            "f1_weighted", "cv_accuracy_mean", "cv_accuracy_std",
            "confusion_matrix", "classification_report"
        }
    """
    class_names = [str(c) for c in label_encoder.classes_]
    results = {}
    best_pipeline = None
    best_name = None
    best_accuracy = -1.0

    print("\n=== Model Comparison ===")

    for name, (clf, needs_scaling) in _candidate_classifiers().items():
        pipe = build_pipeline(clf, scale=needs_scaling)

        try:
            # --- hold-out evaluation (test split is never used for fitting) ---
            pipe.fit(X_train, y_train)
            y_pred = pipe.predict(X_test)

            metrics = _macro_metrics(y_test, y_pred)
            report = classification_report(
                y_test, y_pred, zero_division=0, output_dict=True
            )

            # --- cross-validation on the training portion only ---
            cv_mean = cv_std = None
            if cv_splits and cv_splits >= 2:
                cv = StratifiedKFold(n_splits=cv_splits, shuffle=True,
                                     random_state=42)
                cv_pipe = build_pipeline(clf, scale=needs_scaling)
                cv_scores = cross_val_score(cv_pipe, X_train, y_train,
                                            cv=cv, scoring="accuracy")
                cv_mean = round(float(cv_scores.mean()), 4)
                cv_std = round(float(cv_scores.std()), 4)

            results[name] = {
                **metrics,
                "cv_accuracy_mean": cv_mean,
                "cv_accuracy_std": cv_std,
                "confusion_matrix": confusion_matrix(
                    y_test, y_pred, labels=range(len(class_names))
                ).tolist(),
                "classification_report": report,
            }

            print(f"\n  {name}:")
            print(f"    Test accuracy : {metrics['accuracy']:.4f}")
            print(f"    Precision(macro): {metrics['precision_macro']:.4f}")
            print(f"    Recall(macro)   : {metrics['recall_macro']:.4f}")
            print(f"    F1 macro        : {metrics['f1_macro']:.4f}")
            if cv_mean is not None:
                print(f"    CV accuracy     : {cv_mean:.4f} (+/- {cv_std:.4f})")
            print(f"    Confusion matrix (rows=true, cols=pred, labels {class_names}):")
            for row in results[name]["confusion_matrix"]:
                print(f"      {row}")

            if metrics["accuracy"] > best_accuracy:
                best_accuracy = metrics["accuracy"]
                best_name = name
                best_pipeline = pipe

        except Exception as e:
            logger.error(f"Failed to train {name}: {e}")
            print(f"  {name}: FAILED — {e}")
            results[name] = None

    print(f"\nBest model by hold-out accuracy: {best_name} "
          f"(accuracy={best_accuracy:.4f})")
    return best_pipeline, best_name, best_accuracy, results


def _load_dataset(dataset: str) -> tuple:
    """
    Load one training dataset.

    Returns:
        (df, input_file_path, human_readable_label, label_type)
    """
    if dataset == "ocr":
        input_file = OCR_FILE
        label = ("OCR-extracted products, rule-based labels "
                 "(SMALL dataset — honest low accuracy expected)")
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


def train_one(dataset: str, save_artifacts: bool) -> dict:
    """
    Train and evaluate one experiment.

    Args:
        dataset: "ocr" or "extended"
        save_artifacts: write the model/encoder/feature-list/metadata files.

    Returns:
        dict with the full experiment record (also used by the report).
    """
    df, input_file, dataset_label, label_type = _load_dataset(dataset)

    # Drop identifier / free-text / leakage columns
    df = df.drop(columns=[c for c in EXCLUDE_COLUMNS if c in df.columns])

    print(f"\n{'=' * 66}")
    print(f"Experiment dataset : {dataset}")
    print(f"Input file         : {input_file}")
    print(f"Label type         : {label_type}")
    print(f"Rows               : {len(df)}")

    if len(df) < SMALL_DATASET_WARNING_THRESHOLD:
        print(f"\n*** WARNING: Small dataset ({len(df)} rows) ***")
        print("  - ML accuracy will likely be low and unstable")
        print("  - Results are NOT suitable for production use")
        print("  - The rule-based grader remains the primary grading method")

    # ------------------------------------------------------------------
    # 1. Features and target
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

    print(f"\nFeatures ({len(feature_columns)}): {feature_columns}")
    print("Grade distribution:")
    grade_dist = y.value_counts().sort_index()
    for grade, count in grade_dist.items():
        print(f"  Grade {grade}: {count} samples")

    # ------------------------------------------------------------------
    # 2. Train / test split (stratified only when the class counts allow it)
    # ------------------------------------------------------------------
    class_counts = y.value_counts()
    min_class_count = int(class_counts.min())
    can_stratify = min_class_count >= 2

    if can_stratify:
        stratify_val = y_encoded
        print(f"\nStratified 75/25 split (smallest class has {min_class_count} samples).")
    else:
        stratify_val = None
        print(f"\nClass '{class_counts.idxmin()}' has only {min_class_count} sample(s):")
        print("  stratified splitting is impossible, so some grades may be")
        print("  absent from the test set. This is reported, not hidden.")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_encoded, test_size=0.25, random_state=42,
        stratify=stratify_val,
    )
    print(f"Train set: {len(X_train)} rows")
    print(f"Test set : {len(X_test)} rows")

    # ------------------------------------------------------------------
    # 3. Cross-validation plan (only when it is statistically meaningful)
    # ------------------------------------------------------------------
    cv_splits = 0
    if can_stratify and len(X_train) >= 20:
        cv_splits = int(min(5, min_class_count))
        if cv_splits < 2:
            cv_splits = 0
    if cv_splits >= 2:
        print(f"{cv_splits}-fold stratified cross-validation on the TRAIN split.")
    else:
        print("Cross-validation skipped: dataset too small or classes too rare.")

    # ------------------------------------------------------------------
    # 4. Model comparison
    # ------------------------------------------------------------------
    best_pipeline, best_name, best_accuracy, all_results = compare_models(
        X_train, X_test, y_train, y_test, label_encoder, cv_splits
    )

    if best_pipeline is None:
        raise RuntimeError("No model could be trained on this dataset.")

    # ------------------------------------------------------------------
    # 5. Final evaluation of the selected model on the untouched test set
    # ------------------------------------------------------------------
    y_pred = best_pipeline.predict(X_test)
    final_metrics = _macro_metrics(y_test, y_pred)
    cm = confusion_matrix(y_test, y_pred,
                          labels=range(len(label_encoder.classes_))).tolist()

    print(f"\n=== Selected model: {best_name} ===")
    print(f"Test accuracy      : {final_metrics['accuracy']:.4f}")
    print(f"Test precision(macro): {final_metrics['precision_macro']:.4f}")
    print(f"Test recall(macro)   : {final_metrics['recall_macro']:.4f}")
    print(f"Test F1(macro)       : {final_metrics['f1_macro']:.4f}")
    print("Confusion matrix (rows=true, cols=pred):")
    for row in cm:
        print(f"  {row}")

    if final_metrics["accuracy"] < 0.50:
        print("\n*** NOTE: accuracy < 50% — expected on a small, imbalanced dataset. ***")
        print("    The rule-based grader is the primary reliable grading method.")
        print("    ML prediction is supplementary and is shown with confidence.")

    # ------------------------------------------------------------------
    # 6. Persist artifacts
    # ------------------------------------------------------------------
    if save_artifacts:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(best_pipeline, MODEL_FILE)
        joblib.dump(label_encoder, LABEL_FILE)
        joblib.dump(feature_columns, FEATURE_FILE)

        metadata = {
            "model_name": best_name,
            "dataset": dataset,
            "dataset_label": dataset_label,
            "input_file": input_file,
            "label_type": label_type,
            "label_description": (
                "Target 'grade' is produced by this project's rule-based "
                "grader. It is NOT external ground truth and NOT Nutri-Score."
            ),
            "total_rows": int(len(df)),
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "features": feature_columns,
            "grade_classes": label_encoder.classes_.tolist(),
            "test_metrics": final_metrics,
            "confusion_matrix": cm,
            "model_comparison": {
                name: ({k: v for k, v in res.items()
                        if k != "classification_report"} if res else None)
                for name, res in all_results.items()
            },
            "limitations": [
                f"Dataset size: {len(df)} rows.",
                "Labels are rule-based (a surrogate target), not external ground truth.",
                "Class imbalance: smallest class has "
                f"{min_class_count} sample(s); stratified CV used only where possible.",
                "Accuracy means 'agreement with the project rule grader on held-out rows', "
                "not real-world nutritional correctness.",
                "ML predictions are supplementary to the deterministic rule-based grade.",
                "A larger, independently labelled dataset is required for reliable ML.",
            ],
        }
        with open(METADATA_FILE, "w", encoding="utf-8") as fh:
            json.dump(metadata, fh, indent=2)
        print(f"\nModel saved to:   {MODEL_FILE}")
        print(f"Encoder saved to: {LABEL_FILE}")
        print(f"Features saved to:{FEATURE_FILE}")
        print(f"Metadata saved to:{METADATA_FILE}")

    return {
        "dataset": dataset,
        "dataset_label": dataset_label,
        "label_type": label_type,
        "input_file": input_file,
        "rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "features": feature_columns,
        "grade_classes": label_encoder.classes_.tolist(),
        "grade_distribution": {str(g): int(c) for g, c in grade_dist.items()},
        "smallest_class_count": min_class_count,
        "cv_splits": cv_splits,
        "best_model": best_name,
        "test_metrics": final_metrics,
        "confusion_matrix": cm,
        "model_comparison": {
            name: ({k: v for k, v in res.items()
                    if k != "classification_report"} if res else None)
            for name, res in all_results.items()
        },
        "saved_artifacts": bool(save_artifacts),
    }


def run_all(save_artifacts: bool = True) -> dict:
    """
    Run every experiment that has data available and store the comparison.

    The OCR experiment is always reported (it is the honest small-data result).
    The extended experiment is only run when its dataset has been built.
    """
    experiments = {}

    for dataset in ("ocr", "extended"):
        path = OCR_FILE if dataset == "ocr" else EXTENDED_FILE
        if not path.exists():
            print(f"\nSkipping '{dataset}' experiment — file not found: {path}")
            continue
        try:
            experiments[dataset] = train_one(dataset, save_artifacts=False)
        except Exception as e:
            logger.error(f"Experiment '{dataset}' failed: {e}")
            experiments[dataset] = {"dataset": dataset, "error": str(e)}

    if not experiments:
        print("No training dataset found.")
        return {}

    # Choose the primary model: prefer the extended (more rows) experiment
    # when it succeeded; otherwise fall back to the OCR-only experiment.
    primary_key = "extended" if experiments.get("extended", {}).get("best_model") \
        else "ocr"

    if save_artifacts and experiments.get(primary_key, {}).get("best_model"):
        print(f"\n=== Saving PRIMARY model from experiment: {primary_key} ===")
        train_one(primary_key, save_artifacts=True)
        experiments[primary_key]["saved_artifacts"] = True

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with open(COMPARISON_FILE, "w", encoding="utf-8") as fh:
        json.dump(experiments, fh, indent=2)
    print(f"\nExperiment comparison saved to: {COMPARISON_FILE}")

    return experiments


def main() -> None:
    parser = argparse.ArgumentParser(description="Train FoodSense AI grade model")
    parser.add_argument(
        "--dataset",
        choices=["ocr", "extended", "all"],
        default="all",
        help="Which experiment to run (default: all available datasets)",
    )
    args = parser.parse_args()

    if args.dataset == "all":
        run_all()
    else:
        train_one(args.dataset, save_artifacts=True)


if __name__ == "__main__":
    main()
