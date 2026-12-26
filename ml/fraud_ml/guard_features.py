"""What a card's own recent past says about the payment being made now.

Training and the API call the same function, so a feature cannot mean one thing when learned and another
when served. Only transactions before the current one are ever read.
"""

from dataclasses import dataclass

import numpy as np

HOUR, DAY = 3_600, 86_400
WINDOW = 60 * DAY  # how much history the API has to fetch

CATEGORIES = [
    "entertainment",
    "food_dining",
    "gas_transport",
    "grocery_net",
    "grocery_pos",
    "health_fitness",
    "home",
    "kids_pets",
    "misc_net",
    "misc_pos",
    "personal_care",
    "shopping_net",
    "shopping_pos",
    "travel",
]

FEATURES = [
    "amount",
    "category",
    "hour",
    "weekday",
    "history_size",
    "amount_vs_usual",
    "amount_z",
    "amount_vs_largest",
    "amount_vs_category",
    "category_share",
    "merchant_seen",
    "hours_since_last",
    "count_1h",
    "count_24h",
    "spend_24h",
    "count_7d",
    "large_24h",
]


@dataclass
class History:
    """A card's transactions before the current one, oldest first. All arrays have the same length."""

    times: np.ndarray  # seconds
    amounts: np.ndarray
    merchants: np.ndarray
    categories: np.ndarray  # index into CATEGORIES, -1 when unknown


def category_code(name: str) -> int:
    try:
        return CATEGORIES.index(name)
    except ValueError:
        return -1


def features(history: History, time: float, amount: float, merchant, category: int) -> list[float]:
    """One row, in FEATURES order. Unknown values are NaN, which the trees handle."""
    nan = float("nan")
    first = np.searchsorted(history.times, time - WINDOW)
    times, amounts = history.times[first:], history.amounts[first:]
    size = len(times)
    row = [np.log1p(amount), category, time % DAY // HOUR, (time // DAY + 4) % 7, size]
    if size == 0:
        return row + [nan] * 4 + [nan, 0, nan, 0, 0, 0.0, 0, 0]

    logs = np.log1p(amounts)
    usual = amounts.mean()
    same_category = history.categories[first:] == category
    hour_ago, day_ago, week_ago = np.searchsorted(times, [time - HOUR, time - DAY, time - 7 * DAY])
    return [
        *row,
        np.log((amount + 1) / (usual + 1)),
        (np.log1p(amount) - logs.mean()) / (logs.std() + 0.1),
        np.log((amount + 1) / (amounts.max() + 1)),
        np.log((amount + 1) / (amounts[same_category].mean() + 1)) if same_category.any() else nan,
        same_category.mean(),
        int((history.merchants[first:] == merchant).sum()),
        np.log1p((time - times[-1]) / HOUR),
        size - hour_ago,
        size - day_ago,
        amounts[day_ago:].sum() / (usual + 1),
        size - week_ago,
        int((amounts[day_ago:] > 3 * np.median(amounts)).sum()),
    ]
