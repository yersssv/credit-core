import json
import threading
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np

from scp.config import settings
from scp.scoring.features import FEATURES, sigmoid

MODEL_FILE = "credit_lgbm.txt"
META_FILE = "meta.json"


@dataclass
class Prediction:
    pd: float
    base_logit: float
    contributions: dict
    model_version: str


class CreditModel:
    def __init__(self, booster, meta):
        self.booster = booster
        self.meta = meta
        self.version = meta["model_version"]

    @classmethod
    def load(cls):
        model_path = settings.model_dir / MODEL_FILE
        meta_path = settings.model_dir / META_FILE
        if not model_path.exists() or not meta_path.exists():
            from scp.scoring.training import train
            train()
        booster = lgb.Booster(model_file=str(model_path))
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return cls(booster, meta)

    def predict(self, features):
        row = np.array([[features[name] for name in FEATURES]], dtype=float)
        contrib = self.booster.predict(row, pred_contrib=True)[0]
        base = float(contrib[-1])
        by_feature = {name: float(v) for name, v in zip(FEATURES, contrib[:-1])}
        logit = base + sum(by_feature.values())
        return Prediction(sigmoid(logit), base, by_feature, self.version)


_model = None
_lock = threading.Lock()


def get_model():
    global _model
    with _lock:
        if _model is None:
            _model = CreditModel.load()
        return _model


def reset_model_cache():
    global _model
    with _lock:
        _model = None
