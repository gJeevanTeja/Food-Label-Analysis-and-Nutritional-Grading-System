"""
evaluate_model.py — ML evaluation & report generation for FoodSense AI
======================================================================

Regenerates reports/ml_evaluation_report.md (and reports/model_metrics.json)
directly from the saved training artifacts, so every number in the report is
reproducible from the repository — nothing is hand-written.

What the report contains
------------------------
1. Experiment summary      — both experiments (OCR-only and extended), all four
                             classifiers, hold-out + cross-validation metrics.
2. Per-class metrics       — precision / recall / F1 / support derived from the
                             stored confusion matrices (no re-training needed).
3. Feature importance      — taken from the saved primary model (Random Forest
                             impurity-based importances).
4. Dataset coverage        — rows, label provenance, class balance and feature
                             missingness (why imputation is required).
5. Exploratory Nutri-Score — out-of-fold agreement between the project grader,
                             the ML model and the external `nutriscore` column
                             of food_products_500.csv. Explicitly exploratory:
                             different methodology, no class E in this project,
                             reported only to quantify the gap.
6. Limitations             — honest statement of what these numbers do NOT mean.

HONESTY NOTE: the training target is produced by this project's own rule-based
grader (pseudo-labelling for the 500-row subset). Accuracy therefore measures
"agreement with the project rules on held-out rows" — it is NOT real-world
nutritional correctness and is never reported as such.

Usage:
    python -m src.ml.evaluate_model
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[2]

MODEL_DIR = BASE_DIR / "models"
MODEL_FILE = MODEL_DIR / "food_grade_model.joblib"
FEATURE_FILE = MODEL_DIR / "feature_list.joblib"
METADATA_FILE = MODEL_DIR / "model_metadata.json"
COMPARISON_FILE = MODEL_DIR / "model_comparison.json"

OCR_CSV = BASE_DIR / "data" / "processed" / "ml_dataset.csv"
EXTENDED_CSV = BASE_DIR / "data" / "processed" / "extended_ml_dataset.csv"
FOOD500_CSV = (
    BASE_DIR / "data" / "raw" / "nutritional_data" / "food_products_500.csv"
)

REPORT_DIR = BASE_DIR / "reports"
REPORT_FILE = REPORT_DIR / "ml_evaluation_report.md"
METRICS_JSON = REPORT_DIR / "model_metrics.json"

RANDOM_STATE = 42
NUTRISCORE_CV_FOLDS = 5


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def load_json(path: Path, default=None):
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def per_class_metrics(confusion, class_names) -> list[dict]:
    """
    Derive per-class precision / recall / F1 / support from a confusion matrix.

    Rows = true class, columns = predicted class (scikit-learn convention).
    """
    cm = np.asarray(confusion, dtype=float)
    rows = []
    for i, name in enumerate(class_names):
        tp = cm[i, i]
        support = cm[i, :].sum()
        predicted = cm[:, i].sum()
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = (2 * precision * recall / (precision + recall)
              if (precision + recall) else 0.0)
        rows.append({
            "grade": name,
            "precision": round(float(precision), 4),
            "recall": round(float(recall), 4),
            "f1": round(float(f1), 4),
            "support": int(support),
        })
    return rows


def get_feature_importance() -> pd.DataFrame | None:
    """Impurity-based importances of the saved primary model (if available)."""
    if not (MODEL_FILE.exists() and FEATURE_FILE.exists()):
        return None
    try:
        model = joblib.load(MODEL_FILE)
        features = joblib.load(FEATURE_FILE)
        classifier = model.named_steps.get("classifier")
        if classifier is None or not hasattr(classifier, "feature_importances_"):
            return None
        importance = pd.DataFrame({
            "feature": list(features),
            "importance": classifier.feature_importances_,
        }).sort_values("importance", ascending=False)
        return importance
    except Exception as exc:                       # pragma: no cover
        print(f"Feature importance unavailable: {exc}")
        return None


def coverage_stats() -> dict:
    """Rows, label provenance, class balance and feature missingness."""
    stats = {"datasets": {}, "primary": None}

    for name, path in (("ocr", OCR_CSV), ("extended", EXTENDED_CSV)):
        if not path.exists():
            continue
        df = pd.read_csv(path)
        numeric = df.drop(columns=[c for c in ("grade", "label_source")
                                   if c in df.columns], errors="ignore")
        numeric = numeric.apply(pd.to_numeric, errors="coerce")
        missing_pct = (numeric.isna().mean() * 100).round(1)
        stats["datasets"][name] = {
            "file": str(path.name),
            "rows": int(len(df)),
            "grade_distribution": {
                str(k): int(v)
                for k, v in df["grade"].value_counts().sort_index().items()
            }
            if "grade" in df.columns else {},
            "label_source": {
                str(k): int(v)
                for k, v in df["label_source"].value_counts().items()
            }
            if "label_source" in df.columns else {},
            "missing_pct": {
                k: float(v) for k, v in missing_pct.items() if v > 0
            },
            "columns_fully_missing": [
                c for c in numeric.columns if numeric[c].isna().all()
            ],
        }

    if METADATA_FILE.exists():
        meta = load_json(METADATA_FILE, {})
        stats["primary"] = {
            "model": meta.get("model_name"),
            "dataset": meta.get("dataset"),
            "label_type": meta.get("label_type"),
            "rows": meta.get("total_rows"),
            "train_rows": meta.get("train_rows"),
            "test_rows": meta.get("test_rows"),
            "features": meta.get("features", []),
        }
    return stats


def nutriscore_agreement() -> dict | None:
    """
    EXPLORATORY ONLY: out-of-fold agreement between this project's labels,
    the ML model and the external `nutriscore` column (A-E).

    Method: 5-fold stratified cross-validation on the extended dataset using
    out-of-fold predictions, so no row is evaluated on itself. Rows are then
    matched by position with food_products_500.csv (the extended dataset is
    built as [20 OCR rows] + [500 rows in source order]).

    Honest caveats (also written into the report):
      - Nutri-Score (A-E) and this project's grade (A-F) use different
        methodologies; they are not interchangeable.
      - Class E does not exist in this project, so exact agreement can never
        reach 100%.
      - This measures agreement between two grading schemes, NOT correctness.
    """
    if not EXTENDED_CSV.exists() or not FOOD500_CSV.exists():
        return None

    ext = pd.read_csv(EXTENDED_CSV)
    src = pd.read_csv(FOOD500_CSV)

    if "label_source" not in ext.columns:
        return None

    ocr_rows = int((ext["label_source"] == "rule_based_ocr").sum())
    pseudo = ext[ext["label_source"] == "pseudo_rule_based_500"].reset_index(drop=True)
    if len(pseudo) != len(src) or ocr_rows != len(ext) - len(src):
        return {
            "available": False,
            "reason": "Row alignment between extended dataset and source CSV "
                      "could not be verified.",
        }

    feature_cols = [c for c in ext.columns
                    if c not in ("grade", "label_source")]
    X = pseudo[feature_cols].apply(pd.to_numeric, errors="coerce")
    y_project = pseudo["grade"].astype(str)

    # --- sanity check of the positional alignment -------------------------
    aligned = True
    for col in ("energy_kj", "fat_g", "salt_g"):
        if col in src.columns and col in feature_cols:
            left = pd.to_numeric(X[col], errors="coerce")
            right = pd.to_numeric(src[col], errors="coerce")
            if not np.allclose(left.fillna(-1), right.fillna(-1), atol=0.01):
                aligned = False
                break
    if not aligned:
        return {
            "available": False,
            "reason": "Feature values do not line up with the source CSV rows.",
        }

    # --- out-of-fold predictions (no row evaluated on its own training set) -
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import LabelEncoder

    encoder = LabelEncoder()
    y_enc = encoder.fit_transform(y_project)
    counts = y_project.value_counts()
    folds = max(2, min(NUTRISCORE_CV_FOLDS, int(counts.min())))

    pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("classifier", RandomForestClassifier(
            n_estimators=200, max_depth=8, random_state=RANDOM_STATE,
            class_weight="balanced")),
    ])
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=RANDOM_STATE)
    oof = cross_val_predict(pipe, X, y_enc, cv=cv)
    oof_labels = pd.Series(encoder.inverse_transform(oof))

    # --- compare with the external Nutri-Score ----------------------------
    valid = src["nutriscore"].astype(str).str.lower().isin(list("abcde"))
    nutri = src.loc[valid, "nutriscore"].astype(str).str.upper()
    ours_project = y_project[valid]
    ours_ml = oof_labels[valid]

    exact_project = float((ours_project.values == nutri.values).mean())
    exact_ml = float((ours_ml.values == nutri.values).mean())

    scale = {"A": 0, "B": 1, "C": 2, "D": 3, "E": 4, "F": 5}
    dist_project = np.array([abs(scale[p] - scale[n])
                             for p, n in zip(ours_project, nutri)])
    dist_ml = np.array([abs(scale[m] - scale[n])
                        for m, n in zip(ours_ml, nutri)])

    adjacent_project = float((dist_project <= 1).mean())
    adjacent_ml = float((dist_ml <= 1).mean())

    grade_cross = pd.crosstab(ours_project, nutri)

    return {
        "available": True,
        "valid_rows": int(valid.sum()),
        "excluded_rows": int((~valid).sum()),
        "cv_folds": folds,
        "method": f"{folds}-fold stratified cross-validation, out-of-fold predictions",
        "project_vs_nutriscore_exact": round(exact_project, 4),
        "ml_vs_nutriscore_exact": round(exact_ml, 4),
        "project_vs_nutriscore_adjacent": round(adjacent_project, 4),
        "ml_vs_nutriscore_adjacent": round(adjacent_ml, 4),
        "project_vs_nutriscore_mean_grade_distance": round(float(dist_project.mean()), 3),
        "ml_vs_nutriscore_mean_grade_distance": round(float(dist_ml.mean()), 3),
        "project_grade_vs_nutriscore": {
            str(idx): {str(col): int(val) for col, val in row.items()}
            for idx, row in grade_cross.iterrows()
        },
        "caveats": [
            "Nutri-Score (A-E) and this project's grade (A-F) use different "
            "methodologies; they are not interchangeable.",
            "This project has no class E, so exact agreement is structurally "
            "capped.",
            "Agreement between two grading schemes is NOT evidence that "
            "either one is correct.",
        ],
    }


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------
def _md_table(headers: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] + ["---:" ] * (len(headers) - 1)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(c) for c in row) + " |")
    return out


def write_report(comparison: dict, metadata: dict, importance,
                 coverage: dict, agreement: dict | None) -> None:
    lines: list[str] = []
    w = lines.append

    w("# ML Evaluation Report")
    w("")
    w("_Generated by `python -m src.ml.evaluate_model` from the saved training")
    w("artifacts (`models/model_comparison.json`, `models/model_metadata.json`,")
    w("`models/food_grade_model.joblib`). Every number below is reproducible._")
    w("")
    w("> **Honesty statement.** The training target `grade` is produced by this")
    w("> project's own rule-based grader — it is *pseudo-label*, not external")
    w("> ground truth and not Nutri-Score. Reported accuracy therefore means")
    w("> *agreement with the project rules on held-out rows*. It does **not**")
    w("> measure real nutritional correctness, and it is never presented as such.")
    w("")

    # ---------------------------------------------------------------- 1
    w("## 1. Experiments and model comparison")
    w("")
    if not comparison:
        w("_No training results found. Run `python -m src.ml.train_model` first._")
        w("")
    for key, exp in comparison.items():
        if not exp or exp.get("error"):
            w(f"### `{key}` — failed: {exp.get('error', 'unknown error')}")
            w("")
            continue
        w(f"### `{key}` — {exp.get('dataset_label', '')}")
        w("")
        w(f"- Rows: **{exp.get('rows')}** "
          f"(train {exp.get('train_rows')} / test {exp.get('test_rows')})")
        w(f"- Label type: `{exp.get('label_type')}`")
        w(f"- Features: {len(exp.get('features', []))}")
        w(f"- Classes: {', '.join(exp.get('grade_classes', []))}")
        w(f"- Smallest class: {exp.get('smallest_class_count')} sample(s)")
        w(f"- Cross-validation: "
          f"{exp.get('cv_splits')}-fold stratified (0 = skipped, dataset too small)")
        w(f"- Selected model: **{exp.get('best_model')}**")
        w("")

        w("Grade distribution:")
        w("")
        dist = exp.get("grade_distribution", {})
        lines.extend(_md_table(
            ["Grade", "Samples", "Share"],
            [[g, c, f"{100 * c / max(1, exp.get('rows', 1)):.1f}%"]
             for g, c in dist.items()],
        ))
        w("")

        w("All four classifiers (hold-out test set + CV on the train split):")
        w("")
        rows = []
        for name, res in exp.get("model_comparison", {}).items():
            if not res:
                rows.append([name, "FAILED", "-", "-", "-", "-", "-", "-"])
                continue
            cv = (f"{res['cv_accuracy_mean']:.4f} ± {res['cv_accuracy_std']:.4f}"
                  if res.get("cv_accuracy_mean") is not None
                  else "n/a (too small)")
            rows.append([
                name + (" **(selected)**" if name == exp.get("best_model") else ""),
                f"{res['accuracy']:.4f}",
                f"{res['precision_macro']:.4f}",
                f"{res['recall_macro']:.4f}",
                f"{res['f1_macro']:.4f}",
                f"{res['f1_weighted']:.4f}",
                cv,
                len(res.get("confusion_matrix", [])) and "yes" or "no",
            ])
        lines.extend(_md_table(
            ["Model", "Accuracy", "Precision (macro)", "Recall (macro)",
             "F1 (macro)", "F1 (weighted)", "CV accuracy", "Confusion matrix"],
            rows,
        ))
        w("")

        # confusion matrix + per-class metrics of the selected model
        cm = exp.get("confusion_matrix")
        classes = exp.get("grade_classes", [])
        if cm:
            w(f"Confusion matrix of **{exp.get('best_model')}** "
              f"(rows = true, columns = predicted):")
            w("")
            lines.extend(_md_table(["true \\ predicted"] + classes,
                                   [[classes[i]] + [str(v) for v in row]
                                    for i, row in enumerate(cm)]))
            w("")
            w("Per-class metrics derived from that matrix:")
            w("")
            pc = per_class_metrics(cm, classes)
            lines.extend(_md_table(
                ["Grade", "Precision", "Recall", "F1", "Support"],
                [[r["grade"], f"{r['precision']:.4f}", f"{r['recall']:.4f}",
                  f"{r['f1']:.4f}", r["support"]] for r in pc],
            ))
            w("")
            zero = [r["grade"] for r in pc if r["support"] == 0]
            if zero:
                w(f"- Classes absent from the test split: "
                  f"{', '.join(zero)} — no metric can be computed for them.")
                w("")

    # ---------------------------------------------------------------- 2
    w("## 2. Primary model")
    w("")
    if metadata:
        tm = metadata.get("test_metrics", {})
        w(f"- Model file: `models/food_grade_model.joblib`")
        w(f"- Algorithm: **{metadata.get('model_name')}** "
          f"on `{metadata.get('dataset')}` dataset")
        w(f"- Rows: {metadata.get('total_rows')} "
          f"(train {metadata.get('train_rows')} / test {metadata.get('test_rows')})")
        w(f"- Test accuracy: **{tm.get('accuracy', 'n/a')}**")
        w(f"- Test precision (macro): {tm.get('precision_macro', 'n/a')}")
        w(f"- Test recall (macro): {tm.get('recall_macro', 'n/a')}")
        w(f"- Test F1 (macro): {tm.get('f1_macro', 'n/a')}")
        w(f"- Label type: `{metadata.get('label_type')}`")
        w(f"- Features ({len(metadata.get('features', []))}): "
          + ", ".join(f"`{f}`" for f in metadata.get("features", [])))
        w("")
    else:
        w("_No primary model metadata found._")
        w("")

    # ---------------------------------------------------------------- 3
    w("## 3. Feature importance (primary model)")
    w("")
    if importance is not None and len(importance):
        top = importance.head(12)
        total = importance["importance"].sum()
        lines.extend(_md_table(
            ["Feature", "Importance", "Share"],
            [[f"`{r['feature']}`", f"{r['importance']:.4f}",
              f"{100 * r['importance'] / total:.1f}%"]
             for _, r in top.iterrows()],
        ))
        w("")
        w("_Importances are the Random Forest impurity-based importances of the_")
        w("_saved model; they describe the model, not causal nutrition science._")
        w("")
    else:
        w("_Feature importance is unavailable (model is not tree-based or the_")
        w("_artifacts are missing)._")
        w("")

    # ---------------------------------------------------------------- 4
    w("## 4. Dataset coverage")
    w("")
    for name, ds in coverage.get("datasets", {}).items():
        w(f"### `{name}` ({ds['file']})")
        w("")
        w(f"- Rows: **{ds['rows']}**")
        if ds.get("label_source"):
            w("- Label provenance: "
              + ", ".join(f"`{k}` = {v}" for k, v in ds["label_source"].items()))
        if ds.get("grade_distribution"):
            w("- Grade distribution: "
              + ", ".join(f"{g}={c}" for g, c in ds["grade_distribution"].items()))
        if ds.get("missing_pct"):
            w("- Features with missing values (percent):")
            for feature, pct in sorted(ds["missing_pct"].items(),
                                       key=lambda kv: -kv[1]):
                w(f"  - `{feature}`: {pct}%")
        if ds.get("columns_fully_missing"):
            w("- Dropped before training (100% missing): "
              + ", ".join(f"`{c}`" for c in ds["columns_fully_missing"]))
        w("")
    w("Missing values are imputed with the **training-set median** inside the")
    w("scikit-learn pipeline (fit on training folds only — no test leakage).")
    w("")

    # ---------------------------------------------------------------- 5
    w("## 5. Exploratory comparison with external Nutri-Score")
    w("")
    if agreement and agreement.get("available"):
        w(f"- Rows compared: **{agreement['valid_rows']}** "
          f"(excluded `unknown` / `not-applicable`: {agreement['excluded_rows']})")
        w(f"- Method: {agreement['method']} (no row is evaluated on itself)")
        w("")
        lines.extend(_md_table(
            ["Comparison", "Exact grade match", "Within ±1 grade",
             "Mean grade distance"],
            [
                ["Project rule grader vs Nutri-Score",
                 f"{agreement['project_vs_nutriscore_exact']:.1%}",
                 f"{agreement['project_vs_nutriscore_adjacent']:.1%}",
                 f"{agreement['project_vs_nutriscore_mean_grade_distance']}"],
                ["ML model vs Nutri-Score",
                 f"{agreement['ml_vs_nutriscore_exact']:.1%}",
                 f"{agreement['ml_vs_nutriscore_adjacent']:.1%}",
                 f"{agreement['ml_vs_nutriscore_mean_grade_distance']}"],
            ],
        ))
        w("")
        w("Cross-tabulation of project grade vs Nutri-Score:")
        w("")
        cross = agreement.get("project_grade_vs_nutriscore", {})
        if cross:
            nutri_cols = sorted({c for row in cross.values() for c in row})
            lines.extend(_md_table(
                ["project \\ nutriscore"] + nutri_cols,
                [[g] + [cross[g].get(c, 0) for c in nutri_cols]
                 for g in sorted(cross)],
            ))
            w("")
        w("**Caveats:**")
        for caveat in agreement.get("caveats", []):
            w(f"- {caveat}")
        w("")
    else:
        reason = (agreement or {}).get("reason", "datasets not available")
        w(f"_Skipped: {reason}_")
        w("")

    # ---------------------------------------------------------------- 6
    w("## 6. Limitations")
    w("")
    ocr_stats = coverage.get("datasets", {}).get("ocr", {})
    ext_stats = coverage.get("datasets", {}).get("extended", {})
    w(f"- OCR-only experiment: {ocr_stats.get('rows', 0)} rows, heavily "
      "imbalanced, no cross-validation possible — its accuracy is LOW and is "
      "reported as measured, not hidden.")
    w(f"- Extended experiment: {ext_stats.get('rows', 0)} rows of which 500 are "
      "pseudo-labelled by this project's own grader (see label provenance "
      "above); the model learns to approximate those rules.")
    w("- Accuracy is agreement with the project rules on held-out rows, NOT "
      "real-world nutritional correctness.")
    w("- No external, independently labelled dataset was available, so no "
      "external validity claim can be made.")
    w("- Several features contain missing values because OCR does not always "
      "read every nutrition field; imputation hides *which* fields were "
      "missing from the model (missingness indicators are documented but not "
      "used as features).")
    w("- Grade classes are imbalanced; macro metrics and per-class tables "
      "above show where the model fails (typically D/F).")
    w("- The ML grade is supplementary. The deterministic rule-based grader "
      "remains the primary result, and the UI always shows both plus whether "
      "they disagree.")
    w("- Not a medical or nutritional certification; informational prototype "
      "only.")
    w("")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")

    # machine-readable metrics alongside the markdown report
    payload = {
        "generated_by": "python -m src.ml.evaluate_model",
        "experiments": comparison,
        "primary_model": metadata,
        "feature_importance": (
            importance.to_dict(orient="records")
            if importance is not None else None
        ),
        "dataset_coverage": coverage,
        "nutriscore_agreement_exploratory": agreement,
    }
    with open(METRICS_JSON, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)

    print(f"Report written: {REPORT_FILE}")
    print(f"Metrics JSON:   {METRICS_JSON}")


def main() -> None:
    comparison = load_json(COMPARISON_FILE, {}) or {}
    metadata = load_json(METADATA_FILE, {}) or {}
    importance = get_feature_importance()
    coverage = coverage_stats()
    agreement = nutriscore_agreement()

    write_report(comparison, metadata, importance, coverage, agreement)

    if comparison:
        print("\nSummary")
        for key, exp in comparison.items():
            if exp and exp.get("best_model"):
                tm = exp.get("test_metrics", {})
                print(f"  {key:<10} rows={exp.get('rows'):<5} "
                      f"best={exp.get('best_model'):<18} "
                      f"acc={tm.get('accuracy')} "
                      f"f1={tm.get('f1_macro')}")
    if agreement and agreement.get("available"):
        print("\nExploratory Nutri-Score agreement")
        print(f"  rule grader exact: {agreement['project_vs_nutriscore_exact']:.1%} "
              f"(±1: {agreement['project_vs_nutriscore_adjacent']:.1%})")
        print(f"  ML model exact:    {agreement['ml_vs_nutriscore_exact']:.1%} "
              f"(±1: {agreement['ml_vs_nutriscore_adjacent']:.1%})")


if __name__ == "__main__":
    sys.exit(main())
