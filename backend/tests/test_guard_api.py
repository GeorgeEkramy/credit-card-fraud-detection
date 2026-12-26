import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from conftest import FakeScorer, login
from fastapi.testclient import TestClient

from app.domain.entities import Scored
from app.infrastructure.guard_model import LightGBMRiskModel
from app.main import create_app
from fraud_ml import guard_features
from fraud_ml.guard_features import FEATURES
from fraud_ml.serving import ModelIntegrityError

URL = "/api/v1/guard"
SHIPPED = Path(__file__).parents[2] / "artifacts" / "guard"


class FakeRisk:
    """Risk rises with the number of payments the card made in the last hour."""

    version = "test"
    sample = {
        "probability": np.array([0.001, 0.9, 0.5]),
        "amount": np.array([20.0, 500.0, 100.0]),
        "label": np.array([0, 1, 0]),
        "weight": np.array([100.0, 1.0, 1.0]),
    }

    def assess(self, row):
        self.row = dict(zip(FEATURES, row, strict=True))
        return Scored(min(0.001 + 0.33 * row[FEATURES.index("count_1h")], 0.999), [("count_1h", 1.0)])


@pytest.fixture
def guarded(settings):
    with TestClient(create_app(settings, scorer=FakeScorer(), risk_model=FakeRisk())) as client:
        yield client, login(client)


def payment(**overrides):
    return {"card_id": "tok_abc", "amount": 200.0, "merchant": "Shop", "category": "shopping_net"} | overrides


def test_history_of_the_card_changes_the_decision(guarded):
    client, headers = guarded
    now = datetime.now(UTC)
    answers = []
    for minutes in (30, 20, 10, 0):
        at = (now - timedelta(minutes=minutes)).isoformat()
        response = client.post(f"{URL}/score", json=payment(at=at), headers=headers)
        assert response.status_code == 201, response.text
        answers.append(response.json())

    assert [a["history_size"] for a in answers] == [0, 1, 2, 3]
    assert answers[0]["action"] == "approve" and answers[-1]["action"] == "block"
    assert set(answers[0]["expected_costs"]) == {"approve", "review", "block"}
    other_card = client.post(f"{URL}/score", json=payment(card_id="tok_other"), headers=headers).json()
    assert other_card["history_size"] == 0
    recent = client.get(f"{URL}/recent?limit=2", headers=headers).json()
    assert [r["card_id"] for r in recent] == ["tok_other", "tok_abc"]


def test_hour_of_day_is_the_cardholders_own(guarded):
    client, headers = guarded
    client.post(f"{URL}/score", json=payment(at="2026-01-01T23:30:00+05:00"), headers=headers)
    client.post(f"{URL}/score", json=payment(at="2026-01-02T00:10:00+05:00"), headers=headers)
    row = client.app.state.guard.row
    assert row["hour"] == 0 and row["count_1h"] == 1  # 19:10 in UTC, but midnight where the card is


@pytest.mark.parametrize(
    "bad",
    [
        {"card_id": "4111111111111111"},
        {"card_id": "4111-1111-1111-1111"},
        {"card_id": "a b'; DROP TABLE users;--"},
        {"amount": -1},
        {"amount": "NaN"},
        {"category": "weapons"},
        {"merchant": ""},
        {"at": "2999-01-01T00:00:00Z"},
        {"at": "2020-01-01T00:00:00"},
        {"extra": 1},
    ],
)
def test_bad_input_is_refused(guarded, bad):
    client, headers = guarded
    assert client.post(f"{URL}/score", json=payment(**bad), headers=headers).status_code == 422


def test_card_number_is_not_echoed_back(guarded):
    client, headers = guarded
    response = client.post(f"{URL}/score", json=payment(card_id="4111111111111111"), headers=headers)
    assert "4111111111111111" not in response.text


