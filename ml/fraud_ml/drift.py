"""Population Stability Index (PSI) for production drift monitoring."""

import numpy as np

_EPS = 1e-4


def reference_bins(values: np.ndarray, bins: int = 10) -> dict:
    """Quantile bin edges and frequencies of the training data."""
    edges = np.unique(np.quantile(values, np.linspace(0, 1, bins + 1)[1:-1]))
    return {"edges": edges.tolist(), "fractions": _fractions(values, edges).tolist()}


def psi(reference: dict, values: np.ndarray) -> float:
    """< 0.1 stable, 0.1-0.25 moderate shift, > 0.25 significant shift."""
    expected = np.asarray(reference["fractions"])
    actual = _fractions(values, np.asarray(reference["edges"]))
    expected, actual = np.clip(expected, _EPS, None), np.clip(actual, _EPS, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def _fractions(values: np.ndarray, edges: np.ndarray) -> np.ndarray:
    counts = np.bincount(np.searchsorted(edges, values, side="right"), minlength=len(edges) + 1)
    return counts / max(len(values), 1)
