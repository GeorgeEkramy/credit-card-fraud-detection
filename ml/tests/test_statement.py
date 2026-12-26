import numpy as np
import pandas as pd

from fraud_ml.statement import (
    DAY,
    FEATURES,
    MIN_PAYMENTS,
    compact,
    merchant_key,
    statement_features,
    statements,
)


def test_merchant_key_ignores_reference_numbers():
    assert merchant_key("AMZN Mktp US*2K4AB1") == merchant_key("AMZN Mktp US*9Z8CD2") == "amzn mktp us"
    assert merchant_key("12345") == "12345"


def test_features_look_both_ways_and_keep_a_past_only_view():
    seconds = [0, 10 * DAY, 20 * DAY + 3_600, 20 * DAY + 7_200]
    rows = statement_features(seconds, [10, 10, 10, 100], ["a", "a", "b", "c"], has_time=True)
    before_the_large_one, large = (dict(zip(FEATURES, row, strict=True)) for row in rows[2:])

    assert before_the_large_one["count_around_day"] == 1 and before_the_large_one["count_before_day"] == 0
    assert before_the_large_one["large_around_two_days"] == 1
    assert before_the_large_one["large_before_two_days"] == 0
    assert large["count_before_day"] == 1 and large["large_around_two_days"] == 0  # not counting itself
    assert large["amount_ratio"] == np.log(10) and large["hour"] == 2 and large["weekday"] == 3


def test_features_without_time_of_day():
    rows = statement_features([0, DAY], [5, 5], ["a", "a"], has_time=False)
    assert np.isnan(rows[:, FEATURES.index("hour")]).all()


def test_statements_are_cut_from_one_account_at_a_time():
    moments = pd.date_range("2020-01-01", periods=120, freq="36h")
    frame = pd.DataFrame(
        {"ts": list(moments) * 2, "account": ["x"] * 120 + ["y"] * 120, "amount": 1.0, "counterparty": "shop"}
    )
    parts = list(statements(frame, seed=1))
    assert parts
    for part, seconds, _ in parts:
        assert len(part) >= MIN_PAYMENTS and part["account"].nunique() == 1
        assert seconds[-1] - seconds[0] <= 90 * DAY and np.all(np.diff(seconds) >= 0)


def test_compact_tree_keeps_structure():
    tree = {
        "tree_structure": {
            "split_feature": 2,
            "threshold": 0.5,
            "missing_type": "NaN",
            "default_left": True,
            "internal_value": 0.1,
            "left_child": {"leaf_value": -1.0},
            "right_child": {"leaf_value": 1.0},
        }
    }
    assert compact(tree) == [[2, 0.5, 1, 1, 1, 2, 0.1], [-1.0], [1.0]]
