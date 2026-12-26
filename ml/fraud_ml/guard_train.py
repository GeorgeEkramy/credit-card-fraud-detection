"""Train the real-time guard on card histories.

python -m fraud_ml.guard_train --data data/raw/sparkov.parquet
"""

import argparse
import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from . import guard_features as g
from .guard_policy import Policy
from .pipeline import fit_platt
from .serving import sha256_of

PARAMS = {
    "objective": "binary",
    "metric": "average_precision",
    "num_leaves": 63,
    "learning_rate": 0.05,
    "min_child_samples": 100,
    "lambda_l2": 1.0,
    "feature_fraction": 0.9,
    "verbosity": -1,
}
# Kept beside the model so costs can be tried in the console: every fraud, every legitimate payment that any
# reasonable cost could flag, and a sample of the rest.
QUIET_BELOW, QUIET_SAMPLE = 0.001, 20_000


def build(frame: pd.DataFrame) -> np.ndarray:
    """One feature row per payment, from that card's earlier payments only.

    ``frame`` must be ordered by account, then time.
    """
    seconds = frame["ts"].to_numpy("datetime64[s]").astype("int64")
    amounts = frame["amount"].to_numpy(float)
    merchants = pd.factorize(frame["counterparty"])[0]  # equality is all the features need
    categories = frame["category"].map(g.category_code).to_numpy()
    rows = np.empty((len(frame), len(g.FEATURES)), dtype=np.float32)
    for block in frame.groupby("account", sort=False).indices.values():
        start, size = block[0], len(block)
        card = slice(start, start + size)
        times, spent, shops, kinds = seconds[card], amounts[card], merchants[card], categories[card]
        for i in range(size):
            past = g.History(times[:i], spent[:i], shops[:i], kinds[:i])
            rows[start + i] = g.features(past, times[i], spent[i], shops[i], kinds[i])
    return rows


def sample_for_costs(probability, amounts, labels, seed: int) -> dict:
    """The payments that decide the outcome, and a weighted sample of those that hardly ever matter."""
    rng = np.random.default_rng(seed)
    quiet = np.flatnonzero((labels == 0) & (probability < QUIET_BELOW))
    kept = np.flatnonzero((labels == 1) | (probability >= QUIET_BELOW))
    picked = rng.choice(quiet, min(QUIET_SAMPLE, len(quiet)), replace=False)
    rows = np.concatenate([kept, picked])
    weight = np.concatenate([np.ones(len(kept)), np.full(len(picked), len(quiet) / len(picked))])
    return {
        "probability": np.round(probability[rows], 6).tolist(),
        "amount": np.round(amounts[rows], 2).tolist(),
        "label": labels[rows].astype(int).tolist(),
        "weight": np.round(weight, 4).tolist(),
    }


def train(data: Path, output: Path, seed: int = 42) -> dict:
    import lightgbm as lgb

    frame = pd.read_parquet(
        data, columns=["ts", "account", "counterparty", "amount", "category", "label", "split"]
    )
    frame = frame.sort_values(["account", "ts"], kind="stable").reset_index(drop=True)
    rows = build(frame)
    labels, amounts = frame["label"].to_numpy(int), frame["amount"].to_numpy(float)
    train_rows, valid_rows, test_rows = (
        np.flatnonzero(frame["split"].to_numpy() == name) for name in ("train", "val", "test")
    )
    booster = lgb.train(
        PARAMS | {"seed": seed},
        lgb.Dataset(
            rows[train_rows], labels[train_rows], feature_name=g.FEATURES, categorical_feature=["category"]
        ),
        num_boost_round=1500,
        valid_sets=[lgb.Dataset(rows[valid_rows], labels[valid_rows], feature_name=g.FEATURES)],
        callbacks=[lgb.early_stopping(60, verbose=False)],
    )
    rounds = booster.best_iteration
    output.mkdir(parents=True, exist_ok=True)
    model_path = output / "model.txt"
    booster.save_model(model_path, num_iteration=rounds)

    reloaded = lgb.Booster(model_file=str(model_path))  # judge exactly what will be served
    a, b = fit_platt(reloaded.predict(rows[valid_rows], raw_score=True), labels[valid_rows])
    probability = 1 / (1 + np.exp(-(a * reloaded.predict(rows[test_rows], raw_score=True) + b)))

    sample = sample_for_costs(probability, amounts[test_rows], labels[test_rows], seed)
    with gzip.GzipFile(output / "sample.json.gz", "wb", mtime=0) as stream:  # mtime 0: same bytes each run
        stream.write(json.dumps(sample, separators=(",", ":")).encode())

    policy = Policy()
    test_labels, test_amounts = labels[test_rows], amounts[test_rows]
    outcome = policy.realised(policy.decide(probability, test_amounts), test_labels, test_amounts)
    card = {
        "version": sha256_of(model_path)[:12],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sha256": sha256_of(model_path),
        "features": g.FEATURES,
        "a": a,
        "b": b,
        "metrics": {
            "data": "simulated card histories (Sparkov), later period than training",
            "payments": len(test_rows),
            "frauds": int(test_labels.sum()),
            "pr_auc": float(average_precision_score(test_labels, probability)),
            "roc_auc": float(roc_auc_score(test_labels, probability)),
            "default_policy": outcome,
        },
    }
    (output / "card.json").write_text(json.dumps(card, indent=1), encoding="utf-8", newline="\n")
    return card["metrics"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the real-time guard")
    parser.add_argument("--data", type=Path, default=Path("data/raw/sparkov.parquet"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/guard"))
    args = parser.parse_args()
    print(json.dumps(train(args.data, args.output), indent=2))


if __name__ == "__main__":
    main()
