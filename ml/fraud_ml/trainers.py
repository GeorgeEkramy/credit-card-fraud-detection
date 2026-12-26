"""Model families that compete during training.

Each trainer declares its own search space and returns a ``FittedModel``.
Adding a model means adding one class to ``TRAINERS`` (open/closed principle).
"""

import json
from pathlib import Path
from typing import ClassVar, Protocol

import numpy as np


class FittedModel(Protocol):
    def score(self, features: np.ndarray) -> np.ndarray:
        """Log-odds of fraud."""

    def save(self, directory: Path) -> dict:
        """Write a pickle-free artifact; return its ``file`` and any loader settings."""


class Trainer(Protocol):
    name: ClassVar[str]
    kind: ClassVar[str | None]  # serving loader; None means benchmark only

    def suggest(self, trial) -> dict: ...

    def fit(self, params: dict, features: np.ndarray, labels: np.ndarray, seed: int) -> FittedModel: ...


def _log_odds(probability: np.ndarray) -> np.ndarray:
    probability = np.clip(probability, 1e-7, 1 - 1e-7)
    return np.log(probability / (1 - probability))


class _LightGBMModel:
    def __init__(self, booster, name):
        self._booster, self._name = booster, name

    def score(self, features):
        return self._booster.predict(features, raw_score=True)

    def save(self, directory):
        file = f"{self._name}.txt"
        (directory / file).write_text(self._booster.model_to_string(), encoding="utf-8", newline="\n")
        return {"file": file}


class LightGBMTrainer:
    name = "lightgbm"
    kind = "lightgbm"

    def suggest(self, trial):
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 800, step=50),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 7, 127, log=True),
            "min_child_samples": trial.suggest_int("min_child_samples", 10, 200, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "reg_alpha": trial.suggest_float("reg_alpha", 1e-3, 10, log=True),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10, log=True),
            "scale_pos_weight": trial.suggest_float("scale_pos_weight", 1, 50, log=True),
        }

    def fit(self, params, features, labels, seed):
        import lightgbm as lgb

        options = {**params, "objective": "binary", "subsample_freq": 1, "seed": seed, "verbosity": -1}
        rounds = options.pop("n_estimators")
        booster = lgb.train(options, lgb.Dataset(features, label=labels), num_boost_round=rounds)
        return _LightGBMModel(booster, self.name)


class SmoteLightGBMTrainer(LightGBMTrainer):
    """SMOTE runs inside ``fit``, so synthetic rows never reach validation data."""

    name = "lightgbm_smote"

    def suggest(self, trial):
        params = super().suggest(trial)
        params.pop("scale_pos_weight")
        params["smote_ratio"] = trial.suggest_float("smote_ratio", 0.005, 0.2, log=True)
        return params

    def fit(self, params, features, labels, seed):
        from imblearn.over_sampling import SMOTE

        params = dict(params)
        current = labels.sum() / (len(labels) - labels.sum())
        ratio = max(params.pop("smote_ratio"), 1.01 * current)
        features, labels = SMOTE(sampling_strategy=ratio, random_state=seed).fit_resample(features, labels)
        return super().fit(params, features, labels, seed)


class _XGBoostModel:
    def __init__(self, booster):
        self._booster = booster

    def score(self, features):
        import xgboost as xgb

        return self._booster.predict(xgb.DMatrix(features), output_margin=True)

    def save(self, directory):
        self._booster.save_model(str(directory / "xgboost.json"))
        return {"file": "xgboost.json"}


class XGBoostTrainer:
    name = "xgboost"
    kind = "xgboost"

    def suggest(self, trial):
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 800, step=50),
            "eta": trial.suggest_float("eta", 0.01, 0.15, log=True),
            "max_depth": trial.suggest_int("max_depth", 3, 9),
            "min_child_weight": trial.suggest_float("min_child_weight", 0.5, 20, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "lambda": trial.suggest_float("lambda", 1e-2, 20, log=True),
            "gamma": trial.suggest_float("gamma", 1e-3, 5, log=True),
            "scale_pos_weight": trial.suggest_float("scale_pos_weight", 1, 50, log=True),
        }

    def fit(self, params, features, labels, seed):
        import xgboost as xgb

        options = {**params, "objective": "binary:logistic", "tree_method": "hist", "seed": seed}
        rounds = options.pop("n_estimators")
        data = xgb.DMatrix(features, label=labels)
        return _XGBoostModel(xgb.train(options, data, num_boost_round=rounds))


