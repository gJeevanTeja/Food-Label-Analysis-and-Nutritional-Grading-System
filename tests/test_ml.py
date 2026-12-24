"""
tests/test_ml.py — ML artifact and prediction tests (RF / SVM / XGBoost)
==========================================================================

Covers, with ACTUAL dataset rows and saved artifacts (no synthetic training
data, no accuracy claims — a passing test proves behaviour, not accuracy):

  1. the SVM pipeline trains successfully (on the real 20-row OCR dataset),
     including the small-dataset safeguards (no impossible folds, documented
     conservative configuration when tuning is infeasible);
  1b. the XGBoost pipeline trains successfully (same dataset, same
     safeguards, three-way record on identical rows);
  2. missing numerical values are handled (training + inference);
  3. feature names/order match the prediction service;
  4. the saved models can be loaded (including the XGBoost artifact and a
     save -> reload round trip);
  5. a sample input produces a grade from the supported label set (all
     three models);
  6. prediction output retains the expected schema (all three models) and
     each experimental model attaches its honesty warning;
  7. invalid inputs are handled safely; XGBoost selection, aliases and the
     Random-Forest fallback work;
  8. Flask API integration still works (request/response contract);
  9. the existing Random Forest artifact remains byte-identical;
 10. no target leakage during preprocessing or training (RF, SVM and
     XGBoost artifacts).

Run:  .\\venv\\Scripts\\python.exe -m pytest tests\\test_ml.py -q
"""

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from src.ml.feature_schema import ALL_FEATURES, EXCLUDE_COLUMNS, TARGET_COLUMN
from src.ml import predict_grade as pg
from src.ml.predict_grade import FoodGradePredictor, ModelNotAvailable
from src.ml.train_svm import (
    SVM_METADATA_FILE,
    SVM_MODEL_FILE,
    prepare_data,
    run_experiment,
)

# The XGBoost training module needs the optional `xgboost` package; the
# Random Forest / SVM tests must keep working without it.
try:
    from src.ml import train_xgboost as txg
    HAS_XGBOOST = True
except Exception:      # pragma: no cover - depends on optional dependency
    txg = None
    HAS_XGBOOST = False

requires_xgboost = pytest.mark.skipif(
    not HAS_XGBOOST, reason="xgboost is not installed in this environment")

BASE_DIR = Path(__file__).resolve().parents[1]
OCR_CSV = BASE_DIR / "data" / "processed" / "ml_dataset.csv"
EXTENDED_CSV = BASE_DIR / "data" / "processed" / "extended_ml_dataset.csv"

RF_MODEL_FILE = BASE_DIR / "models" / "food_grade_model.joblib"
RF_LABEL_FILE = BASE_DIR / "models" / "grade_label_encoder.joblib"
RF_FEATURE_FILE = BASE_DIR / "models" / "feature_list.joblib"
XGB_MODEL_FILE = BASE_DIR / "models" / "food_grade_xgboost_pipeline.joblib"
XGB_METADATA_FILE = BASE_DIR / "models" / "xgboost_model_metadata.json"

SUPPORTED_GRADES = {"A", "B", "C", "D", "F"}

# SHA256 hashes captured BEFORE any SVM work was started. If an intentional,
# reviewed Random Forest retraining changes these files, update the hashes
# together with models/model_metadata.json in the same commit.
PRESERVED_HASHES = {
    "models/food_grade_model.joblib":
        "DA3DDB8086627D507DFD88C0F3CCB34C46439E1FC6817CDD30A15B6D3CCD60F5",
    "models/grade_label_encoder.joblib":
        "9B45B68D6239A9745B1A6C84AD7899202D5E570394364C86A139CA87AAE856E0",
    "models/feature_list.joblib":
        "17753184C531C42FFADA8854695D07E253A236C780E08DBD78D5FE134411AE90",
    "data/processed/ml_dataset.csv":
        "F0D16E7A292B592907A63B2CD3643262719BBC41453C6D0FDC8388B554E2922F",
}

