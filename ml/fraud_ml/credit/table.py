"""What a data set must provide to be trained: one row per borrower."""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Feature:
    """One input, described well enough to build a form for it."""

    name: str
    label: str  # plain English; the console translates it
    kind: str = "number"  # "number" or "choice"
    choices: tuple[str, ...] = ()  # values are positions in this list
    monotone: int = 0  # +1: risk may only rise with it, -1: only fall
    better: int = 0  # advice only ever moves it this way: +1 up, -1 down, 0 never suggested


@dataclass(frozen=True)
class Table:
    key: str
    source: str  # where the data came from, shown to users
    target: str  # what "bad" means, in words
    features: tuple[Feature, ...]
    frame: pd.DataFrame  # one column per feature, numbers only
    label: np.ndarray  # 1 = did not repay
    split: np.ndarray  # "train", "val" or "test"
    period: np.ndarray | None = None  # year of each row, to measure drift
    groups: dict[str, np.ndarray] = field(default_factory=dict)  # audited, never used as inputs

    def __post_init__(self):
        names = [f.name for f in self.features]
        if list(self.frame.columns) != names:
            raise ValueError(f"{self.key}: columns {list(self.frame.columns)} differ from features {names}")
        if not len(self.frame) == len(self.label) == len(self.split):
            raise ValueError(f"{self.key}: rows, labels and split differ in length")


def stratified_split(label: np.ndarray, seed: int, test: float = 0.2, val: float = 0.15) -> np.ndarray:
    """For data without dates: the same share of bad borrowers in every part."""
    split = np.full(len(label), "train", dtype="<U5")
    rng = np.random.default_rng(seed)
    for value in (0, 1):
        rows = rng.permutation(np.flatnonzero(label == value))
        first, second = int(len(rows) * test), int(len(rows) * (test + val))
        split[rows[:first]], split[rows[first:second]] = "test", "val"
    return split