def test_policy_can_be_tried_by_anyone_and_saved_by_an_admin_only(guarded):
    client, admin = guarded
    analyst_body = {"username": "analyst", "password": "another-long-passphrase", "role": "analyst"}
    assert client.post("/api/v1/users", json=analyst_body, headers=admin).status_code == 201
    analyst = login(client, "analyst", "another-long-passphrase")

    current = client.get(f"{URL}/policy", headers=analyst).json()
    assert current["payments"] == 102 and current["policy"]["review_cost"] == 4.0
    expensive = current["policy"] | {"review_cost": 9_000.0}
    preview = client.post(f"{URL}/policy/preview", json=expensive, headers=analyst).json()
    assert preview["outcome"]["review_share"] == 0
    assert client.patch(f"{URL}/policy", json=expensive, headers=analyst).status_code == 403
    assert client.patch(f"{URL}/policy", json=expensive, headers=admin).status_code == 200
    assert client.get(f"{URL}/policy", headers=analyst).json()["policy"]["review_cost"] == 9_000.0


def test_guard_needs_a_login_and_a_model(client, admin):
    assert client.post(f"{URL}/score", json=payment()).status_code == 401
    assert client.post(f"{URL}/score", json=payment(), headers=admin).status_code == 503


def test_shipped_model_passes_an_ordinary_payment_and_refuses_tampering(tmp_path):
    empty = guard_features.History(*(np.array([]) for _ in range(4)))
    row = guard_features.features(empty, 12 * 3600, 30.0, "Shop", guard_features.category_code("grocery_pos"))
    assert LightGBMRiskModel(SHIPPED).assess(row).probability < 0.05

    copy = Path(shutil.copytree(SHIPPED, tmp_path / "guard"))
    (copy / "model.txt").write_bytes((copy / "model.txt").read_bytes() + b"x")
    with pytest.raises(ModelIntegrityError):
        LightGBMRiskModel(copy)


def test_amounts_are_judged_by_what_they_buy_where_the_card_lives(guarded):
    client, admin = guarded
    risk = client.app.state.guard
    client.post(f"{URL}/score", json=payment(card_id="us", amount=100.0), headers=admin)
    in_dollars = risk.row["amount"]

    policy = client.get(f"{URL}/policy", headers=admin).json()["policy"] | {
        "country": "EG",
        "currency": "EGP",
    }
    assert client.patch(f"{URL}/policy", json=policy, headers=admin).status_code == 200
    local = client.post(f"{URL}/score", json=payment(card_id="eg", amount=100.0), headers=admin).json()
    assert local["currency"] == "EGP" and risk.row["amount"] < in_dollars  # 100 pounds buy far less
    client.post(f"{URL}/score", json=payment(card_id="eg", amount=100.0, currency="USD"), headers=admin)
    assert risk.row["amount"] > in_dollars and risk.row["amount_vs_usual"] > 2  # a large foreign purchase


@pytest.mark.parametrize("bad", [{"currency": "XXX"}, {"currency": "egp; DROP TABLE"}])
def test_unknown_currency_is_refused(guarded, bad):
    client, headers = guarded
    assert client.post(f"{URL}/score", json=payment(**bad), headers=headers).status_code == 422


def test_a_held_payment_gets_a_verdict_that_leaves_with_the_export(guarded):
    client, admin = guarded
    decision = client.post(f"{URL}/score", json=payment(merchant="=HYPERLINK(1)"), headers=admin).json()
    assert decision["verdict"] is None

    body = {"verdict": "confirmed_fraud"}
    reviewed = client.patch(f"{URL}/{decision['id']}/review", json=body, headers=admin)

    assert reviewed.status_code == 200 and reviewed.json()["verdict"] == "confirmed_fraud"
    assert client.get(f"{URL}/recent", headers=admin).json()[0]["verdict"] == "confirmed_fraud"
    export = client.get(f"{URL}/export.csv", headers=admin).text
    assert "confirmed_fraud" in export and "'=HYPERLINK(1)" in export  # not run by a spreadsheet
    assert client.patch(f"{URL}/999/review", json=body, headers=admin).status_code == 404
