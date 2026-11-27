import hashlib
import json
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import train_test_split

from scp.config import settings
from scp.scoring import synthetic
from scp.scoring.features import FEATURES, MONOTONE
from scp.scoring.model import META_FILE, MODEL_FILE

PARAMS = {
    "objective": "binary",
    "learning_rate": 0.04,
    "num_leaves": 15,
    "min_data_in_leaf": 80,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 5.0,
    "verbosity": -1,
    "seed": 42,
    "monotone_constraints": [MONOTONE[f] for f in FEATURES],
    "monotone_constraints_method": "advanced",
}


def ks_statistic(y_true, y_score):
    fpr, tpr, _ = roc_curve(y_true, y_score)
    return float(np.max(tpr - fpr))


def calibration_table(y_true, y_prob, bins=10):
    order = np.argsort(y_prob)
    rows = []
    for chunk in np.array_split(order, bins):
        rows.append({
            "n": int(len(chunk)),
            "mean_predicted_pd": round(float(np.mean(y_prob[chunk])), 4),
            "observed_default_rate": round(float(np.mean(y_true[chunk])), 4),
        })
    return rows


def train(n=None, seed=42):
    n = n or settings.train_rows
    df = synthetic.generate(n=n, seed=seed)
    X, y = df[FEATURES], df["default"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)
    X_train, X_val, y_train, y_val = train_test_split(X_train, y_train, test_size=0.2, random_state=seed, stratify=y_train)

    train_set = lgb.Dataset(X_train, y_train)
    val_set = lgb.Dataset(X_val, y_val, reference=train_set)
    booster = lgb.train(PARAMS, train_set, num_boost_round=600, valid_sets=[val_set],
                        callbacks=[lgb.early_stopping(40, verbose=False)])

    proba = booster.predict(X_test, num_iteration=booster.best_iteration)
    metrics = {
        "auc": round(float(roc_auc_score(y_test, proba)), 4),
        "ks": round(ks_statistic(y_test, proba), 4),
        "brier": round(float(brier_score_loss(y_test, proba)), 4),
        "base_default_rate": round(float(y.mean()), 4),
        "test_rows": int(len(y_test)),
        "calibration_deciles": calibration_table(y_test.to_numpy(), proba),
        "note": "Computed on SYNTHETIC data. Demonstrates the pipeline, says nothing about real-world performance.",
    }

    settings.model_dir.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(settings.model_dir / MODEL_FILE), num_iteration=booster.best_iteration)
    now = datetime.now(timezone.utc)
    meta = {
        "model_version": f"lgbm-synthetic-{now:%Y%m%d}",
        "trained_at": now.isoformat(timespec="seconds"),
        "features": FEATURES,
        "monotone_constraints": MONOTONE,
        "rows": int(n),
        "seed": seed,
        "data_fingerprint": hashlib.sha256(df.round(6).to_csv(index=False).encode()).hexdigest()[:16],
        "metrics": metrics,
    }
    (settings.model_dir / META_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


if __name__ == "__main__":
    print(json.dumps(train()["metrics"], ensure_ascii=False, indent=2))
