"""Tune, compare, select and persist. Used by both the CLI and the notebook."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import optuna
import yaml
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import TimeSeriesSplit

from . import evaluate
from .data import Dataset, load, temporal_split
from .drift import reference_bins
from .features import FEATURE_NAMES, RAW_COLUMNS
from .serving import CARD_FILE, load_model, sha256_of, sigmoid
from .trainers import TRAINERS, FittedModel, Trainer


@dataclass
class Config:
    data_path: str = "data/raw/creditcard.csv"
    artifacts_dir: str = "artifacts"
    test_fraction: float = 0.2
    cv_folds: int = 4
    seed: int = 42
    review_cost: float = 5.0
    ensemble_size: int = 3
    trials: dict[str, int] = field(default_factory=lambda: {name: 20 for name in TRAINERS})

    @classmethod
    def from_yaml(cls, path: str | Path, **overrides) -> "Config":
        return cls(**{**yaml.safe_load(Path(path).read_text()), **overrides})


@dataclass
class Candidate:
    """A tuned model family with its out-of-fold evidence and final fit."""

    name: str
    kind: str | None
    params: dict
    oof_rows: list[np.ndarray]
    oof_logits: list[np.ndarray]
    model: FittedModel
    a: float
    b: float

    def oof_probabilities(self) -> list[np.ndarray]:
        return [sigmoid(self.a * logits + self.b) for logits in self.oof_logits]

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        return sigmoid(self.a * np.asarray(self.model.score(features)) + self.b)


def prepare(config: Config) -> tuple[Dataset, Dataset]:
    return temporal_split(load(config.data_path), config.test_fraction)


def _folds(data: Dataset, folds: int):
    return list(TimeSeriesSplit(n_splits=folds).split(data.features))


def tune(trainer: Trainer, data: Dataset, trials: int, folds: int, seed: int) -> dict:
    """Maximise mean PR-AUC over expanding time windows."""
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    splits = _folds(data, folds)

    def objective(trial):
        params = trainer.suggest(trial)
        trial.set_user_attr("params", params)
        params = {**params, **getattr(trainer, "tuning_overrides", {})}
        scores = []
        for step, (train, valid) in enumerate(splits):
            model = trainer.fit(params, data.features[train], data.labels[train], seed)
            scores.append(average_precision_score(data.labels[valid], model.score(data.features[valid])))
            trial.report(float(np.mean(scores)), step)
            if trial.should_prune():
                raise optuna.TrialPruned
        return float(np.mean(scores))

    study = optuna.create_study(
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=seed),
        pruner=optuna.pruners.MedianPruner(n_startup_trials=5, n_warmup_steps=1),
    )
    study.optimize(objective, n_trials=trials, gc_after_trial=True)
    return study.best_trial.user_attrs["params"]


def fit_platt(logits: np.ndarray, labels: np.ndarray) -> tuple[float, float]:
    model = LogisticRegression(C=1e6, max_iter=1000).fit(logits.reshape(-1, 1), labels)
    return float(model.coef_[0, 0]), float(model.intercept_[0])


def compete(trainer: Trainer, data: Dataset, config: Config, params: dict | None = None) -> Candidate:
    params = params or tune(trainer, data, config.trials[trainer.name], config.cv_folds, config.seed)
    rows, logits = [], []
    for train, valid in _folds(data, config.cv_folds):
        model = trainer.fit(params, data.features[train], data.labels[train], config.seed)
        rows.append(valid)
        logits.append(np.asarray(model.score(data.features[valid]), dtype=float))
    a, b = fit_platt(np.concatenate(logits), data.labels[np.concatenate(rows)])
    final = trainer.fit(params, data.features, data.labels, config.seed)
    return Candidate(trainer.name, trainer.kind, params, rows, logits, final, a, b)


def fold_scores(members: list[Candidate], data: Dataset) -> list[float]:
    """PR-AUC per fold of the averaged probabilities (one member or many)."""
    per_member = [m.oof_probabilities() for m in members]
    return [
        float(average_precision_score(data.labels[rows], np.mean([p[i] for p in per_member], axis=0)))
        for i, rows in enumerate(members[0].oof_rows)
    ]


def select(candidates: list[Candidate], data: Dataset, ensemble_size: int) -> tuple[list[Candidate], dict]:
    """Pick the champion on cross-validation only. The test set stays unseen."""
    servable = sorted((c for c in candidates if c.kind), key=lambda c: -np.mean(fold_scores([c], data)))
    options = {c.name: [c] for c in servable}
    for size in range(2, min(ensemble_size, len(servable)) + 1):
        top = servable[:size]
        options["ensemble: " + " + ".join(c.name for c in top)] = top
    scores = {name: float(np.mean(fold_scores(members, data))) for name, members in options.items()}
    champion = max(scores, key=scores.get)
    return options[champion], scores


def choose_threshold(members: list[Candidate], data: Dataset, review_cost: float) -> float:
    rows = np.concatenate(members[0].oof_rows)
    probability = np.mean([np.concatenate(m.oof_probabilities()) for m in members], axis=0)
    return evaluate.best_threshold(data.labels[rows], probability, data.amounts[rows], review_cost)


def leaderboard(candidates: list[Candidate], trainval: Dataset, test: Dataset) -> list[dict]:
    rows = []
    for candidate in candidates:
        scores = fold_scores([candidate], trainval)
        probability = candidate.predict_proba(test.features)
        rows.append(
            {
                "model": candidate.name,
                "cv_pr_auc": float(np.mean(scores)),
                "cv_std": float(np.std(scores)),
                "test_pr_auc": float(average_precision_score(test.labels, probability)),
                "servable": candidate.kind is not None,
            }
        )
    return sorted(rows, key=lambda r: -r["cv_pr_auc"])


def save(
    champion: list[Candidate],
    candidates: list[Candidate],
    trainval: Dataset,
    test: Dataset,
    config: Config,
) -> dict:
    """Write artifacts, then reload them exactly as the API does and evaluate that."""
    directory = Path(config.artifacts_dir)
    directory.mkdir(parents=True, exist_ok=True)
    for stale in directory.glob("*"):
        if stale.is_file():  # the real-time guard keeps its own model in a sub-folder
            stale.unlink()

    members = []
    for candidate in champion:
        spec = candidate.model.save(directory)
        spec.update(name=candidate.name, kind=candidate.kind, a=candidate.a, b=candidate.b)
        spec["sha256"] = sha256_of(directory / spec["file"])
        members.append(spec)
    card = {"members": members}
    (directory / CARD_FILE).write_text(json.dumps(card), encoding="utf-8", newline="\n")

    ensemble, _ = load_model(directory)
    probability = ensemble.predict_proba(test.features)
    in_memory = np.mean([c.predict_proba(test.features) for c in champion], axis=0)
    if not np.allclose(probability, in_memory, atol=1e-4):
        raise RuntimeError("reloaded model does not reproduce the trained model")

    threshold = choose_threshold(champion, trainval, config.review_cost)
    importance = np.abs(ensemble.contributions(test.features[:4000])).mean(axis=0)
    version = hashlib.sha256("".join(m["sha256"] for m in members).encode()).hexdigest()[:12]
    card.update(
        version=version,
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        threshold=threshold,
        review_cost=config.review_cost,
        features=FEATURE_NAMES,
        inputs={
            name: {
                "min": float(column.min()),
                "median": float(np.median(column)),
                "max": float(column.max()),
            }
            for name, column in zip(RAW_COLUMNS, trainval.raw.T, strict=True)
        },
        metrics={
            "test": evaluate.summarise(test.labels, probability, test.amounts, threshold, config.review_cost),
            "leaderboard": leaderboard(candidates, trainval, test),
        },
        curves={
            "pr": evaluate.pr_curve(test.labels, probability),
            "thresholds": evaluate.threshold_table(
                test.labels, probability, test.amounts, config.review_cost
            ),
        },
        importance=dict(zip(FEATURE_NAMES, map(float, importance), strict=True)),
        drift_reference={
            name: reference_bins(column)
            for name, column in zip(FEATURE_NAMES, trainval.features.T, strict=True)
        },
        config={k: v for k, v in asdict(config).items() if k not in {"data_path", "artifacts_dir"}},
        params={c.name: c.params for c in champion},
    )
    (directory / CARD_FILE).write_text(json.dumps(card, indent=1), encoding="utf-8", newline="\n")
    _save_samples(directory, test, config.seed)
    return card


def _save_samples(directory: Path, test: Dataset, seed: int) -> None:
    """A few held-out transactions so the UI can be tried without real card data."""
    rng = np.random.default_rng(seed)
    picked = np.concatenate(
        [
            rng.choice(np.flatnonzero(test.labels == 1), 10, replace=False),
            rng.choice(np.flatnonzero(test.labels == 0), 20, replace=False),
        ]
    )
    samples = [
        {
            "label": int(test.labels[i]),
            "transaction": dict(zip(RAW_COLUMNS, map(float, test.raw[i]), strict=True)),
        }
        for i in rng.permutation(picked)
    ]
    (directory / "samples.json").write_text(json.dumps(samples), encoding="utf-8", newline="\n")


def run(config: Config, names: list[str] | None = None) -> dict:
    trainval, test = prepare(config)
    candidates = []
    for name in names or list(config.trials):
        candidates.append(compete(TRAINERS[name], trainval, config))
        print(f"{name}: cv PR-AUC {np.mean(fold_scores([candidates[-1]], trainval)):.4f}", flush=True)
    champion, _ = select(candidates, trainval, config.ensemble_size)
    return save(champion, candidates, trainval, test, config)
