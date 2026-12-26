"""Card holders: will the next payment be missed? (UCI 350, Taiwan, 30,000 people.)

Only ratios and delays are used, so the model does not depend on a currency. Sex, age and education are never
inputs; they are kept to check what the model does to each group.
"""

import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .table import Feature, Table, stratified_split

FEATURES = (
    Feature("months_late", "Months behind on the latest bill", monotone=1, actionable=True),
    Feature("worst_delay", "Longest delay in the last six months (months)", monotone=1),
    Feature("late_months", "Months with a late payment, out of six", monotone=1),
    Feature("used_now", "Share of the credit limit in use now", "percent", monotone=1, actionable=True),
    Feature("used_average", "Average share of the limit in use, six months", "percent", actionable=True),
    Feature("paid_last", "Share of the last bill that was paid", "percent", monotone=-1, actionable=True),
    Feature(
        "paid_average", "Average share of the bill paid, six months", "percent", monotone=-1, actionable=True
    ),
)


def features(raw: pd.DataFrame) -> pd.DataFrame:
    delays = raw[["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]].clip(lower=0)
    limit = raw["LIMIT_BAL"].to_numpy(float)
    bills = raw[[f"BILL_AMT{i}" for i in range(1, 7)]].to_numpy(float)
    payments = raw[[f"PAY_AMT{i}" for i in range(1, 7)]].to_numpy(float)
    # A payment settles the bill of the month before; with nothing owed, everything counts as paid.
    owed = bills[:, 1:]
    share = np.where(owed > 0, np.clip(payments[:, :5] / np.where(owed > 0, owed, 1), 0, 1), 1.0)
    return pd.DataFrame(
        {
            "months_late": delays["PAY_0"],
            "worst_delay": delays.max(axis=1),
            "late_months": (delays > 0).sum(axis=1),
            "used_now": np.clip(bills[:, 0] / limit, 0, 2),
            "used_average": np.clip(bills.mean(axis=1) / limit, 0, 2),
            "paid_last": share[:, 0],
            "paid_average": share.mean(axis=1),
        }
    )


def load(directory: Path, seed: int = 42) -> Table:
    with zipfile.ZipFile(directory / "taiwan.zip") as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith((".xls", ".xlsx")))
        raw = pd.read_excel(io.BytesIO(archive.read(name)), header=1)
    label = raw["default payment next month"].to_numpy(int)
    age = pd.cut(raw["AGE"], [0, 29, 39, 49, 200], labels=["under 30", "30-39", "40-49", "50 and over"])
    education = (
        raw["EDUCATION"].map({1: "graduate school", 2: "university", 3: "high school"}).fillna("other")
    )
    return Table(
        key="cardholder",
        source="UCI Default of Credit Card Clients (Taiwan, 2005), CC BY 4.0",
        target="misses the next card payment",
        features=FEATURES,
        frame=features(raw),
        label=label,
        split=stratified_split(label, seed),
        groups={
            "sex": raw["SEX"].map({1: "male", 2: "female"}).to_numpy(str),
            "age": age.to_numpy().astype(str),
            "education": education.to_numpy(str),
        },
    )
