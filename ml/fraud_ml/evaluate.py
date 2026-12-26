"""Metrics, business cost and uncertainty."""

import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score


def cost(labels, probability, amounts, threshold: float, review_cost: float) -> float:
    """Money lost: every missed fraud loses its amount, every alert costs a review."""
    flagged = probability >= threshold
    return float(amounts[(labels == 1) & ~flagged].sum() + review_cost * flagged.sum())


def best_threshold(labels, probability, amounts, review_cost: float) -> float:
    """Threshold with the lowest cost, found by flagging transactions from riskiest down."""
    order = np.argsort(-probability, kind="stable")
    stopped = np.cumsum((amounts * labels)[order])
    costs = stopped[-1] - stopped + review_cost * np.arange(1, len(order) + 1)
    best = int(np.argmin(costs))
    return float(probability[order][best])


def at_threshold(labels, probability, amounts, threshold: float, review_cost: float) -> dict:
    flagged = probability >= threshold
    tp = int((flagged & (labels == 1)).sum())
    fp = int((flagged & (labels == 0)).sum())
    fn = int((~flagged & (labels == 1)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "threshold": float(threshold),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": int((~flagged & (labels == 0)).sum()),
        "flagged": tp + fp,
        "cost": cost(labels, probability, amounts, threshold, review_cost),
    }


def bootstrap_ci(labels, probability, rounds: int = 1000, seed: int = 0) -> tuple[float, float]:
    """95% interval for PR-AUC, resampling each class separately."""
    rng = np.random.default_rng(seed)
    positives, negatives = np.flatnonzero(labels == 1), np.flatnonzero(labels == 0)
    scores = []
    for _ in range(rounds):
        rows = np.concatenate([rng.choice(positives, len(positives)), rng.choice(negatives, len(negatives))])
        scores.append(average_precision_score(labels[rows], probability[rows]))
    low, high = np.quantile(scores, [0.025, 0.975])
    return float(low), float(high)


def summarise(labels, probability, amounts, threshold: float, review_cost: float) -> dict:
    low, high = bootstrap_ci(labels, probability)
    return {
        "pr_auc": float(average_precision_score(labels, probability)),
        "pr_auc_ci95": [low, high],
        "roc_auc": float(roc_auc_score(labels, probability)),
        "rows": len(labels),
        "frauds": int(labels.sum()),
        "cost_without_model": float(amounts[labels == 1].sum()),
        "at_threshold": at_threshold(labels, probability, amounts, threshold, review_cost),
    }


def pr_curve(labels, probability, points: int = 200) -> list[list[float]]:
    """At most ``points`` (recall, precision) pairs, one per recall level.

    Sampling the raw arrays by position would drop nearly every step of a rare
    class, because almost all thresholds sit among the negatives.
    """
    precision, recall, _ = precision_recall_curve(labels, probability)
    levels, level_of = np.unique(recall, return_inverse=True)
    best = np.zeros(len(levels))
    np.maximum.at(best, level_of, precision)
    keep = np.unique(np.linspace(0, len(levels) - 1, points).astype(int))
    return [[float(levels[i]), float(best[i])] for i in keep]


def threshold_table(labels, probability, amounts, review_cost: float) -> list[dict]:
    grid = np.unique(np.concatenate([np.geomspace(0.001, 0.1, 25), np.linspace(0.1, 0.99, 45)]))
    return [at_threshold(labels, probability, amounts, t, review_cost) for t in grid]
