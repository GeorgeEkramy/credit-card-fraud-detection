"""Single source of truth for features.

Training and serving both call ``build_features`` so they cannot drift apart.
Depends on numpy only, which keeps the serving image small.
"""

import numpy as np

TARGET = "Class"
PCA_COLUMNS = [f"V{i}" for i in range(1, 29)]
RAW_COLUMNS = ["Time", *PCA_COLUMNS, "Amount"]
FEATURE_NAMES = [*PCA_COLUMNS, "LogAmount", "HourOfDay"]


def build_features(raw: np.ndarray) -> np.ndarray:
    """Map an ``(n, 30)`` array in ``RAW_COLUMNS`` order to the model features."""
    time, pca, amount = raw[:, 0], raw[:, 1:29], raw[:, 29]
    hour_of_day = (time % 86_400) / 3_600
    return np.column_stack([pca, np.log1p(amount), hour_of_day]).astype(np.float32)
