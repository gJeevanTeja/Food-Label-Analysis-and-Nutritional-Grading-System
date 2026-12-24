"""
xgb_estimator.py — custom XGBoost estimator for FoodSense AI
=============================================================

`ImbalancedAwareXGBClassifier` is a thin `XGBClassifier` subclass that
applies inverse-frequency SAMPLE WEIGHTS computed from the labels of each
individual `fit()` call.

Why this class lives in its own module (and not inside train_xgboost.py):
    joblib/pickle serializes the class by its import path
    (`src.ml.xgb_estimator.ImbalancedAwareXGBClassifier`). A class defined
    inside a module that is executed as `python -m src.ml.train_xgboost`
    would be recorded as `__main__.ImbalancedAwareXGBClassifier`, and the
    saved artifact could not be loaded by the Flask service or tests. A
    stable module path makes `models/food_grade_xgboost_pipeline.joblib`
    loadable from anywhere.

Imbalance handling rationale:
    `scale_pos_weight` only exists for binary objectives, and rare grades
    (D, F) must not be dropped. Computing the weights inside `fit()` means
    every CV/tuning fold receives weights derived solely from its own
    training rows — no validation or test label ever influences the weights
    used to fit a model (leak-free by construction).

        weight(c) = n_fit_samples / (n_classes * n_samples_in_class)

Importing this module requires the optional `xgboost` dependency; the
prediction service never imports it directly (only joblib does, when an
XGBoost artifact is actually loaded), so Random Forest / SVM serving keeps
working without xgboost installed.
"""

import numpy as np
from xgboost import XGBClassifier


class ImbalancedAwareXGBClassifier(XGBClassifier):
    """
    XGBClassifier with per-fit inverse-frequency sample weights.

    An explicitly passed `sample_weight` is respected and never overridden.
    """

    def fit(self, X, y, **kwargs):          # noqa: N802 (sklearn API)
        y_arr = np.asarray(y)
        classes, counts = np.unique(y_arr, return_counts=True)
        if len(classes) > 1 and "sample_weight" not in kwargs:
            n_samples = len(y_arr)
            n_classes = len(classes)
            weight_of = {
                c: n_samples / (n_classes * int(cnt))
                for c, cnt in zip(classes, counts)
            }
            kwargs["sample_weight"] = np.asarray(
                [weight_of[v] for v in y_arr], dtype=float
            )
        return super().fit(X, y, **kwargs)
