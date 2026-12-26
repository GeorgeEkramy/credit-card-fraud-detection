"""Train, calibrate and audit a repayment-risk model for any ``Table``."""

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve

from ..drift import psi, reference_bins
from ..pipeline import fit_platt
from ..serving import sha256_of
from .table import Table

PARAMS = {
    "objective": "binary",
    "metric": "auc",
    "num_leaves": 31,
    "learning_rate": 0.03,
    "min_child_samples": 100,
    "lambda_l2": 1.0,
    "feature_fraction": 0.85,
    "bagging_fraction": 0.85,
    "bagging_freq": 1,
    "verbosity": -1,
}


def measure(label: np.ndarray, probability: np.ndarray) -> dict:
    false_positive, true_positive, _ = roc_curve(label, probability)
    return {
        "rows": len(label),
        "bad": int(label.sum()),
        "base_rate": float(label.mean()),
        "roc_auc": float(roc_auc_score(label, probability)),
        "pr_auc": float(average_precision_score(label, probability)),
        "ks": float(np.max(true_positive - false_positive)),
        "brier": float(brier_score_loss(label, probability)),
    }


def calibration(label: np.ndarray, probability: np.ndarray, bins: int = 10) -> list[dict]:
    """Predicted against observed default rate, in equally filled bins."""
    order = np.argsort(probability, kind="stable")
    return [
        {
            "predicted": float(probability[rows].mean()),
            "observed": float(label[rows].mean()),
            "rows": len(rows),
        }
        for rows in np.array_split(order, bins)
        if len(rows)
    ]


def fairness(groups: dict, label: np.ndarray, probability: np.ndarray, threshold: float) -> dict:
    """What each group gets at one decision threshold: approval, errors and calibration."""
    report = {}
    for name, values in groups.items():
        report[name] = []
        for value in sorted(set(values.tolist())):
            rows = values == value
            bad, declined = label[rows] == 1, probability[rows] >= threshold
            report[name].append(
                {
                    "group": str(value),
                    "rows": int(rows.sum()),
                    "default_rate": float(bad.mean()),
                    "mean_probability": float(probability[rows].mean()),
                    "approval_rate": float((~declined).mean()),
                    # good borrowers turned away, and bad borrowers turned away
                    "false_decline_rate": float(declined[~bad].mean()) if (~bad).any() else None,
                    "caught_rate": float(declined[bad].mean()) if bad.any() else None,
                }
            )
    return report


def train(table: Table, output: Path, seed: int = 42, rounds: int = 3000) -> dict:
    import lightgbm as lgb

    names = [f.name for f in table.features]
    values = table.frame.to_numpy(np.float64)
    parts = {name: table.split == name for name in ("train", "val", "test")}
    choices = [f.name for f in table.features if f.kind == "choice"]

    def data(part: str):
        return lgb.Dataset(
            values[parts[part]],
            table.label[parts[part]],
            feature_name=names,
            categorical_feature=choices,
            free_raw_data=False,
        )

    params = PARAMS | {"seed": seed, "monotone_constraints": [f.monotone for f in table.features]}
    booster = lgb.train(
        params,
        data("train"),
        num_boost_round=rounds,
        valid_sets=[data("val")],
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )
    directory = output / table.key
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "model.txt"
    booster.save_model(path, num_iteration=booster.best_iteration)

    reloaded = lgb.Booster(model_file=str(path))  # judge exactly what will be served
    a, b = fit_platt(reloaded.predict(values[parts["val"]], raw_score=True), table.label[parts["val"]])
    probability = 1 / (1 + np.exp(-(a * reloaded.predict(values, raw_score=True) + b)))

    test_label, test_probability = table.label[parts["test"]], probability[parts["test"]]
    base_rate = float(table.label[parts["train"]].mean())
    card = {
        "key": table.key,
        "version": sha256_of(path)[:12],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sha256": sha256_of(path),
        "source": table.source,
        "target": table.target,
        "a": a,
        "b": b,
        "base_rate": base_rate,
        "features": [_describe(f, values[parts["train"], i]) for i, f in enumerate(table.features)],
        "metrics": measure(test_label, test_probability),
        "calibration": calibration(test_label, test_probability),
        "fairness": fairness(
            {k: v[parts["test"]] for k, v in table.groups.items()}, test_label, test_probability, base_rate
        ),
        "drift": _drift(table, probability, parts["train"]),
    }
    (directory / "card.json").write_text(json.dumps(card, indent=1), encoding="utf-8", newline="\n")
    return card


def _describe(feature, column: np.ndarray) -> dict:
    """Form defaults and the values worth trying when suggesting how to lower the risk."""
    known = column[~np.isnan(column)]
    if feature.kind == "choice":
        counts = np.bincount(known.astype(int), minlength=len(feature.choices))
        typical, grid = int(counts.argmax()), list(range(len(feature.choices)))
    else:
        typical = float(np.median(known))
        grid = sorted({float(v) for v in np.quantile(known, [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95])})
    return {
        "name": feature.name,
        "label": feature.label,
        "kind": feature.kind,
        "choices": list(feature.choices),
        "actionable": feature.actionable,
        "typical": typical,
        "grid": grid,
    }


def _drift(table: Table, probability: np.ndarray, train_rows: np.ndarray) -> list[dict]:
    """Year by year: did the scores move away from training, and does the model still rank well?"""
    if table.period is None:
        return []
    reference = reference_bins(probability[train_rows])
    report = []
    for year in sorted(set(table.period.tolist())):
        rows = table.period == year
        label = table.label[rows]
        report.append(
            {
                "period": int(year),
                "rows": int(rows.sum()),
                "default_rate": float(label.mean()),
                "mean_probability": float(probability[rows].mean()),
                "psi": psi(reference, probability[rows]),
                "roc_auc": float(roc_auc_score(label, probability[rows]))
                if 0 < label.sum() < len(label)
                else None,
                "part": sorted(set(table.split[rows].tolist())),
            }
        )
    return report
