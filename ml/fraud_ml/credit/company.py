"""Companies: will it go bankrupt? (UCI 365, Polish companies, 2000-2013.)

The inputs are ratios a balance sheet and income statement give, so they work in any currency.
"""

import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .table import Feature, Table, stratified_split

# feature name -> (column in the data set, how to get it from a company's own figures)
RATIOS = {
    "profit_to_assets": ("Attr1", "Net profit / total assets"),
    "debt_to_assets": ("Attr2", "Total liabilities / total assets"),
    "working_capital_to_assets": ("Attr3", "Working capital / total assets"),
    "current_ratio": ("Attr4", "Current assets / short-term liabilities"),
    "retained_to_assets": ("Attr6", "Retained earnings / total assets"),
    "ebit_to_assets": ("Attr7", "Earnings before interest and tax / total assets"),
    "equity_to_debt": ("Attr8", "Equity / total liabilities"),
    "sales_to_assets": ("Attr9", "Sales / total assets"),
    "profit_margin": ("Attr23", "Net profit / sales"),
    "quick_ratio": ("Attr46", "Current assets without inventory / short-term liabilities"),
}
# The model is held to these directions where finance leaves no doubt.
_MONOTONE = {"profit_to_assets": -1, "debt_to_assets": 1, "ebit_to_assets": -1, "equity_to_debt": -1}
# What advice may move, and which way. Sales against assets depends on the trade, so it is never suggested.
_BETTER = dict.fromkeys(RATIOS, 1) | {"debt_to_assets": -1, "sales_to_assets": 0}
FEATURES = (
    Feature("years_ahead", "Years ahead to look", "choice", ("1", "2", "3", "4", "5")),
    *(
        Feature(name, label, monotone=_MONOTONE.get(name, 0), better=_BETTER[name])
        for name, (_, label) in RATIOS.items()
    ),
)


def _arff(text: str) -> pd.DataFrame:
    header, _, body = text.partition("@data")
    names = [line.split()[1] for line in header.splitlines() if line.lower().startswith("@attribute")]
    return pd.read_csv(io.StringIO(body.strip()), names=names, na_values="?")


def load(directory: Path, seed: int = 42) -> Table:
    parts = []
    with zipfile.ZipFile(directory / "polish.zip") as archive:
        for year in range(1, 6):
            name = next(n for n in archive.namelist() if n.endswith(f"{year}year.arff"))
            part = _arff(archive.read(name).decode("utf-8"))
            part["years_ahead"] = 5 - year  # file "1year" looks five years ahead; position 0 means "1"
            parts.append(part)
    raw = pd.concat(parts, ignore_index=True)
    # The same company figures must not sit in both training and test.
    raw = raw.drop_duplicates(subset=[c for c, _ in RATIOS.values()]).reset_index(drop=True)
    frame = pd.DataFrame({"years_ahead": raw["years_ahead"]})
    for name, (column, _) in RATIOS.items():
        frame[name] = raw[column].astype(float).clip(-20, 20)  # a few ratios divide by almost nothing
    label = raw["class"].astype(int).to_numpy()
    return Table(
        key="company",
        source="UCI Polish Companies Bankruptcy (2000-2013), CC BY 4.0",
        target="goes bankrupt within the chosen number of years",
        features=FEATURES,
        frame=frame.replace([np.inf, -np.inf], np.nan),
        label=label,
        split=stratified_split(label, seed),
    )
