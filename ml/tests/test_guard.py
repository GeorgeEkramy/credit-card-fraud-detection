import numpy as np
import pytest

from fraud_ml.guard_features import DAY, FEATURES, HOUR, WINDOW, History, category_code, features
from fraud_ml.guard_policy import APPROVE, BLOCK, REVIEW, Policy


def history(*rows):
    """Rows of (seconds, amount, merchant, category)."""
    columns = list(zip(*rows, strict=True)) if rows else [[], [], [], []]
    return History(*(np.array(c) for c in columns))


def named(past, time, amount, merchant="shop", category=0):
    return dict(zip(FEATURES, features(past, time, amount, merchant, category), strict=True))


def test_first_payment_of_a_card_has_no_habits_to_compare_with():
    row = named(history(), DAY + 2 * HOUR, 20.0)
    assert row["history_size"] == 0 and row["hour"] == 2 and row["count_24h"] == 0
    assert np.isnan(row["amount_vs_usual"]) and np.isnan(row["hours_since_last"])


def test_features_describe_the_recent_past():
    past = history(
        (10 * DAY, 10.0, "cafe", 1), (20 * DAY, 30.0, "shop", 0), (20 * DAY + HOUR, 20.0, "shop", 0)
    )
    row = named(past, 20 * DAY + 2 * HOUR - 1, 200.0, "shop", 0)

    assert row["history_size"] == 3 and row["merchant_seen"] == 2
    assert row["count_1h"] == 1 and row["count_24h"] == 2 and row["count_7d"] == 2
    assert row["category_share"] == pytest.approx(2 / 3)
    assert row["amount_vs_usual"] == pytest.approx(np.log(201 / 21))
    assert row["amount_vs_largest"] == pytest.approx(np.log(201 / 31))


def test_history_older_than_the_window_is_ignored():
    past = history((0, 10.0, "shop", 0), (WINDOW + DAY, 10.0, "shop", 0))
    assert named(past, WINDOW + 2 * DAY, 10.0)["history_size"] == 1


def test_unknown_category():
    assert category_code("travel") >= 0 and category_code("spaceships") == -1


def test_cheapest_action_depends_on_both_risk_and_amount():
    policy = Policy()
    assert policy.decide(0.001, 20.0) == APPROVE
    assert policy.decide(0.3, 20.0) == REVIEW
    assert policy.decide(0.999, 500.0) == BLOCK
    # The same small risk is worth a review on a large order and not on a small one.
    assert policy.decide(0.008, 5.0) == APPROVE and policy.decide(0.008, 2_000.0) == REVIEW


def test_issuer_loses_the_whole_amount():
    assert Policy().missed_fraud(100.0) == 100 * 0.6 + 80
    assert Policy(card_issuer=True).missed_fraud(100.0) == 180


def test_realised_cost_and_rates():
    outcome = Policy().realised([APPROVE, REVIEW, BLOCK, APPROVE], [1, 1, 0, 0], [100.0, 100.0, 50.0, 10.0])
    assert outcome["cost"] == pytest.approx(140 + 4 + 35)
    assert outcome["cost_approving_everything"] == pytest.approx(280)
    assert outcome["recall"] == 0.5 and outcome["precision"] == 0.5
