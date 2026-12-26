"""Attack scenarios against the scoring endpoints (OWASP Top 10)."""

import json

import pytest
from conftest import transaction


# A01 Broken access control
@pytest.mark.parametrize("path", ["/api/v1/predictions", "/api/v1/model", "/api/v1/predictions/export.csv"])
def test_scoring_needs_a_token(client, path):
    assert client.get(path).status_code == 401


def test_sql_injection_in_query_and_path(client, analyst):
    assert client.get("/api/v1/predictions?flagged=1%20OR%201=1", headers=analyst).status_code == 422
    assert client.get("/api/v1/predictions/1%20OR%201=1", headers=analyst).status_code == 422


def test_sql_in_free_text_is_stored_as_text(client, analyst):
    body = {"transaction": transaction(900)}
    identifier = client.post("/api/v1/predictions", json=body, headers=analyst).json()["id"]
    note = "'); DROP TABLE predictions;--"
    client.patch(
        f"/api/v1/predictions/{identifier}/review",
        json={"verdict": "false_positive", "note": note},
        headers=analyst,
    )
    assert client.get(f"/api/v1/predictions/{identifier}", headers=analyst).json()["note"] == note


def test_xss_payload_is_rejected_and_never_reflected(client, analyst):
    payload = "<script>alert(1)</script>"
    body = {"transaction": transaction(), "reference": payload}
    response = client.post("/api/v1/predictions", json=body, headers=analyst)
    assert response.status_code == 422 and payload not in response.text
    assert response.headers["content-type"] == "application/json"


def test_csv_formula_injection_is_neutralised(client, analyst):
    body = {"transaction": transaction(900)}
    identifier = client.post("/api/v1/predictions", json=body, headers=analyst).json()["id"]
    client.patch(
        f"/api/v1/predictions/{identifier}/review",
        json={"verdict": "false_positive", "note": '=HYPERLINK("http://evil.example","x")'},
        headers=analyst,
    )
    export = client.get("/api/v1/predictions/export.csv", headers=analyst).text
    assert "'=HYPERLINK" in export


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e999"])
def test_non_finite_numbers_are_rejected(client, analyst, value):
    raw = json.dumps({"transaction": transaction(12345.0)}).replace("12345.0", value)
    headers = analyst | {"Content-Type": "application/json"}
    assert client.post("/api/v1/predictions", content=raw, headers=headers).status_code == 422


def test_predictions_are_rate_limited_per_user(client, analyst, settings):
    settings.limit_predict = "2/minute"
    body = {"transaction": transaction()}
    codes = [client.post("/api/v1/predictions", json=body, headers=analyst).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
