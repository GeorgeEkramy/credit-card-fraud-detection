"""Self-service accounts: each person gets in, gets back in, and sees only what is theirs."""

import pytest
from conftest import ADMIN_PASSWORD, FakeScorer, login, transaction
from fastapi.testclient import TestClient
from test_guard_api import FakeRisk, payment

from app.main import create_app

CSRF = {"X-Requested-With": "fraud-console"}
PASSWORD = "a-long-enough-password"
AUTH = "/api/v1/auth"


@pytest.fixture
def site(settings):
    open_site = settings.model_copy(update={"signup": True, "demo": True, "limit_signup": "50/hour"})
    with TestClient(create_app(open_site, scorer=FakeScorer(), risk_model=FakeRisk())) as client:
        yield client


def register(site, name="mona", password=PASSWORD):
    response = site.post(f"{AUTH}/register", json={"username": name, "password": password}, headers=CSRF)
    assert response.status_code == 201, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["recovery_code"]


def score(site, who, amount):
    body = {"transaction": transaction(amount)}
    return site.post("/api/v1/predictions", json=body, headers=who).json()["id"]


def test_signing_up_gives_an_analyst_session_and_a_code_shown_once(site):
    who, code = register(site)
    assert len(code.replace("-", "")) == 20
    assert site.get(f"{AUTH}/me", headers=who).json() == {"username": "mona", "role": "analyst"}
    assert site.post(f"{AUTH}/refresh", headers=CSRF).json()["recovery_code"] is None


def test_each_account_sees_and_changes_only_its_own_records(site):
    mona, _ = register(site, "mona")
    omar, _ = register(site, "omar")
    hers = score(site, mona, 900)
    score(site, omar, 700)

    assert [p["id"] for p in site.get("/api/v1/predictions", headers=mona).json()["items"]] == [hers]
    assert site.get("/api/v1/predictions/summary", headers=mona).json()["scored"] == 1
    assert "omar" not in site.get("/api/v1/predictions/export.csv", headers=mona).text
    verdict = {"verdict": "false_positive"}
    assert site.get(f"/api/v1/predictions/{hers}", headers=omar).status_code == 404  # not "forbidden"
    assert site.patch(f"/api/v1/predictions/{hers}/review", json=verdict, headers=omar).status_code == 404
    everything = site.get("/api/v1/predictions", headers=login(site)).json()
    assert everything["total"] == 2  # the administrator


def test_the_same_card_token_is_a_different_card_for_each_account(site):
    mona, _ = register(site, "mona")
    omar, _ = register(site, "omar")
    for _ in range(2):
        site.post("/api/v1/guard/score", json=payment(), headers=mona)

    his = site.post("/api/v1/guard/score", json=payment(), headers=omar).json()

    assert his["history_size"] == 0
    assert len(site.get("/api/v1/guard/recent", headers=omar).json()) == 1
    hers = site.get("/api/v1/guard/recent", headers=mona).json()[0]["id"]
    verdict = {"verdict": "false_positive"}
    assert site.patch(f"/api/v1/guard/{hers}/review", json=verdict, headers=omar).status_code == 404
    assert site.patch(f"/api/v1/guard/{hers}/review", json=verdict, headers=mona).status_code == 200
    exported = site.get("/api/v1/guard/export.csv", headers=omar).text.strip().splitlines()
    assert len(exported) == 2  # the header and his own decision


def test_names_cannot_be_taken_over(site):
    register(site, "mona")
    for name in ("Mona", "ADMIN", "Demo-Visitor"):
        response = site.post(f"{AUTH}/register", json={"username": name, "password": PASSWORD}, headers=CSRF)
        assert response.status_code == 409, name


def test_signing_up_needs_the_server_to_allow_it_and_the_app_to_ask(client, site):
    body = {"username": "mona", "password": PASSWORD}
    assert client.post(f"{AUTH}/register", json=body, headers=CSRF).status_code == 403
    assert site.post(f"{AUTH}/register", json=body).status_code == 403  # another website


def test_the_recovery_code_resets_the_password_once_and_ends_other_sessions(site):
    _, code = register(site)
    stolen = site.cookies["refresh_token"]
    site.cookies.clear()
    wrong = {"username": "mona", "recovery_code": "AAAAA-AAAAA-AAAAA-AAAAA", "new_password": PASSWORD + "2"}
    unknown = wrong | {"username": "nobody"}
    answers = [site.post(f"{AUTH}/reset", json=body, headers=CSRF) for body in (wrong, unknown)]
    assert [a.status_code for a in answers] == [401, 401]
    assert answers[0].json() == answers[1].json()  # does not say which names exist

    right = wrong | {"recovery_code": code.lower().replace("-", " ")}
    done = site.post(f"{AUTH}/reset", json=right, headers=CSRF)

    assert done.status_code == 200 and done.json()["recovery_code"] != code
    assert site.post(f"{AUTH}/reset", json=right, headers=CSRF).status_code == 401
    login(site, "mona", PASSWORD + "2")
    site.cookies.set("refresh_token", stolen)
    assert site.post(f"{AUTH}/refresh", headers=CSRF).status_code == 401


