"""Small-business loans: will it be charged off? (US SBA 7(a) records, public domain.)

Three tempting fields are left out because they change after the loan is made and give the answer away:

* ``TermInMonths`` is rewritten when a loan goes bad. Of loans approved 2010-2019, those with a term that
  is not whole years were written off 36% of the time, against 1% for whole years.
* ``SoldSecMrktInd`` is filled in unevenly by outcome.

The interest rate is only recorded from 2009, so training starts with loans approved in 2010.

Borrower names and addresses are never read, nor the state: location can stand in for protected traits.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from .table import Feature, Table

PROGRAMMES = (
    "SBA Express Program",
    "Preferred Lenders Program",
    "7a General",
    "Community Express",
    "Low Documentation Program",
    "Small Loan Advantage Initiative",
    "Other programme",
)
# the first two digits of the industry code -> position in SECTORS
SECTORS = (
    ("Agriculture", ("11",)),
    ("Mining and utilities", ("21", "22")),
    ("Construction", ("23",)),
    ("Manufacturing", ("31", "32", "33")),
    ("Wholesale", ("42",)),
    ("Retail", ("44", "45")),
    ("Transport and storage", ("48", "49")),
    ("Information and media", ("51",)),
    ("Finance and property", ("52", "53")),
    ("Professional services", ("54", "55")),
    ("Office and support services", ("56",)),
    ("Education", ("61",)),
    ("Health care", ("62",)),
    ("Arts and recreation", ("71",)),
    ("Hotels and food", ("72",)),
    ("Other services", ("81",)),
    ("Not stated", ()),
)
AGES = ("Not open yet", "Under 1 year", "1 to 5 years", "5 years or more", "Not stated")
_AGE_OF = {
    "Startup, Loan Funds will Open Business": 0,
    "New, Less than 1 Year old": 1,
    "Less than 3 years old but at least 2": 2,
    "Less than 4 years old but at least 3": 2,
    "Less than 5 years old but at least 4": 2,
    "Existing, 5 or more years": 3,
}
BUSINESS_TYPES = ("Corporation", "Individual", "Partnership")

FEATURES = (
    # Never suggested: larger loans fail less often in this data, and "borrow more" would be bad advice.
    Feature("amount", "Loan amount (US$)"),
    Feature("rate", "Yearly interest rate offered (%)", monotone=1),
    Feature("variable_rate", "Interest rate", "choice", ("Fixed", "Variable")),
    Feature("guaranteed_share", "Share guaranteed by the government", "percent"),
    Feature("jobs", "Jobs the business supports"),
    Feature("sector", "Industry", "choice", tuple(name for name, _ in SECTORS)),
    Feature("business_type", "Legal form", "choice", BUSINESS_TYPES),
    Feature("business_age", "Age of the business", "choice", AGES),
    Feature("programme", "Loan programme", "choice", PROGRAMMES),
    Feature("franchise", "Franchise", "choice", ("No", "Yes")),
    Feature("revolving", "Line of credit (not a term loan)", "choice", ("No", "Yes")),
    Feature("collateral", "Backed by collateral", "choice", ("No", "Yes"), better=1),
)
_COLUMNS = [
    "ApprovalFY",
    "LoanStatus",
    "GrossApproval",
    "SBAGuaranteedApproval",
    "JobsSupported",
    "NaicsCode",
    "BusinessType",
    "BusinessAge",
    "ProcessingMethod",
    "FranchiseCode",
    "RevolverStatus",
    "CollateralInd",
    "InitialInterestRate",
    "FixedorVariableInterestInd",
]
FIRST_YEAR, TRAIN_UNTIL, VAL_YEAR, LAST_YEAR = 2010, 2013, 2014, 2017


def features(raw: pd.DataFrame) -> pd.DataFrame:
    amount = raw["GrossApproval"].astype(float)
    sector_of = {code: index for index, (_, codes) in enumerate(SECTORS) for code in codes}
    other = len(PROGRAMMES) - 1
    programme_of = {name: index for index, name in enumerate(PROGRAMMES[:-1])}
    return pd.DataFrame(
        {
            "amount": amount,
            "rate": raw["InitialInterestRate"].astype(float).clip(0, 40),
            "variable_rate": (raw["FixedorVariableInterestInd"] == "V").astype(int),
            "guaranteed_share": (raw["SBAGuaranteedApproval"].astype(float) / amount).clip(0, 1),
            "jobs": raw["JobsSupported"].astype(float).clip(0, 500),
            "sector": raw["NaicsCode"].str[:2].map(sector_of).fillna(len(SECTORS) - 1),
            "business_type": raw["BusinessType"]
            .str.title()
            .map({n: i for i, n in enumerate(BUSINESS_TYPES)}),
            "business_age": raw["BusinessAge"].map(_AGE_OF).fillna(len(AGES) - 1),
            "programme": raw["ProcessingMethod"].map(programme_of).fillna(other),
            "franchise": raw["FranchiseCode"].notna().astype(int),
            "revolving": (raw["RevolverStatus"] == "Y").astype(int),
            "collateral": (raw["CollateralInd"] == "Y").astype(int),
        }
    ).astype(np.float32)


def load(directory: Path, seed: int = 42) -> Table:
    parts = []
    for path in sorted((directory / "sba").glob("*.csv")):
        for chunk in pd.read_csv(path, usecols=_COLUMNS, dtype=str, encoding="latin-1", chunksize=200_000):
            years = chunk["ApprovalFY"].astype(int)
            # only loans that have ended: paid in full or written off
            keep = chunk["LoanStatus"].isin(["P I F", "CHGOFF"]) & years.between(FIRST_YEAR, LAST_YEAR)
            parts.append(chunk[keep])
    raw = pd.concat(parts, ignore_index=True)
    year = raw["ApprovalFY"].astype(int).to_numpy()
    split = np.where(year <= TRAIN_UNTIL, "train", np.where(year == VAL_YEAR, "val", "test"))
    return Table(
        key="business",
        source="US Small Business Administration 7(a) loans, 2010-2017, public domain",
        target="is written off as a loss",
        features=FEATURES,
        frame=features(raw),
        label=(raw["LoanStatus"] == "CHGOFF").to_numpy(int),
        split=split,
        period=year,
        groups={
            "business age": np.array(AGES)[features(raw)["business_age"].to_numpy(int)],
            "legal form": raw["BusinessType"].str.title().fillna("Not stated").to_numpy(str),
        },
    )
