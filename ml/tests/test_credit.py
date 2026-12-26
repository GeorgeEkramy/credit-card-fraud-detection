import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fraud_ml.credit import business, cashflow
from fraud_ml.credit.table import Feature, Table, stratified_split
from fraud_ml.credit.train import train


def table(rows: int = 3000, seed: int = 0) -> Table:
    rng = np.random.default_rng(seed)
    debt, savings = rng.random(rows), rng.random(rows)
    label = (rng.random(rows) < 0.05 + 0.4 * debt**2).astype(int)
    return Table(
        key="made-up",
        source="synthetic",
        target="does not repay",
        features=(Feature("debt", "Debt", monotone=1, better=-1), Feature("savings", "Savings")),
        frame=pd.DataFrame({"debt": debt, "savings": savings}),
        label=label,
        split=stratified_split(label, seed),
        period=2000 + np.arange(rows) % 3,
        groups={"half": np.where(savings > 0.5, "upper", "lower")},
    )


def test_a_model_is_trained_calibrated_and_audited(tmp_path):
    import lightgbm as lgb

    card = train(table(), tmp_path, rounds=200)

    assert card["metrics"]["roc_auc"] > 0.65
    assert [g["group"] for g in card["fairness"]["half"]] == ["lower", "upper"]
    assert [row["period"] for row in card["drift"]] == [2000, 2001, 2002]
    assert abs(sum(b["predicted"] for b in card["calibration"]) / 10 - card["metrics"]["base_rate"]) < 0.04
    # "risk may only rise with debt" holds in the saved model
    booster = lgb.Booster(model_file=str(tmp_path / "made-up" / "model.txt"))
    scores = booster.predict(np.column_stack([np.linspace(0, 1, 50), np.full(50, 0.5)]))
    assert np.all(np.diff(scores) >= 0)


def test_the_columns_must_match_the_described_features():
    good = table(100)
    with pytest.raises(ValueError, match="differ from features"):
        Table(good.key, good.source, good.target, good.features[:1], good.frame, good.label, good.split)


def test_the_loan_model_never_sees_fields_written_after_the_outcome():
    for leak in ("TermInMonths", "SoldSecMrktInd", "LoanStatus", "ChargeOffDate", "PaidInFullDate"):
        assert leak not in business._COLUMNS or leak == "LoanStatus"  # the status is the answer, not an input
    assert not {"term", "sold"} & {f.name for f in business.FEATURES}


def test_cash_flow_numbers_for_a_year_worked_out_by_hand():
    months = ["2025-01", "2025-01", "2025-02", "2025-02"]
    amounts = [1000, -400, 2000, -2500]

    row = cashflow.features(months, amounts, [900, 500, 2500, 50], instalment=150, amount=1800, term=12)

    assert row["payment_to_income"] == pytest.approx(150 / 1500)  # median of 1000 and 2000
    assert row["spend_to_income"] == pytest.approx(2900 / 3000)
    assert row["short_months"] == 0.5
    assert row["lowest_balance"] == pytest.approx(50 / 1500)
    assert row["low_balance_share"] == 0.25  # only 50 is under a tenth of a month's income
    assert "lowest_balance" not in cashflow.features(months, amounts, None, 150, 1800, 12)


def test_a_cash_flow_model_orders_safe_before_risky():
    rng = np.random.default_rng(1)
    label = (rng.random(600) < 0.15).astype(int)
    frame = pd.DataFrame(rng.random((600, len(cashflow.FLOW))), columns=cashflow.FLOW)
    frame["income_variation"] += label

    model = cashflow.fit_model(frame, label, seed=0)

    assert model["metrics"]["roc_auc"] > 0.9
    assert model["features"] == cashflow.FLOW


def test_the_browser_fixture_still_matches_the_training_features():
    """frontend/src/credit/cashflow.ts is tested against the same file, so the two cannot drift apart."""
    path = Path(__file__).parents[2] / "frontend/src/credit/cashflow-parity.json"
    for case in json.loads(path.read_text(encoding="utf-8")):
        lines = case["lines"]
        balances = [balance for _, _, balance in lines]
        row = cashflow.features(
            [when[:7] for when, _, _ in lines],
            [amount for _, amount, _ in lines],
            None if None in balances else balances,
            case["instalment"],
            case["amount"],
            case["term"],
        )
        assert row == pytest.approx(case["features"])
