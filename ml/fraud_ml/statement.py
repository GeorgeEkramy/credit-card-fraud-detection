"""The model behind "Check my statement": it reads only what every bank or card statement has.

Each payment is compared with the rest of the same statement, before and after it, so currency and income do
not matter and a burst of fraud shows even at its first payment.
It runs in the browser (``frontend/src/check/engine.ts``), which builds the same features; ``train`` measures
that code, not this one.

    python -m fraud_ml.statement            # needs data/raw/sparkov.parquet and Node
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess  # nosec B404
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score

FEATURES = [
    "amount_ratio",
    "amount_rank",
    "amount_z",
    "merchant_count",
    "merchant_ratio",
    "count_around_day",
    "spend_around_day",
    "large_around_two_days",
    "small_around_day",
    "hours_to_nearest",
    "hour",
    "repeat",
    "count_before_day",
    "spend_before_day",
    "large_before_two_days",
    "large_around_week",
    "weekday",
]
DAY = 86_400
MIN_PAYMENTS = 10  # fewer and there is no "usual" to compare with
ENGINE_DIR = Path("frontend")


def merchant_key(description: str) -> str:
    """'AMZN Mktp US*2K4AB1' and 'AMZN Mktp US*9Z8CD2' are the same merchant."""
    words = re.findall(r"[^\W_]+", description.lower())
    return " ".join([w for w in words if not any(c.isdigit() for c in w)][:3]) or description.lower()


def statement_features(seconds, amounts, merchants, has_time: bool) -> np.ndarray:
    """Features for one statement, rows ordered by time. Amounts are positive spending."""
    seconds, amounts = np.asarray(seconds, dtype=float), np.asarray(amounts, dtype=float)
    size = len(amounts)
    index = np.arange(size)
    median = np.median(amounts)
    logs = np.log(amounts)
    centre = np.median(logs)
    spread = np.median(np.abs(logs - centre))
    codes = pd.factorize(np.asarray(merchants, dtype=object))[0]
    merchant_median = pd.Series(amounts).groupby(codes).transform("median").to_numpy()

    running = lambda values: np.concatenate([[0.0], np.cumsum(values)])  # noqa: E731

    def window(hours):  # rows closer than this many hours, before or after
        return (
            np.searchsorted(seconds, seconds - hours * 3600, side="right"),
            np.searchsorted(seconds, seconds + hours * 3600, side="left"),
        )

    def around(values, hours):  # total over the other rows in the window
        low, high = window(hours)
        total = running(values)
        return total[high] - total[low] - values

    def before(values, hours):
        total = running(values)
        return total[index] - total[window(hours)[0]]

    ones = np.ones(size)
    large = (amounts > 3 * median).astype(float)
    small = (amounts < 0.2 * median).astype(float)
    three_days = window(72)[0]
    repeat = np.zeros(size)
    for i in range(size):
        earlier = slice(three_days[i], i)
        repeat[i] = np.any((codes[earlier] == codes[i]) & (np.abs(amounts[earlier] - amounts[i]) < 0.005))
    nearest = np.full(size, np.nan)
    if size > 1:
        gaps = np.diff(seconds) / 3600
        nearest = np.log1p(np.minimum(np.r_[np.inf, gaps], np.r_[gaps, np.inf]))
    hour = np.floor(seconds % DAY / 3600) if has_time else np.full(size, np.nan)

    return np.column_stack(
        [
            np.log(amounts / median),
            np.searchsorted(np.sort(amounts), amounts, side="right") / size,
            (logs - centre) / (1.4826 * spread + 0.1),
            np.minimum(np.bincount(codes)[codes], 20),
            np.log(amounts / merchant_median),
            around(ones, 24),
            np.log1p(around(amounts, 24) / median),
            around(large, 48),
            around(small, 24),
            nearest,
            hour,
            repeat,
            before(ones, 24),
            np.log1p(before(amounts, 24) / median),
            before(large, 48),
            around(large, 168),
            (seconds // DAY + 4) % 7,  # 0 = Sunday
        ]
    )


def statements(frame: pd.DataFrame, seed: int):
    """Cut each account's history into uploads of one to three months. A third lose the time of day."""
    rng = np.random.default_rng(seed)
    for _, history in frame.groupby("account", sort=True):
        history = history.sort_values("ts", kind="stable")
        seconds = history["ts"].to_numpy("datetime64[s]").astype("int64")
        start = 0
        while start < len(history):
            end = int(np.searchsorted(seconds, seconds[start] + rng.integers(30, 91) * DAY))
            if end - start >= MIN_PAYMENTS:
                part, when = history.iloc[start:end], seconds[start:end]
                has_time = bool(rng.random() > 0.33)
                if not has_time:  # banks often give a date only, in no particular order within the day
                    when = when - when % DAY
                    order = np.lexsort((rng.random(len(when)), when))
                    part, when = part.iloc[order], when[order]
                yield part, when, has_time
            start = end


def build(frame: pd.DataFrame, seed: int):
    features, labels, windows = [], [], []
    for part, seconds, has_time in statements(frame, seed):
        merchants = [merchant_key(name) for name in part["counterparty"]]
        amounts = part["amount"].to_numpy(float)
        features.append(statement_features(seconds, amounts, merchants, has_time))
        labels.append(part["label"].to_numpy(int))
        windows.append(
            {
                "hasTime": has_time,
                "payments": [
                    [int(s), float(a), m]
                    for s, a, m in zip(seconds, amounts, part["counterparty"], strict=True)
                ],
            }
        )
    return np.vstack(features), np.concatenate(labels), windows


