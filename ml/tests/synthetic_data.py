"""Small fake transactions with a learnable fraud signal."""

import numpy as np
import pandas as pd


def synthetic(rows: int = 4000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    labels = (rng.random(rows) < 0.04).astype(int)
    pca = rng.normal(size=(rows, 28))
    pca[:, :4] += labels[:, None] * 2.5
    frame = pd.DataFrame(pca, columns=[f"V{i}" for i in range(1, 29)])
    frame["Time"] = np.sort(rng.uniform(0, 172_800, rows))
    frame["Amount"] = rng.exponential(80, rows)
    frame["Class"] = labels
    return frame
