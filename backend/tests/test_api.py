from conftest import transaction

from fraud_ml.features import RAW_COLUMNS


def predict(client, headers, amount, reference="order-1"):
    body = {"transaction": transaction(amount), "reference": reference}
    return client.post("/api/v1/predictions", json=body, headers=headers)


def test_score_review_and_summary(client, analyst):
    low, high = predict(client, analyst, 10).json(), predict(client, analyst, 900).json()
    assert (low["flagged"], high["flagged"]) == (False, True)
    assert high["contributions"] == [{"feature": "LogAmount", "value": 1.0}]

    listed = client.get("/api/v1/predictions?flagged=true", headers=analyst).json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == high["id"]

    reviewed = client.patch(
        f"/api/v1/predictions/{high['id']}/review",
        json={"verdict": "confirmed_fraud", "note": "card holder confirmed"},
        headers=analyst,
    ).json()
    assert reviewed["verdict"] == "confirmed_fraud" and reviewed["reviewed_by"] == "analyst"

    summary = client.get("/api/v1/predictions/summary", headers=analyst).json()
    assert summary["scored"] == 2 and summary["confirmed_fraud"] == 1


def test_unknown_prediction_is_404(client, analyst):
    assert client.get("/api/v1/predictions/999", headers=analyst).status_code == 404


def test_batch_is_sorted_by_risk(client, analyst):
    body = {"transactions": [transaction(5), transaction(800), transaction(50)]}
    result = client.post("/api/v1/predictions/batch", json=body, headers=analyst).json()
    assert result["total"] == 3 and result["flagged"] == 1
    assert [i["amount"] for i in result["items"]] == [800, 50, 5]


def test_batch_size_is_capped(client, analyst, settings):
    settings.max_batch_size = 2
    body = {"transactions": [transaction()] * 3}
    assert client.post("/api/v1/predictions/batch", json=body, headers=analyst).status_code == 422


def csv_of(*amounts, header=RAW_COLUMNS):
    rows = [",".join(header)]
    rows += [",".join(str(transaction(a).get(c, 0)) for c in header) for a in amounts]
    return "\n".join(rows).encode()


def upload(client, headers, content):
    files = {"file": ("transactions.csv", content, "text/csv")}
    return client.post("/api/v1/predictions/upload", files=files, headers=headers)


def test_csv_upload(client, analyst):
    assert upload(client, analyst, csv_of(5, 700)).json()["flagged"] == 1


def test_csv_upload_rejects_bad_files(client, analyst):
    assert upload(client, analyst, csv_of(5, header=RAW_COLUMNS[:-1])).status_code == 422
    assert upload(client, analyst, csv_of("abc")).status_code == 422
    assert upload(client, analyst, b"\xff\xfe\x00garbage").status_code == 422
    assert upload(client, analyst, csv_of()).status_code == 422


def test_model_card_hides_internals(client, analyst):
    card = client.get("/api/v1/model", headers=analyst).json()
    assert card["members"] == ["fake"] and "drift_reference" not in card


def test_drift_needs_a_sample(client, analyst):
    assert client.get("/api/v1/model/drift", headers=analyst).json()["features"] == []