def compact(tree: dict) -> list:
    """LightGBM's nested dump as a flat list: a leaf is [value], a split is
    [feature, threshold, missing, default_left, left, right, value]."""
    nodes: list = []
    missing = {"None": 0, "NaN": 1, "Zero": 2}

    def visit(node):
        position = len(nodes)
        if "leaf_value" in node:
            nodes.append([round(node["leaf_value"], 7)])
            return position
        nodes.append(None)
        nodes[position] = [
            node["split_feature"],
            node["threshold"],
            missing[node["missing_type"]],
            int(node["default_left"]),
            visit(node["left_child"]),
            visit(node["right_child"]),
            round(node["internal_value"], 7),
        ]
        return position

    visit(tree["tree_structure"])
    return nodes


def run_engine(model_path: Path, windows: list) -> list[dict]:
    """Score statements with the code the browser runs."""
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "windows.json", Path(folder) / "results.json"
        source.write_text(json.dumps(windows), encoding="utf-8")
        node = shutil.which("node")
        if node is None:
            raise RuntimeError("Node 24 is needed to check the browser engine")
        # Safe: our own script, run on files written just above. No user input reaches the command.
        subprocess.run(  # noqa: S603  # nosec B603
            [node, "scripts/evaluate-checker.ts", str(model_path.resolve()), str(source), str(target)],
            cwd=ENGINE_DIR,
            check=True,
        )
        return json.loads(target.read_text(encoding="utf-8"))


def measure(labels, flagged) -> dict:
    caught = int((flagged & (labels == 1)).sum())
    return {
        "recall": caught / int(labels.sum()),
        "precision": caught / max(int(flagged.sum()), 1),
        "flagged_per_100": 100 * float(flagged.mean()),
    }


def train(data: Path, output: Path, seed: int = 42) -> dict:
    import lightgbm as lgb

    frame = pd.read_parquet(data, columns=["ts", "account", "counterparty", "amount", "label", "split"])
    frame = frame[frame["amount"] > 0]
    parts = {name: build(frame[frame["split"] == name], seed) for name in ("train", "val", "test")}
    features, labels, _ = parts["train"]
    valid_features, valid_labels, _ = parts["val"]
    booster = lgb.train(
        {
            "objective": "binary",
            "metric": "average_precision",
            "learning_rate": 0.08,
            "num_leaves": 31,
            "min_child_samples": 100,
            "lambda_l2": 1.0,
            "feature_fraction": 0.9,
            "seed": seed,
            "verbosity": -1,
        },
        lgb.Dataset(features, labels, feature_name=FEATURES),
        num_boost_round=400,
        valid_sets=[lgb.Dataset(valid_features, valid_labels, feature_name=FEATURES)],
        callbacks=[lgb.early_stopping(30, verbose=False)],
    )
    probability = booster.predict(valid_features)
    precision, recall, thresholds = precision_recall_curve(valid_labels, probability)

    def best_threshold(recall_weight):  # F-score: recall counts this many times as much as precision
        b = recall_weight**2
        score = (1 + b) * precision[:-1] * recall[:-1] / (b * precision[:-1] + recall[:-1] + 1e-12)
        return float(thresholds[int(np.argmax(score))])

    trees = [compact(t) for t in booster.dump_model(num_iteration=booster.best_iteration)["tree_info"]]
    model = {
        "version": hashlib.sha256(json.dumps(trees).encode()).hexdigest()[:12],
        "features": FEATURES,
        "threshold": best_threshold(2),  # shown to the user: missing fraud is worse than a false alarm
        "urgent": best_threshold(1),
        "trees": trees,
    }
    output.mkdir(parents=True, exist_ok=True)
    path = output / "model.json"
    path.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8", newline="\n")

    test_features, test_labels, windows = parts["test"]
    results = run_engine(path, windows)
    scored = np.concatenate([r["probability"] for r in results])
    expected = booster.predict(test_features, num_iteration=booster.best_iteration)
    if not np.allclose(scored, expected, atol=1e-4):
        raise RuntimeError(
            f"the browser engine disagrees with training on {(np.abs(scored - expected) > 1e-4).sum()} rows"
        )
    by_model = scored >= model["threshold"]
    urgent = scored >= model["urgent"]
    by_rules = np.concatenate([r["rule"] for r in results]).astype(bool)
    model["metrics"] = {
        "data": "simulated card histories (Sparkov), later period than training",
        "payments": len(test_labels),
        "frauds": int(test_labels.sum()),
        "statements": len(windows),
        "pr_auc": float(average_precision_score(test_labels, scored)),
        "roc_auc": float(roc_auc_score(test_labels, scored)),
        "urgent": measure(test_labels, urgent),
        "model": measure(test_labels, by_model),
        "shown": measure(test_labels, by_model | by_rules),
    }
    path.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8", newline="\n")

    # A few whole statements with expected results, so a unit test notices if the two ever drift apart.
    sample = [next(i for i, w in enumerate(windows) if w["hasTime"] is flag) for flag in (True, False)]
    offsets = np.cumsum([0] + [len(w["payments"]) for w in windows])
    fixture = [
        windows[i] | {"probability": [round(float(p), 6) for p in expected[offsets[i] : offsets[i + 1]]]}
        for i in sample
    ]
    (output / "parity.json").write_text(
        json.dumps(fixture, separators=(",", ":")), encoding="utf-8", newline="\n"
    )
    return model["metrics"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the statement checker")
    parser.add_argument("--data", type=Path, default=Path("data/raw/sparkov.parquet"))
    parser.add_argument("--output", type=Path, default=ENGINE_DIR / "src" / "check")
    args = parser.parse_args()
    print(json.dumps(train(args.data, args.output), indent=2))


if __name__ == "__main__":
    main()
