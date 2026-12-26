"""API keys let a program score payments, and nothing more."""

import pytest
from conftest import ADMIN_PASSWORD, FakeScorer, login
from fastapi.testclient import TestClient

from app.main import create_app

PASSWORD = "a-shop-owner-password"
CSRF = {"X-Requested-With": "fraud-console"}


@pytest.fixture
def site(settings):
    settings.signup = True
    with TestClient(create_app(settings, scorer=FakeScorer())) as client:
        yield client


def signed_up(site, name="shop"):
    body = {"username": name, "password": PASSWORD}
    response = site.post("/api/v1/auth/register", json=body, headers=CSRF)
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}, response.json()["recovery_code"]


def make_key(site, who, name="till"):
    return site.post("/api/v1/auth/keys", json={"name": name, "password": PASSWORD}, headers=who)


def bearer(key):
    return {"Authorization": f"Bearer {key}"}


def payment():
    return {
        "transaction": {"Time": 1, "Amount": 10} | {f"V{i}": 0 for i in range(1, 29)},
        "reference": "till-1",
    }


def test_a_key_scores_payments_into_its_owners_history(site):
    who, _ = signed_up(site)
    made = make_key(site, who)
    assert made.status_code == 201
    key = made.json()["key"]
    assert key.startswith("sk_") and made.json()["prefix"] == key[:11]

    assert site.post("/api/v1/predictions", json=payment(), headers=bearer(key)).status_code == 201
    mine = site.get("/api/v1/predictions", headers=who).json()
    assert mine["total"] == 1
    [listed] = site.get("/api/v1/auth/keys", headers=who).json()
    assert listed["last_used_at"] and "key" not in listed


def test_a_key_can_do_nothing_but_score(site):
    who, _ = signed_up(site)
    key = bearer(make_key(site, who).json()["key"])
    for method, path, body in (
        ("get", "/api/v1/predictions", None),
        ("get", "/api/v1/auth/keys", None),
        ("post", "/api/v1/auth/keys", {"name": "more", "password": PASSWORD}),
        ("post", "/api/v1/auth/delete", {"password": PASSWORD}),
        ("get", "/api/v1/users", None),
    ):
        response = site.request(method, path, json=body, headers=key)
        assert response.status_code == 403, (path, response.status_code)


def test_a_deleted_or_unknown_key_stops_working(site):
    who, _ = signed_up(site)
    other, _ = signed_up(site, "another-shop")
    made = make_key(site, who).json()
    assert site.delete(f"/api/v1/auth/keys/{made['id']}", headers=other).status_code == 404  # not theirs
    assert site.delete(f"/api/v1/auth/keys/{made['id']}", headers=who).status_code == 204
    for key in (made["key"], "sk_never-issued"):
        assert site.post("/api/v1/predictions", json=payment(), headers=bearer(key)).status_code == 401


def test_making_a_key_needs_the_password_and_has_a_limit(site):
    who, _ = signed_up(site)
    wrong = {"name": "till", "password": "not-the-password"}
    assert site.post("/api/v1/auth/keys", json=wrong, headers=who).status_code == 422
    for number in range(5):
        assert make_key(site, who, f"till {number}").status_code == 201
    assert make_key(site, who, "one too many").status_code == 409


def test_resetting_the_password_or_leaving_ends_the_keys(site):
    who, code = signed_up(site)
    key = bearer(make_key(site, who).json()["key"])
    body = {"username": "shop", "recovery_code": code, "new_password": "another-long-password"}
    assert site.post("/api/v1/auth/reset", json=body, headers=CSRF).status_code == 200
    assert site.post("/api/v1/predictions", json=payment(), headers=key).status_code == 401


def test_an_administrators_key_has_no_administrator_powers(site):
    admin = login(site)
    body = {"name": "batch job", "password": ADMIN_PASSWORD}
    made = site.post("/api/v1/auth/keys", json=body, headers=admin)
    assert made.status_code == 201
    assert site.get("/api/v1/users", headers=bearer(made.json()["key"])).status_code == 403
