"""Loading, validation and leakage-safe splitting."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .features import RAW_COLUMNS, TARGET, build_features


class DataValidationError(ValueError):
    pass


@dataclass(frozen=True)
class Dataset:
    raw: np.ndarray
    features: np.ndarray
    labels: np.ndarray

    @property
    def amounts(self) -> np.ndarray:
        return self.raw[:, -1]

    def __len__(self) -> int:
        return len(self.labels)


def validate(frame: pd.DataFrame) -> None:
    """Fail loudly on anything that would silently corrupt training."""
    required = [*RAW_COLUMNS, TARGET]
    if missing := sorted(set(required) - set(frame.columns)):
        raise DataValidationError(f"missing columns: {missing}")
    if not np.isfinite(frame[required].to_numpy(dtype=float)).all():
        raise DataValidationError("data contains NaN or infinite values")
    if (frame["Amount"] < 0).any():
        raise DataValidationError("Amount must be non-negative")
    if not frame[TARGET].isin([0, 1]).all():
        raise DataValidationError(f"{TARGET} must be 0 or 1")


def load(path: str | Path, drop_duplicates: bool = True) -> pd.DataFrame:
    """Read, validate, de-duplicate and order by time."""
    frame = pd.read_csv(path)
    validate(frame)
    if drop_duplicates:
        # Exact duplicates could otherwise land on both sides of a split.
        frame = frame.drop_duplicates()
    return frame.sort_values("Time", kind="stable").reset_index(drop=True)


def to_dataset(frame: pd.DataFrame) -> Dataset:
    raw = frame[RAW_COLUMNS].to_numpy(dtype=float, copy=True)
    return Dataset(raw, build_features(raw), frame[TARGET].to_numpy(dtype=int, copy=True))


def temporal_split(frame: pd.DataFrame, test_fraction: float) -> tuple[Dataset, Dataset]:
    """Train on the past, test on the future, as the model is used in production."""
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between 0 and 1")
    cut = int(len(frame) * (1 - test_fraction))
    return to_dataset(frame.iloc[:cut]), to_dataset(frame.iloc[cut:])
