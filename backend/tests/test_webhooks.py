"""Alerts to a person's own system: signed, and unable to reach anything private."""

import json
import socket

import pytest
from conftest import FakeScorer
from fastapi.testclient import TestClient
from test_api_keys import CSRF, PASSWORD, signed_up
from test_guard_api import FakeRisk, payment

from app.core.errors import InvalidInputError
from app.infrastructure import webhooks
from app.main import create_app

URL = "https://alerts.example.com/hooks/abc?token=hidden"


class FakeSender:
    def __init__(self):
        self.sent = []

    def check(self, url):
        if "private" in url:
            raise InvalidInputError(webhooks.NOT_PUBLIC)

    def send(self, url, secret, body):
        self.sent.append((url, secret, json.loads(body)))
        return True


@pytest.fixture
def shop(settings):
    settings.signup = True
    with TestClient(create_app(settings, scorer=FakeScorer(), risk_model=FakeRisk())) as client:
        client.app.state.sender = sender = FakeSender()
        who, code = signed_up(client)
        yield client, who, sender, code


def save(client, who, url=URL, password=PASSWORD):
    return client.post("/api/v1/auth/webhook", json={"url": url, "password": password}, headers=who)


def test_only_payments_that_need_a_person_are_sent(shop):
    client, who, sender, _ = shop
    secret = save(client, who).json()["secret"]
    assert secret.startswith("whsec_")

    for _ in range(4):  # the fake model grows more suspicious with every payment on the card
        client.post("/api/v1/guard/score", json=payment(), headers=who)

    assert sender.sent, "a blocked payment is sent"
    assert all(event["decision"]["action"] != "approve" for _, _, event in sender.sent)
    assert len(sender.sent) < 4, "the first, approved payment is not"
    url, signed_with, event = sender.sent[-1]
    assert (url, signed_with) == (URL, secret)
    assert event["event"] == "payment.flagged" and "tok_abc" in event["text"]
    view = client.get("/api/v1/auth/webhook", headers=who).json()
    assert view["url"] == URL and view["last_ok"] is True
    assert view["last_at"].endswith("Z")  # without it a browser would read the time as its own
    assert "secret" not in view


def test_setting_an_address_needs_the_password_and_a_public_host(shop):
    client, who, _, _ = shop
    assert save(client, who, password="not-the-password").status_code == 422
    assert save(client, who, url="https://private.internal/x").json()["detail"] == webhooks.NOT_PUBLIC
    assert client.get("/api/v1/auth/webhook", headers=who).json()["url"] is None


def test_it_can_be_tried_and_removed(shop):
    client, who, sender, _ = shop
    nothing = client.post("/api/v1/auth/webhook/test", headers=who)
    assert nothing.status_code == 404

    save(client, who)
    assert client.post("/api/v1/auth/webhook/test", headers=who).json() == {"delivered": True}
    assert sender.sent[-1][2]["event"] == "test"
    assert client.delete("/api/v1/auth/webhook", headers=who).status_code == 204
    assert client.get("/api/v1/auth/webhook", headers=who).json()["url"] is None


def test_a_password_reset_stops_the_alerts(shop):
    client, who, _, code = shop
    save(client, who)
    body = {"username": "shop", "recovery_code": code, "new_password": "a-different-long-password"}
    reset = client.post("/api/v1/auth/reset", json=body, headers=CSRF)
    assert reset.status_code == 200
    again = {"Authorization": f"Bearer {reset.json()['access_token']}"}
    assert client.get("/api/v1/auth/webhook", headers=again).json()["url"] is None


def test_deleting_the_account_removes_the_address(shop):
    client, who, _, _ = shop
    save(client, who)
    gone = client.post("/api/v1/auth/delete", json={"password": PASSWORD}, headers=who)
    assert gone.status_code == 204


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.1",
        "169.254.169.254",  # where clouds hand out credentials
        "100.64.0.1",
        "0.0.0.0",  # noqa: S104 (an address that must be refused)
        "224.0.0.1",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
        "64:ff9b::7f00:1",
    ],
)
def test_private_addresses_are_not_public(address):
    assert not webhooks.public(address)


def resolves_to(monkeypatch, *addresses):
    found = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 443)) for a in addresses]
    monkeypatch.setattr(webhooks.socket, "getaddrinfo", lambda *a, **k: found)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/x",
        "https://user:pass@example.com/x",
        "https://example.com:8443/x",
        "https://example.com:notaport/x",
        "https:///x",
        "file:///etc/passwd",
    ],
)
def test_only_plain_https_addresses(url, monkeypatch):
    resolves_to(monkeypatch, "93.184.215.14")
    with pytest.raises(InvalidInputError):
        webhooks.destination(url)


def test_a_name_that_points_inside_is_refused(monkeypatch):
    resolves_to(monkeypatch, "93.184.215.14", "10.0.0.5")
    with pytest.raises(InvalidInputError):
        webhooks.destination("https://looks-fine.example.com/x")


def test_the_connection_goes_to_the_address_that_was_checked(monkeypatch):
    resolves_to(monkeypatch, "93.184.215.14")
    reached = []

    def connect(address, timeout):
        reached.append(address)
        raise OSError("no network in tests")

    monkeypatch.setattr(webhooks.socket, "create_connection", connect)
    assert webhooks.HttpsSender().send("https://example.com/hook", "secret", b"{}") is False
    assert reached == [("93.184.215.14", 443)]


def test_the_signature_covers_the_time_and_the_body():
    one = webhooks.signature("secret", 1, b"{}")
    assert one.startswith("sha256=") and one != webhooks.signature("secret", 2, b"{}")
    assert one != webhooks.signature("other", 1, b"{}")