class _CatBoostModel:
    def __init__(self, model):
        self._model = model

    def score(self, features):
        return self._model.predict(features, prediction_type="RawFormulaVal")

    def save(self, directory):
        self._model.save_model(str(directory / "catboost.cbm"))
        return {"file": "catboost.cbm"}


class CatBoostTrainer:
    name = "catboost"
    kind = "catboost"

    def suggest(self, trial):
        return {
            "iterations": trial.suggest_int("iterations", 200, 600, step=50),
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.15, log=True),
            "depth": trial.suggest_int("depth", 4, 8),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1, 20, log=True),
            "scale_pos_weight": trial.suggest_float("scale_pos_weight", 1, 30, log=True),
        }

    def fit(self, params, features, labels, seed):
        from catboost import CatBoostClassifier

        model = CatBoostClassifier(**params, random_seed=seed, verbose=False, allow_writing_files=False)
        model.fit(features, labels)
        return _CatBoostModel(model)


class _NetworkEnsemble:
    """Average of several seeds, which removes most of a small network's variance."""

    def __init__(self, networks, baseline):
        self._networks, self._baseline = networks, baseline

    def module(self):
        import torch

        class Mean(torch.nn.Module):
            def __init__(self, networks):
                super().__init__()
                self.networks = torch.nn.ModuleList(networks)

            def forward(self, x):
                return torch.stack([network(x) for network in self.networks]).mean(dim=0)

        return Mean(self._networks).eval()

    def score(self, features):
        import torch

        with torch.no_grad():
            return self.module()(torch.tensor(features, dtype=torch.float32)).numpy().reshape(-1)

    def save(self, directory):
        from .neural import export_onnx

        export_onnx(self.module(), len(self._baseline), directory / "mlp.onnx")
        return {"file": "mlp.onnx", "baseline": [float(v) for v in self._baseline]}


class MLPTrainer:
    name = "neural_net"
    kind = "onnx"
    tuning_overrides: ClassVar[dict] = {"seeds": 1}  # the final fit averages three

    def suggest(self, trial):
        return {
            "width": trial.suggest_categorical("width", [64, 128, 256]),
            "dropout": trial.suggest_float("dropout", 0.05, 0.5),
            "epochs": trial.suggest_int("epochs", 10, 40, step=5),
            "learning_rate": trial.suggest_float("learning_rate", 3e-4, 1e-2, log=True),
            "weight_decay": trial.suggest_float("weight_decay", 1e-6, 1e-2, log=True),
            "pos_weight": trial.suggest_float("pos_weight", 1, 50, log=True),
        }

    def fit(self, params, features, labels, seed):
        import torch

        from .neural import build_mlp, fit_network

        targets = torch.tensor(labels, dtype=torch.float32).reshape(-1, 1)
        loss = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(params["pos_weight"]))
        networks = []
        for offset in range(params.get("seeds", 3)):
            torch.manual_seed(seed + offset)
            network = build_mlp(features, params["width"], params["dropout"])
            networks.append(
                fit_network(
                    network,
                    features,
                    targets,
                    loss,
                    epochs=params["epochs"],
                    learning_rate=params["learning_rate"],
                    weight_decay=params["weight_decay"],
                )
            )
        return _NetworkEnsemble(networks, features.mean(axis=0))


class _AutoencoderModel:
    def __init__(self, network, standardise, centre):
        self._network, self._standardise, self._centre = network, standardise, centre

    def score(self, features):
        import torch

        with torch.no_grad():
            scaled = self._standardise(torch.tensor(features, dtype=torch.float32))
            error = ((self._network(scaled) - scaled) ** 2).mean(dim=1).numpy()
        return np.log(error + 1e-9) - self._centre

    def save(self, directory):
        raise NotImplementedError("the autoencoder is a benchmark only")


