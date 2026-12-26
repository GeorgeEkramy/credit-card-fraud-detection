import json

import pytest

from fraud_ml import countries


def test_amounts_are_compared_by_what_they_buy():
    assert countries.to_model_amount(50, "USD", "US") == 50
    pounds = countries.to_model_amount(1_000, "EGP", "EG")
    assert 60 < pounds < 250  # far more than 1,000 EGP would fetch at the bank, far less than 1,000 dollars
    # The same dollar purchase is a bigger one for a household where money goes further.
    assert countries.to_model_amount(100, "USD", "EG") > 3 * countries.to_model_amount(100, "USD", "US")


@pytest.mark.parametrize("code", ["EG", "SA", "DE", "BG", "AR", "PA", "CH", "IN", "CN", "BR"])
def test_every_listed_currency_of_a_country_converts(code):
    for currency in countries.table()["countries"][code]["currencies"]:
        assert countries.to_model_amount(10, currency, code) > 0


def test_conventions_and_stale_data():
    table = countries.table()["countries"]
    assert len(table) > 200
    assert table["EG"]["day_first"] and not table["US"]["day_first"]
    assert table["DE"]["decimal_comma"] and not table["GB"]["decimal_comma"]
    assert table["BG"]["currencies"] == ["EUR"]
    assert table["AR"]["ppp"] is None  # years old: the exchange rate is used instead


def test_the_offline_copy_matches():
    original = json.loads(countries.TABLE.read_text(encoding="utf-8"))
    copy = json.loads((countries.TABLE.parents[2] / countries.COPY).read_text(encoding="utf-8"))
    assert original == copy
