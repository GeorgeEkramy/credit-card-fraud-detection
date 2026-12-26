import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.entities import Scored
from app.main import create_app
from fraud_ml.features import RAW_COLUMNS

ADMIN_PASSWORD = "correct-horse-battery-staple"
ANALYST_PASSWORD = "another-long-passphrase"


class FakeScorer:
    """Stands in for the trained model: probability rises with the amount."""

    card = {"threshold": 0.5, "version": "test", "members": [{"name": "fake"}], "drift_reference": {}}

    def score(self, raw):
        return [Scored(min(float(row[-1]) / 1000, 1.0), [("LogAmount", 1.0)]) for row in raw]


def transaction(amount: float = 10.0, **overrides) -> dict:
    return {column: 0.0 for column in RAW_COLUMNS} | {"Amount": amount} | overrides


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        artifacts_dir=str(tmp_path),
        jwt_secret="test-secret-that-is-long-enough-for-hs256",
        admin_password=ADMIN_PASSWORD,
        limit_login="50/minute",
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings, scorer=FakeScorer())) as test_client:
        yield test_client


def login(client, username="admin", password=ADMIN_PASSWORD) -> dict:
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return login(client)


@pytest.fixture
def analyst(client, admin):
    body = {"username": "analyst", "password": ANALYST_PASSWORD, "role": "analyst"}
    assert client.post("/api/v1/users", json=body, headers=admin).status_code == 201
    return login(client, "analyst", ANALYST_PASSWORD)