class AutoencoderTrainer:
    """Learns what legitimate looks like and scores how badly a row reconstructs."""

    name = "autoencoder"
    kind = None

    def suggest(self, trial):
        return {
            "bottleneck": trial.suggest_int("bottleneck", 4, 20),
            "epochs": trial.suggest_int("epochs", 5, 25, step=5),
            "learning_rate": trial.suggest_float("learning_rate", 3e-4, 1e-2, log=True),
        }

    def fit(self, params, features, labels, seed):
        import torch
        from torch import nn

        from .neural import _Standardise, fit_network

        torch.manual_seed(seed)
        legitimate = features[labels == 0]
        standardise = _Standardise(legitimate)
        width, bottleneck = features.shape[1], params["bottleneck"]
        network = nn.Sequential(
            nn.Linear(width, 64),
            nn.SiLU(),
            nn.Linear(64, bottleneck),
            nn.SiLU(),
            nn.Linear(bottleneck, 64),
            nn.SiLU(),
            nn.Linear(64, width),
        )
        with torch.no_grad():
            scaled = standardise(torch.tensor(legitimate, dtype=torch.float32))
        network = fit_network(
            network,
            scaled.numpy(),
            scaled,
            nn.MSELoss(),
            epochs=params["epochs"],
            learning_rate=params["learning_rate"],
            weight_decay=1e-5,
        )
        model = _AutoencoderModel(network, standardise, centre=0.0)
        model._centre = float(np.quantile(model.score(legitimate), 0.999))
        return model


class _LogisticModel:
    def __init__(self, scaler, model):
        self._scaler, self._model = scaler, model

    def score(self, features):
        return self._model.decision_function(self._scaler.transform(features))

    def save(self, directory):
        spec = {
            "mean": self._scaler.mean_.tolist(),
            "scale": self._scaler.scale_.tolist(),
            "coef": self._model.coef_[0].tolist(),
            "intercept": float(self._model.intercept_[0]),
        }
        (directory / "logistic.json").write_text(json.dumps(spec), encoding="utf-8", newline="\n")
        return {"file": "logistic.json"}


class LogisticTrainer:
    """Interpretable baseline every other model has to beat."""

    name = "logistic"
    kind = "logistic"

    def suggest(self, trial):
        return {
            "C": trial.suggest_float("C", 1e-3, 10, log=True),
            "class_weight": trial.suggest_categorical("class_weight", [None, "balanced"]),
        }

    def fit(self, params, features, labels, seed):
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler

        scaler = StandardScaler().fit(features)
        model = LogisticRegression(**params, max_iter=2000, random_state=seed)
        model.fit(scaler.transform(features), labels)
        return _LogisticModel(scaler, model)


class _ForestModel:
    def __init__(self, model):
        self._model = model

    def score(self, features):
        return _log_odds(self._model.predict_proba(features)[:, 1])

    def save(self, directory):
        raise NotImplementedError("random forest needs pickle, so it is benchmark only")


class RandomForestTrainer:
    name = "random_forest"
    kind = None

    def suggest(self, trial):
        return {
            "max_depth": trial.suggest_int("max_depth", 8, 20),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 20, log=True),
            "max_features": trial.suggest_categorical("max_features", ["sqrt", 0.3]),
        }

    def fit(self, params, features, labels, seed):
        from sklearn.ensemble import RandomForestClassifier

        model = RandomForestClassifier(**params, n_estimators=150, n_jobs=-1, random_state=seed)
        return _ForestModel(model.fit(features, labels))


TRAINERS: dict[str, Trainer] = {
    trainer.name: trainer
    for trainer in (
        LogisticTrainer(),
        AutoencoderTrainer(),
        RandomForestTrainer(),
        LightGBMTrainer(),
        SmoteLightGBMTrainer(),
        XGBoostTrainer(),
        CatBoostTrainer(),
        MLPTrainer(),
    )
}
