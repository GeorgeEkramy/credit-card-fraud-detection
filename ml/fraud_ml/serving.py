"""Load trained artifacts and score transactions.

Only native model formats are read (never pickle), and every file is checked
against the SHA-256 recorded in the model card before it is parsed (OWASP A08).
New model families are added by registering a loader; nothing else changes.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

CARD_FILE = "model_card.json"


class ModelIntegrityError(RuntimeError):
    pass


class Member(Protocol):
    """One model inside the ensemble. Scores are log-odds."""

    def raw_score(self, features: np.ndarray) -> np.ndarray: ...

    def contributions(self, features: np.ndarray) -> np.ndarray:
        """Per-feature contributions to the log-odds."""


LOADERS: dict[str, Callable[[Path, dict], Member]] = {}


def register_loader(kind: str):
    def decorate(cls):
        LOADERS[kind] = cls
        return cls

    return decorate


@register_loader("lightgbm")
class LightGBMMember:
    def __init__(self, path: Path, spec: dict):
        import lightgbm as lgb

        self._booster = lgb.Booster(model_file=str(path))

    def raw_score(self, features):
        return self._booster.predict(features, raw_score=True, num_threads=1)

    def contributions(self, features):
        return self._booster.predict(features, pred_contrib=True, num_threads=1)[:, :-1]


@register_loader("xgboost")
class XGBoostMember:
    def __init__(self, path: Path, spec: dict):
        import xgboost as xgb

        self._xgb = xgb
        self._booster = xgb.Booster(params={"nthread": 1})
        self._booster.load_model(str(path))

    def raw_score(self, features):
        return self._booster.predict(self._xgb.DMatrix(features), output_margin=True)

    def contributions(self, features):
        return self._booster.predict(self._xgb.DMatrix(features), pred_contribs=True)[:, :-1]


@register_loader("catboost")
class CatBoostMember:
    def __init__(self, path: Path, spec: dict):
        import catboost

        self._catboost = catboost
        self._model = catboost.CatBoostClassifier()
        self._model.load_model(str(path))

    def raw_score(self, features):
        return self._model.predict(features, prediction_type="RawFormulaVal", thread_count=1)

    def contributions(self, features):
        pool = self._catboost.Pool(features)
        return self._model.get_feature_importance(pool, type="ShapValues", thread_count=1)[:, :-1]


@register_loader("onnx")
class OnnxMember:
    """Neural network. Explanations replace one feature at a time with its mean."""

    def __init__(self, path: Path, spec: dict):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self._session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self._baseline = np.asarray(spec["baseline"], dtype=np.float32)

    def raw_score(self, features):
        return self._session.run(None, {"features": features.astype(np.float32)})[0].reshape(-1)

    def contributions(self, features):
        rows, width = features.shape
        occluded = np.repeat(features, width, axis=0).astype(np.float32)
        columns = np.tile(np.arange(width), rows)
        occluded[np.arange(rows * width), columns] = self._baseline[columns]
        return self.raw_score(features)[:, None] - self.raw_score(occluded).reshape(rows, width)


@register_loader("logistic")
class LogisticMember:
    def __init__(self, path: Path, spec: dict):
        model = json.loads(path.read_text())
        self._mean, self._scale, self._coef = (
            np.asarray(model[key], dtype=float) for key in ("mean", "scale", "coef")
        )
        self._intercept = float(model["intercept"])

    def contributions(self, features):
        return (features - self._mean) / self._scale * self._coef

    def raw_score(self, features):
        return self.contributions(features).sum(axis=1) + self._intercept


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50, 50)))


@dataclass(frozen=True)
class CalibratedMember:
    """A member plus its Platt scaling ``sigmoid(a * log_odds + b)``."""

    member: Member
    a: float
    b: float

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        return sigmoid(self.a * np.asarray(self.member.raw_score(features)) + self.b)


class Ensemble:
    """Mean of calibrated probabilities. A single model is an ensemble of one."""

    def __init__(self, members: list[CalibratedMember]):
        if not members:
            raise ValueError("an ensemble needs at least one member")
        self.members = members

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        return np.mean([m.predict_proba(features) for m in self.members], axis=0)

    def contributions(self, features: np.ndarray) -> np.ndarray:
        return np.mean([m.a * np.asarray(m.member.contributions(features)) for m in self.members], axis=0)


def sha256_of(path: Path) -> str:
    # Line endings are normalised so a Windows checkout verifies like a Linux one.
    data = path.read_bytes()
    if path.suffix in {".txt", ".json"}:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def load_model(artifacts_dir: str | Path) -> tuple[Ensemble, dict]:
    directory = Path(artifacts_dir).resolve()
    card = json.loads((directory / CARD_FILE).read_text(encoding="utf-8"))
    members = []
    for spec in card["members"]:
        path = (directory / spec["file"]).resolve()
        if path.parent != directory:
            raise ModelIntegrityError(f"model file escapes artifacts dir: {spec['file']}")
        if sha256_of(path) != spec["sha256"]:
            raise ModelIntegrityError(f"checksum mismatch for {spec['file']}")
        members.append(CalibratedMember(LOADERS[spec["kind"]](path, spec), spec["a"], spec["b"]))
    return Ensemble(members), card
