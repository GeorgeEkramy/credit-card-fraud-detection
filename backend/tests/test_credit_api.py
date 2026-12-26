import shutil
from pathlib import Path

import pytest
from conftest import ADMIN_PASSWORD, FakeScorer, login
from fastapi.testclient import TestClient

from app.main import create_app
from fraud_ml.credit.serving import CreditModel
from fraud_ml.serving import ModelIntegrityError

URL = "/api/v1/credit"
SHIPPED = Path(__file__).parents[2] / "artifacts"


@pytest.fixture
def shipped(settings):
    """The models that are committed to the repository, as the server runs them."""
    real = settings.model_copy(update={"artifacts_dir": str(SHIPPED)})
    with TestClient(create_app(real, scorer=FakeScorer(), risk_model=object())) as client:
        yield client, login(client, "admin", ADMIN_PASSWORD)


def borrower(client, headers, product: str, **changes) -> dict:
    """A typical borrower according to the model's own card."""
    cards = {c["key"]: c for c in client.get(f"{URL}/models", headers=headers).json()}
    return {f["name"]: f["typical"] for f in cards[product]["features"]} | changes


def test_the_catalogue_describes_every_model(shipped):
    client, admin = shipped

    cards = client.get(f"{URL}/models", headers=admin).json()

    assert [c["key"] for c in cards] == ["business", "cardholder", "company"]
    for card in cards:
        assert card["metrics"]["roc_auc"] > 0.65 and card["calibration"] and card["features"]
    assert client.get(f"{URL}/models").status_code == 401


def test_a_late_payer_is_riskier_and_is_told_what_would_help(shipped):
    client, admin = shipped
    good = borrower(client, admin, "cardholder", months_late=0, worst_delay=0, late_months=0, paid_last=1.0)
    bad = good | {"months_late": 3, "worst_delay": 3, "late_months": 4, "paid_last": 0.0, "used_now": 0.95}

    calm = client.post(f"{URL}/cardholder/score", json=good, headers=admin).json()
    risky = client.post(f"{URL}/cardholder/score", json=bad, headers=admin)

    assert risky.status_code == 201
    body = risky.json()
    assert body["probability"] > 3 * calm["probability"]
    assert "months_late" in [r["feature"] for r in body["reasons"]]
    for suggestion in body["suggestions"]:  # only ever in the helpful direction, and really helpful
        better = 1 if suggestion["feature"].startswith("paid") else -1
        assert (suggestion["value"] - bad[suggestion["feature"]]) * better > 0
        assert suggestion["probability"] <= 0.9 * body["probability"]
    assert body["suggestions"]


def test_unknown_numbers_are_allowed_and_wrong_ones_are_explained(shipped):
    client, admin = shipped
    values = borrower(client, admin, "company")

    ok = client.post(f"{URL}/company/score", json=values | {"quick_ratio": None}, headers=admin)
    wrong = client.post(f"{URL}/company/score", json=values | {"years_ahead": 9}, headers=admin)
    extra = client.post(f"{URL}/company/score", json=values | {"surprise": 1}, headers=admin)

    assert ok.status_code == 201
    assert wrong.status_code == 422
    assert wrong.json()["errors"][0]["detail"] == "Years ahead to look must be at most 4."
    assert extra.json()["errors"][0]["detail"] == "surprise is not expected here."


def test_many_borrowers_at_once_and_a_history(shipped):
    client, admin = shipped
    one = borrower(client, admin, "business")

    batch = client.post(f"{URL}/business/batch", json={"transactions": [one, one]}, headers=admin)
    client.post(f"{URL}/business/score", json=one, headers=admin)

    first, second = batch.json()["probabilities"]
    assert first == second and 0 < first < 1
    history = client.get(f"{URL}/history", headers=admin).json()
    assert [h["product"] for h in history] == ["business"]  # batches are not kept
    assert history[0]["probability"] == pytest.approx(first)


def test_a_changed_model_file_is_refused(tmp_path):
    folder = tmp_path / "company"
    shutil.copytree(SHIPPED / "credit" / "company", folder)
    with (folder / "model.txt").open("a", encoding="utf-8") as file:
        file.write("tampered\n")

    with pytest.raises(ModelIntegrityError):
        CreditModel(folder)


def test_each_account_keeps_its_own_history_and_takes_it_along(settings):
    open_site = settings.model_copy(update={"artifacts_dir": str(SHIPPED), "signup": True})
    with TestClient(create_app(open_site, scorer=FakeScorer(), risk_model=object())) as client:
        head = {"X-Requested-With": "fraud-console"}

        def join(name: str) -> dict:
            body = {"username": name, "password": "a-long-enough-password"}
            made = client.post("/api/v1/auth/register", json=body, headers=head).json()
            return {"Authorization": f"Bearer {made['access_token']}"}

        mona, omar = join("mona"), join("omar")
        values = borrower(client, mona, "company")
        assert client.post(f"{URL}/company/score", json=values, headers=mona).status_code == 201

        assert client.get(f"{URL}/history", headers=omar).json() == []
        gone = {"password": "a-long-enough-password"}
        assert client.post("/api/v1/auth/delete", json=gone, headers=mona | head).status_code == 204
        admin = login(client, "admin", ADMIN_PASSWORD)
        assert client.get(f"{URL}/history", headers=admin).json() == []  # erased, not just hidden