def test_changing_the_password_needs_the_old_one(site):
    who, _ = register(site)
    body = {"current_password": "not-the-password", "new_password": PASSWORD + "2"}
    assert site.post(f"{AUTH}/password", json=body, headers=who).status_code == 422

    body["current_password"] = PASSWORD
    assert site.post(f"{AUTH}/password", json=body, headers=who).status_code == 200
    login(site, "mona", PASSWORD + "2")


def test_deleting_an_account_erases_its_records_and_stops_its_tokens(site):
    who, _ = register(site)
    score(site, who, 900)
    decision = site.post("/api/v1/guard/score", json=payment(), headers=who).json()["id"]
    verdict = {"verdict": "false_positive"}
    site.patch(f"/api/v1/guard/{decision}/review", json=verdict, headers=who)

    assert site.post(f"{AUTH}/delete", json={"password": PASSWORD}, headers=who).status_code == 204

    assert site.get("/api/v1/predictions", headers=who).status_code == 401
    admin = login(site)
    assert site.get("/api/v1/predictions", headers=admin).json()["total"] == 0
    assert site.get("/api/v1/guard/recent", headers=admin).json() == []
    again, _ = register(site)  # the name is free again, and starts empty
    assert site.get("/api/v1/predictions", headers=again).json()["total"] == 0


def test_the_demo_and_the_administrator_cannot_be_taken_apart(site):
    demo = site.post(f"{AUTH}/demo", headers=CSRF).json()["access_token"]
    visitor = {"Authorization": f"Bearer {demo}"}
    change = {"current_password": "x", "new_password": PASSWORD}
    assert site.post(f"{AUTH}/password", json=change, headers=visitor).status_code == 403
    for path in ("delete", "recovery-code"):
        assert site.post(f"{AUTH}/{path}", json={"password": "x"}, headers=visitor).status_code == 403

    admin = login(site)
    body = {"password": ADMIN_PASSWORD}
    assert site.post(f"{AUTH}/delete", json=body, headers=admin).status_code == 403


def test_sign_ups_are_rate_limited(settings):
    narrow = settings.model_copy(update={"signup": True, "limit_signup": "2/hour"})
    with TestClient(create_app(narrow, scorer=FakeScorer())) as client:
        codes = [
            client.post(
                f"{AUTH}/register", json={"username": f"user{i}", "password": PASSWORD}, headers=CSRF
            ).status_code
            for i in range(3)
        ]
    assert codes == [201, 201, 429]


def test_an_administrator_turns_an_account_off_and_on(site):
    admin, (who, _) = login(site), register(site)
    key = site.post("/api/v1/auth/keys", json={"name": "till", "password": PASSWORD}, headers=who).json()[
        "key"
    ]
    user_id = next(
        u["id"] for u in site.get("/api/v1/users", headers=admin).json() if u["username"] == "mona"
    )

    def turn(active, headers=admin, account=user_id):
        return site.patch(f"/api/v1/users/{account}", json={"active": active}, headers=headers)

    assert turn(False).json()["active"] is False
    assert site.get("/api/v1/predictions", headers=who).status_code == 401
    assert (
        site.post("/api/v1/predictions", json={}, headers={"Authorization": f"Bearer {key}"}).status_code
        == 401
    )
    assert site.post(f"{AUTH}/refresh", headers=CSRF).status_code == 401
    assert site.post(f"{AUTH}/login", json={"username": "mona", "password": PASSWORD}).status_code == 401
    assert turn(True).status_code == 200
    assert site.post(f"{AUTH}/login", json={"username": "mona", "password": PASSWORD}).status_code == 200
    assert turn(False, headers=who).status_code == 403  # only an administrator may
    admin_id = next(
        u["id"] for u in site.get("/api/v1/users", headers=admin).json() if u["username"] == "admin"
    )
    assert turn(False, account=admin_id).status_code == 422
    assert turn(False, account=9999).status_code == 404


def test_the_guard_summary_counts_only_ones_own_decisions(site):
    mona, _ = register(site, "mona")
    omar, _ = register(site, "omar")
    decided = site.post("/api/v1/guard/score", json=payment(), headers=mona).json()
    site.patch(f"/api/v1/guard/{decided['id']}/review", json={"verdict": "false_positive"}, headers=mona)
    site.post("/api/v1/guard/score", json=payment(), headers=omar)

    hers = site.get("/api/v1/guard/summary", headers=mona).json()

    assert hers["approve"] + hers["review"] + hers["block"] == 1
    assert hers["false_positive"] == 1 and hers["confirmed_fraud"] == 0
    everyone = site.get("/api/v1/guard/summary", headers=login(site)).json()
    assert everyone["approve"] + everyone["review"] + everyone["block"] == 2
