"""Borrowers with no credit history: what twelve months of bank transactions say (PKDD'99 Czech bank data).

Only ratios are used, so the currency does not matter. Two small models are trained, with and without account
balances, because not every statement has them. They run in the browser, so a statement is never uploaded.

    python -m fraud_ml.credit.cashflow --data data/raw/credit/berka
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold

from ..pipeline import fit_platt
from ..statement import compact

FLOW = [
    "payment_to_income",
    "amount_to_income",
    "term",
    "spend_to_income",
    "income_variation",
    "short_months",
]
BALANCE = [*FLOW, "lowest_balance", "usual_balance", "low_balance_share"]
# +1: more of this can never mean less risk, -1: the opposite
DIRECTION = {name: 1 for name in BALANCE} | {"term": 0, "lowest_balance": -1, "usual_balance": -1}
PARAMS = {
    "objective": "binary",
    "num_leaves": 7,
    "learning_rate": 0.02,
    "min_data_in_leaf": 30,
    "verbosity": -1,
}
ROUNDS = 150
WINDOW_DAYS = 365
LOW = 0.1  # a balance under this share of a month's income counts as low


def features(months, amounts, balances, instalment: float, amount: float, term: float) -> dict:
    """One borrower's year. ``months`` labels each transaction, money in is positive, money out negative.

    The browser builds the same numbers in ``frontend/src/credit/cashflow.ts``; a shared fixture keeps them
    equal.
    """
    months, amounts = np.asarray(months), np.asarray(amounts, dtype=float)
    seen = sorted(set(months.tolist()))
    income = np.array([amounts[(months == m) & (amounts > 0)].sum() for m in seen])
    spend = np.array([-amounts[(months == m) & (amounts < 0)].sum() for m in seen])
    typical = max(float(np.median(income)), 1.0)
    row = {
        "payment_to_income": instalment / typical,
        "amount_to_income": amount / typical,
        "term": float(term),
        "spend_to_income": float(spend.sum() / max(income.sum(), 1.0)),
        "income_variation": float(income.std() / max(income.mean(), 1.0)),
        "short_months": float((spend > income).mean()),
    }
    if balances is not None:
        balances = np.asarray(balances, dtype=float)
        row |= {
            "lowest_balance": float(balances.min() / typical),
            "usual_balance": float(balances.mean() / typical),
            "low_balance_share": float((balances < LOW * typical).mean()),
        }
    return row


def load(directory: Path) -> tuple[pd.DataFrame, np.ndarray]:
    """The year before each loan. Status B (ended unpaid) and D (running, in debt) did not repay."""
    trans = pd.read_csv(
        directory / "trans.asc", sep=";", usecols=["account_id", "date", "type", "amount", "balance"]
    )
    loans = pd.read_csv(directory / "loan.asc", sep=";")
    trans["date"] = pd.to_datetime(trans["date"].astype(str), format="%y%m%d")
    loans["date"] = pd.to_datetime(loans["date"].astype(str), format="%y%m%d")
    accounts = dict(tuple(trans.sort_values("date").groupby("account_id")))
    rows = []
    for loan in loans.itertuples():
        history = accounts[loan.account_id]
        since = loan.date - pd.Timedelta(days=WINDOW_DAYS)
        year = history[(history["date"] < loan.date) & (history["date"] >= since)]
        signed = np.where(year["type"] == "PRIJEM", year["amount"], -year["amount"])
        rows.append(
            features(
                year["date"].dt.strftime("%Y-%m").to_numpy(),
                signed,
                year["balance"].to_numpy(),
                loan.payments,
                loan.amount,
                loan.duration,
            )
        )
    return pd.DataFrame(rows), loans["status"].isin(["B", "D"]).to_numpy(int)


def _fit(frame: pd.DataFrame, label: np.ndarray, seed: int):
    import lightgbm as lgb

    params = PARAMS | {"seed": seed, "monotone_constraints": [DIRECTION[c] for c in frame.columns]}
    return lgb.train(params, lgb.Dataset(frame, label), num_boost_round=ROUNDS)


def fit_model(frame: pd.DataFrame, label: np.ndarray, seed: int) -> dict:
    """Cross-validated scores (few loans, so repeated), then one model on everything."""
    folds = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=seed)
    scores, raw, seen = [], np.zeros(len(label)), np.zeros(len(label))
    for train, test in folds.split(frame, label):
        margin = _fit(frame.iloc[train], label[train], seed).predict(frame.iloc[test], raw_score=True)
        scores.append(roc_auc_score(label[test], margin))
        raw[test] += margin
        seen[test] += 1
    raw /= seen
    a, b = fit_platt(raw, label)
    booster = _fit(frame, label, seed)
    trees = [compact(t) for t in booster.dump_model()["tree_info"]]
    # Calibration is baked into the trees: the browser only has to add them up.
    for index, tree in enumerate(trees):
        for node in tree:
            node[-1] = round(a * node[-1] + (b if index == 0 else 0.0), 7)
    return {
        "features": list(frame.columns),
        "trees": trees,
        "metrics": {
            "roc_auc": float(np.mean(scores)),
            "roc_auc_spread": float(np.std(scores)),
            "pr_auc": float(average_precision_score(label, raw)),
        },
    }


def train(data: Path, output: Path, seed: int = 42) -> dict:
    frame, label = load(data)
    models = {"flow": fit_model(frame[FLOW], label, seed), "balance": fit_model(frame[BALANCE], label, seed)}
    card = {
        "version": hashlib.sha256(json.dumps(models).encode()).hexdigest()[:12],
        "source": "PKDD'99 Czech bank data: 682 loans, 1993-1998",
        "loans": len(label),
        "bad": int(label.sum()),
        "base_rate": float(label.mean()),
        "models": models,
    }
    output.mkdir(parents=True, exist_ok=True)
    path = output / "cashflow.json"
    path.write_text(json.dumps(card, separators=(",", ":")), encoding="utf-8", newline="\n")
    return {name: m["metrics"] for name, m in models.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the cash-flow models")
    parser.add_argument("--data", type=Path, default=Path("data/raw/credit/berka"))
    parser.add_argument("--output", type=Path, default=Path("frontend/src/credit"))
    args = parser.parse_args()
    print(json.dumps(train(args.data, args.output), indent=2))


if __name__ == "__main__":
    main()