# A real, complete row from ml_dataset.csv (row index 2) — used as the
# "sample input" so tests exercise genuine data, not invented values.
SAMPLE_FEATURES = {
    "energy_kj": 1996.0,
    "energy_kcal": 476.0,
    "fat_g": 19.0,
    "saturated_fat_g": 6.3,
    "carbohydrates_g": 66.0,
    "sugars_g": 27.0,
    "fiber_g": 5.2,
    "protein_g": 7.6,
    "salt_g": 0.49,
    "additive_count": 0,
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def ocr_df() -> pd.DataFrame:
    return pd.read_csv(OCR_CSV)


@pytest.fixture(scope="module")
def rf_predictor() -> FoodGradePredictor:
    predictor = FoodGradePredictor("random_forest")
    assert predictor.available, predictor.error
    return predictor


@pytest.fixture(scope="module")
def svm_predictor() -> FoodGradePredictor:
    predictor = FoodGradePredictor("svm")
    assert predictor.available, predictor.error
    assert predictor.is_svm, f"expected SVM artifact, got {predictor.model_name}"
    return predictor


@pytest.fixture(scope="module")
def xgb_predictor() -> FoodGradePredictor:
    if not HAS_XGBOOST:
        pytest.skip("xgboost is not installed in this environment")
    predictor = FoodGradePredictor("xgboost")
    assert predictor.available, predictor.error
    assert predictor.is_xgboost, \
        f"expected XGBoost artifact, got {predictor.model_name}"
    return predictor


@pytest.fixture(scope="module")
def flask_client():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


# ---------------------------------------------------------------------------
# 1. SVM pipeline trains successfully (real dataset, small-dataset safeguards)
# ---------------------------------------------------------------------------
def test_svm_pipeline_trains_on_real_dataset():
    record, pipeline = run_experiment("ocr", save_artifacts=False)

    # training produced real metrics for both models on the same test rows
    for key in ("accuracy", "balanced_accuracy", "f1_macro", "per_class",
                "confusion_matrix"):
        assert key in record["svm_test_metrics"], key
        assert key in record["rf_test_metrics"], key
    assert record["svm_test_metrics"]["n_test_samples"] == 5
    assert record["rf_test_metrics"]["n_test_samples"] == 5

    # fitted pipeline: imputer -> scaler -> classifier, ready to predict
    assert list(pipeline.named_steps) == ["imputer", "scaler", "classifier"]

    df = pd.read_csv(OCR_CSV)
    X = df[record["features"]].apply(pd.to_numeric, errors="coerce")
    preds = pipeline.predict(X.head(3))
    assert len(preds) == 3

    # small-dataset safeguards: classes D and F have a single example, so
    # stratified CV/tuning must be refused and documented, never forced
    assert record["min_class_count"] == 1
    assert record["cv_splits"] == 0
    assert record["cv_notes"], "the reason for skipping CV must be documented"
    tuning = record["svm_config"]["tuning"]
    assert tuning["performed"] is False
    assert tuning["reason"]
    assert record["singleton_classes"] == ["D", "F"]


# ---------------------------------------------------------------------------
# 1b. XGBoost pipeline trains successfully (same dataset + safeguards)
# ---------------------------------------------------------------------------
@requires_xgboost
def test_xgboost_pipeline_trains_on_real_dataset():
    record, pipeline = txg.run_experiment("ocr", save_artifacts=False)

    # the record contains measured three-way metrics on the same test rows
    for key in ("accuracy", "balanced_accuracy", "f1_macro", "per_class",
                "confusion_matrix"):
        for model in ("xgboost_test_metrics", "rf_test_metrics",
                      "svm_test_metrics"):
            assert key in record[model], f"{model}: {key}"
    assert record["xgboost_test_metrics"]["n_test_samples"] == 5
    assert record["rf_test_metrics"]["n_test_samples"] == 5
    assert record["svm_test_metrics"]["n_test_samples"] == 5

    # fitted pipeline: imputer -> classifier (trees need no scaler)
    assert list(pipeline.named_steps) == ["imputer", "classifier"]
    assert hasattr(pipeline.named_steps["classifier"], "predict_proba")

    df = pd.read_csv(OCR_CSV)
    X = df[record["features"]].apply(pd.to_numeric, errors="coerce")
    preds = pipeline.predict(X.head(3))
    assert len(preds) == 3
    assert set(preds) <= set(range(len(record["grade_classes"])))

    # small-dataset safeguards identical to the SVM: tuning/CV refused
    assert record["min_class_count"] == 1
    assert record["cv_splits"] == 0
    assert record["cv_notes"]
    tuning = record["xgboost_config"]["tuning"]
    assert tuning["performed"] is False
    assert tuning["reason"]

    # conservative documented defaults were used instead
    cfg = record["xgboost_config"]
    assert cfg["max_depth"] == 3
    assert cfg["n_estimators"] == 200
    assert cfg["learning_rate"] == 0.1
    # imbalance handling is documented (inverse-frequency sample weights)
    assert "sample weights" in cfg["class_imbalance_handling"]


# ---------------------------------------------------------------------------
# 2. Missing numerical values are handled (never replaced with invented numbers)
# ---------------------------------------------------------------------------
def test_missing_values_are_handled(ocr_df, rf_predictor, svm_predictor):
    # the real dataset does contain missing values
    features = [c for c in ocr_df.columns if c != TARGET_COLUMN]
    assert int(ocr_df[features].isna().sum().sum()) > 0

    # a row with almost everything missing still yields a valid grade
    result = rf_predictor.predict({"energy_kj": 271.96, "energy_kcal": 65.0})
    assert result["grade"] in SUPPORTED_GRADES
    assert result["feature_coverage"] < 0.5
    assert any("median imputation" in w for w in result["warnings"])

    # the saved SVM pipeline carries a fitted imputer (median learned at train)
    pipe = joblib.load(SVM_MODEL_FILE)
    imputer = pipe.named_steps["imputer"]
    assert hasattr(imputer, "statistics_")
    assert not np.isnan(imputer.statistics_).all()


# ---------------------------------------------------------------------------
# 3. Feature names and order match the prediction service
# ---------------------------------------------------------------------------
def test_feature_names_and_order_match_prediction_service(svm_predictor,
                                                           rf_predictor):
    meta = json.loads(SVM_METADATA_FILE.read_text(encoding="utf-8"))
    svm_features = meta["features"]

    # SVM metadata, loaded SVM predictor and the shared feature list agree
    assert svm_predictor.feature_columns == svm_features
    assert list(joblib.load(RF_FEATURE_FILE)) == svm_features
    assert rf_predictor.feature_columns == list(joblib.load(RF_FEATURE_FILE))

    # feature order matches the source CSV the model was trained on
    ext_cols = [c for c in pd.read_csv(EXTENDED_CSV, nrows=0).columns
                if c != TARGET_COLUMN and c not in EXCLUDE_COLUMNS]
    assert ext_cols == svm_features

    # every feature is a schema-known (raw or derived) feature
    assert set(svm_features) <= set(ALL_FEATURES)

    # the API's feature builder covers every column the model expects
    from src.ml.feature_schema import build_feature_row
    built = build_feature_row({"energy_kj": 100}, {"additive_count": 2})
    assert set(svm_features) <= set(built.keys())

    # prediction aligns by NAME, so input dict order is irrelevant
    ordered = {k: SAMPLE_FEATURES[k] for k in rf_predictor.feature_columns
               if k in SAMPLE_FEATURES}
    shuffled = dict(reversed(list(ordered.items())))
    r1 = rf_predictor.predict(ordered)
    r2 = rf_predictor.predict(shuffled)
    assert r1["grade"] == r2["grade"]
    assert r1["probabilities"] == r2["probabilities"]


# ---------------------------------------------------------------------------
# 4. The saved model can be loaded
# ---------------------------------------------------------------------------
def test_saved_models_load():
    pipe = joblib.load(SVM_MODEL_FILE)
    assert list(pipe.named_steps) == ["imputer", "scaler", "classifier"]
    assert hasattr(pipe.named_steps["classifier"], "predict_proba")

    assert SVM_METADATA_FILE.exists()
    meta = json.loads(SVM_METADATA_FILE.read_text(encoding="utf-8"))
    assert meta["model_name"] == "SVM"
    assert meta["grade_classes"] == ["A", "B", "C", "D", "F"]
    assert meta["svm_config"]["kernel"] == "rbf"

    rf_pipe = joblib.load(RF_MODEL_FILE)
    assert "classifier" in rf_pipe.named_steps

    for path in (SVM_MODEL_FILE, RF_MODEL_FILE, RF_LABEL_FILE,
                 RF_FEATURE_FILE):
        assert path.exists(), f"missing artifact: {path}"


# ---------------------------------------------------------------------------
# 4b. The saved XGBoost artifact loads (and survives a save/reload round trip)
# ---------------------------------------------------------------------------
@requires_xgboost
def test_xgboost_artifact_loads_and_roundtrips(tmp_path):
    pipe = joblib.load(XGB_MODEL_FILE)
    assert list(pipe.named_steps) == ["imputer", "classifier"]
    assert hasattr(pipe.named_steps["classifier"], "predict_proba")

    # the class is defined at a stable import path so the artifact can be
    # unpickled from anywhere (Flask service, tests, fresh processes)
    from src.ml.xgb_estimator import ImbalancedAwareXGBClassifier
    assert isinstance(pipe.named_steps["classifier"],
                      ImbalancedAwareXGBClassifier)

    assert XGB_METADATA_FILE.exists()
    meta = json.loads(XGB_METADATA_FILE.read_text(encoding="utf-8"))
    assert meta["model_name"] == "XGBoost"
    assert meta["grade_classes"] == ["A", "B", "C", "D", "F"]
    assert meta["xgboost_config"]["tuning"]       # tuning record present
    assert "softmax" in meta["probability_note"]

    # the XGBoost artifact shares the 17-feature extended feature set with
    # the deployed Random Forest, so the models are interchangeable
    assert meta["features"] == list(joblib.load(RF_FEATURE_FILE))

    # save -> reload round trip produces identical predictions
    df = pd.read_csv(EXTENDED_CSV)
    X = df[meta["features"]].apply(pd.to_numeric, errors="coerce").head(5)
    dump_path = tmp_path / "xgb_roundtrip.joblib"
    joblib.dump(pipe, dump_path)
    reloaded = joblib.load(dump_path)
    assert (reloaded.predict(X) == pipe.predict(X)).all()


# ---------------------------------------------------------------------------
# 5. A sample input produces a valid grade from the supported label set
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("model", ["random_forest", "svm", "xgboost"])
def test_sample_input_produces_valid_grade(model):
    if model == "xgboost" and not HAS_XGBOOST:
        pytest.skip("xgboost is not installed in this environment")
    predictor = FoodGradePredictor(model)
    assert predictor.available, predictor.error
    result = predictor.predict(SAMPLE_FEATURES)
    assert result["grade"] in SUPPORTED_GRADES
    assert result["grade"] in predictor.classes
    # probabilities (when present) are proper distributions
    if result["probabilities"]:
        assert set(result["probabilities"]) == set(predictor.classes)
        assert abs(sum(result["probabilities"].values()) - 1.0) <= 0.01


# ---------------------------------------------------------------------------
# 6. Prediction output retains the expected schema
# ---------------------------------------------------------------------------
def test_prediction_output_schema(svm_predictor, rf_predictor, xgb_predictor):
    required = {
        "grade", "confidence", "confidence_percentage", "confidence_level",
        "probabilities", "warnings", "label_type", "feature_coverage",
        "features_supplied", "features_expected",
    }
    for predictor in (rf_predictor, svm_predictor, xgb_predictor):
        result = predictor.predict(SAMPLE_FEATURES)
        assert required <= set(result), required - set(result)
        # additive disclosure fields (never removed ones)
        assert result["model_name"]
        assert result["model_artifact"].endswith(".joblib")

        assert 0.0 <= result["confidence"] <= 1.0
        assert result["confidence_level"] in {"High", "Medium", "Low"}
        assert result["confidence_percentage"] == pytest.approx(
            result["confidence"] * 100, abs=0.02)
        assert abs(max(result["probabilities"].values())
                   - result["confidence"]) <= 0.0001
        assert isinstance(result["warnings"], list)
        assert all(isinstance(w, str) and w for w in result["warnings"])
        assert result["label_type"] in {
            "rule_based_label", "pseudo_label_rule_based", "unknown"}
        assert 0.0 <= result["feature_coverage"] <= 1.0

    # the SVM prediction must carry its calibration caveat
    svm_result = svm_predictor.predict(SAMPLE_FEATURES)
    assert any("calibration" in w for w in svm_result["warnings"])

    # the XGBoost prediction must carry its uncalibrated-probability caveat
    xgb_result = xgb_predictor.predict(SAMPLE_FEATURES)
    assert any("uncalibrated softmax" in w for w in xgb_result["warnings"])
    assert xgb_result["model_artifact"] == "food_grade_xgboost_pipeline.joblib"


# ---------------------------------------------------------------------------
# 7. Invalid inputs are handled safely
# ---------------------------------------------------------------------------
def test_invalid_inputs_are_handled_safely(rf_predictor):
    # non-numeric strings are coerced to NaN (never invented) and imputed
    result = rf_predictor.predict({"energy_kj": "abc", "fat_g": "???"})
    assert result["grade"] in SUPPORTED_GRADES
    assert result["features_supplied"] == 0

    # empty input is tolerated
    result = rf_predictor.predict({})
    assert result["grade"] in SUPPORTED_GRADES
    assert result["feature_coverage"] == 0.0

    # junk keys are ignored, never crash the predictor
    result = rf_predictor.predict({"unrelated": 1, "grade": "F"})
    assert result["grade"] in SUPPORTED_GRADES


def test_unavailable_model_raises(monkeypatch):
    monkeypatch.setattr(pg, "MODEL_FILE", Path("missing_rf_model.joblib"))
    monkeypatch.setattr(pg, "SVM_MODEL_FILE", Path("missing_svm_model.joblib"))
    predictor = FoodGradePredictor("random_forest")
    assert not predictor.available
    with pytest.raises(ModelNotAvailable):
        predictor.predict(SAMPLE_FEATURES)


# ---------------------------------------------------------------------------
# 7b. XGBoost selection, aliases, missing values and Random-Forest fallback
# ---------------------------------------------------------------------------
def test_model_name_resolution_includes_xgboost():
    assert pg.resolve_model_name("xgboost") == "xgboost"
    assert pg.resolve_model_name("XGB") == "xgboost"
    assert pg.resolve_model_name("gradient_boosting") == "xgboost"
    assert pg.resolve_model_name("random_forest") == "random_forest"
    assert pg.resolve_model_name("") == "random_forest"
    assert pg.resolve_model_name("not-a-model") == "random_forest"
    # the default model is unchanged by the XGBoost addition
    assert pg.DEFAULT_MODEL == "random_forest"


@requires_xgboost
def test_xgboost_missing_values_and_invalid_input(xgb_predictor):
    # a row with almost everything missing still yields a valid grade
    result = xgb_predictor.predict({"energy_kj": 271.96, "energy_kcal": 65.0})
    assert result["grade"] in SUPPORTED_GRADES
    assert result["feature_coverage"] < 0.5
    assert any("median imputation" in w for w in result["warnings"])

    # the saved XGBoost pipeline carries a fitted imputer (train medians)
    pipe = joblib.load(XGB_MODEL_FILE)
    imputer = pipe.named_steps["imputer"]
    assert hasattr(imputer, "statistics_")
    assert not np.isnan(imputer.statistics_).all()

    # non-numeric / empty input never crash the XGBoost path
    result = xgb_predictor.predict({"energy_kj": "abc", "fat_g": None})
    assert result["grade"] in SUPPORTED_GRADES
    assert result["features_supplied"] == 0
    result = xgb_predictor.predict({})
    assert result["feature_coverage"] == 0.0


def test_xgboost_falls_back_to_random_forest(monkeypatch):
    monkeypatch.setattr(pg, "XGB_MODEL_FILE", Path("missing_xgb_model.joblib"))
    predictor = FoodGradePredictor("xgboost")
    # fallback keeps the service alive and discloses what happened
    assert predictor.available, predictor.error
    assert predictor.model_artifact == "food_grade_model.joblib"
    assert predictor.is_xgboost is False
    result = predictor.predict(SAMPLE_FEATURES)
    assert result["grade"] in SUPPORTED_GRADES
    assert any("falling back" in w for w in result["warnings"])


# ---------------------------------------------------------------------------
# 8. Flask API integration continues to work
# ---------------------------------------------------------------------------
def test_api_analyze_valid_payload(flask_client):
    payload = {
        "energy_kj": 1996.0,
        "fat_g": 19.0,
        "saturated_fat_g": 6.3,
        "carbohydrates_g": 66.0,
        "sugars_g": 27.0,
        "protein_g": 7.6,
        "salt_g": 0.49,
        "additive_count": 0,
    }
    response = flask_client.post("/api/analyze", json=payload)
    assert response.status_code == 200
    body = response.get_json()
    assert body["success"] is True
    assert body["status"] == "success"
    prediction = body["prediction"]
    assert prediction["grade"] in SUPPORTED_GRADES
    # /api/analyze returns the predictor's raw output; the "status" field
    # exists only in the /api/analyze-image pipeline (never here)
    required = {
        "grade", "confidence", "confidence_percentage", "confidence_level",
        "probabilities", "warnings", "label_type", "feature_coverage",
    }
    assert required <= set(prediction)
    assert prediction["confidence_level"] in {"High", "Medium", "Low"}
    assert isinstance(prediction["probabilities"], dict)


def test_api_analyze_rejects_bad_payloads(flask_client):
    # missing feature
    response = flask_client.post("/api/analyze", json={"energy_kj": 100.0})
    assert response.status_code == 400
    assert "salt_g" in response.get_json()["missing_features"]

    # non-numeric value
    payload = {
        "energy_kj": "high", "fat_g": 1.0, "saturated_fat_g": 1.0,
        "carbohydrates_g": 1.0, "sugars_g": 1.0, "protein_g": 1.0,
        "salt_g": 1.0, "additive_count": 0,
    }
    response = flask_client.post("/api/analyze", json=payload)
    assert response.status_code == 400
    assert response.get_json()["invalid_features"] == ["energy_kj"]

    # non-JSON body
    response = flask_client.post("/api/analyze", data="not json",
                                 content_type="text/plain")
    assert response.status_code == 400


def test_api_health_still_serves(flask_client):
    response = flask_client.get("/health")
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# 9. The existing Random Forest artifact remains unchanged
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("relative_path", sorted(PRESERVED_HASHES))
def test_random_forest_artifact_unchanged(relative_path):
    path = BASE_DIR / relative_path
    assert path.exists(), f"preserved file missing: {relative_path}"
    digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    assert digest == PRESERVED_HASHES[relative_path], (
        f"{relative_path} changed. If this was an intentional, reviewed "
        f"Random Forest retraining, update PRESERVED_HASHES together with "
        f"models/model_metadata.json."
    )


# ---------------------------------------------------------------------------
# 10. No target leakage during preprocessing or training
# ---------------------------------------------------------------------------
def test_no_target_leakage():
    # (a) target and excluded columns are not model features
    meta = json.loads(SVM_METADATA_FILE.read_text(encoding="utf-8"))
    features = meta["features"]
    assert TARGET_COLUMN not in features
    assert not set(features) & set(EXCLUDE_COLUMNS)
    rf_features = list(joblib.load(RF_FEATURE_FILE))
    assert TARGET_COLUMN not in rf_features
    assert not set(rf_features) & set(EXCLUDE_COLUMNS)

    # (b) preprocessing lives inside the pipeline (fitted per fold / train)
    pipe = joblib.load(SVM_MODEL_FILE)
    assert list(pipe.named_steps) == ["imputer", "scaler", "classifier"]

    # (c) the fitted statistics derive from the TRAIN split only —
    #     recomputed here from the same seed/split. If the imputer or scaler
    #     had been fitted on the full dataset (leakage), these would differ.
    data = prepare_data("extended")
    X_train, X_test = data["X_train"], data["X_test"]
    assert X_train.index.intersection(X_test.index).empty, \
        "train and test indices must be disjoint"

    assert not X_train.isna().all().any(), \
        "unexpected all-NaN train column (test would need adjusting)"
    train_medians = np.nanmedian(X_train.to_numpy(dtype=float), axis=0)
    imputer_stats = pipe.named_steps["imputer"].statistics_
    assert np.allclose(train_medians, imputer_stats, equal_nan=True), \
        "imputer statistics must equal TRAIN-only medians (data leakage?)"

    scaler = pipe.named_steps["scaler"]
    imputed_train = pipe.named_steps["imputer"].transform(X_train)
    assert np.allclose(scaler.mean_, imputed_train.mean(axis=0)), \
        "scaler mean must equal TRAIN-only imputed mean (data leakage?)"
    std = imputed_train.std(axis=0, ddof=0)
    varying = std > 1e-12
    assert np.allclose(scaler.scale_[varying], std[varying]), \
        "scaler scale must equal TRAIN-only imputed std (data leakage?)"
    # constant training columns get scale_ = 1.0 from StandardScaler
    assert np.allclose(scaler.scale_[~varying], 1.0)

    # (d) the target was never seen during fit
    assert TARGET_COLUMN not in list(X_train.columns)

    # (e) the XGBoost artifact follows the same rules (when installed)
    if HAS_XGBOOST:
        xgb_meta = json.loads(XGB_METADATA_FILE.read_text(encoding="utf-8"))
        assert TARGET_COLUMN not in xgb_meta["features"]
        assert not set(xgb_meta["features"]) & set(EXCLUDE_COLUMNS)

        xgb_pipe = joblib.load(XGB_MODEL_FILE)
        assert list(xgb_pipe.named_steps) == ["imputer", "classifier"]
        xgb_imputer_stats = xgb_pipe.named_steps["imputer"].statistics_
        assert np.allclose(train_medians, xgb_imputer_stats, equal_nan=True), \
            "XGBoost imputer statistics must equal TRAIN-only medians (data leakage?)"
