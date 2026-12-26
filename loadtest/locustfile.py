"""Capacity test: every simulated client sends its next request as soon as the last one returns.

    FRAUD_ADMIN_PASSWORD=... locust -f loadtest/locustfile.py --headless \\
        --users 30 --spawn-rate 10 --run-time 60s --host http://localhost:8080

Raise the rate limits for the run (see .github/workflows/load-test.yml), or you measure the limiter.
"""

import os
import random

import requests
from locust import HttpUser, constant, events, task

SESSION: dict = {}


@events.test_start.add_listener
def sign_in(environment, **_):
    # One shared token: this measures scoring, not the sign-in limit.
    credentials = {"username": "admin", "password": os.environ["FRAUD_ADMIN_PASSWORD"]}
    response = requests.post(f"{environment.host}/api/v1/auth/login", json=credentials, timeout=15)
    response.raise_for_status()
    SESSION["headers"] = {"Authorization": f"Bearer {response.json()['access_token']}"}
    samples = requests.get(f"{environment.host}/api/v1/model/samples", headers=SESSION["headers"], timeout=15)
    SESSION["transactions"] = [sample["transaction"] for sample in samples.json()]


class Client(HttpUser):
    wait_time = constant(0)

    @task(10)
    def score(self):
        body = {"transaction": random.choice(SESSION["transactions"]), "reference": "load-test"}
        self.client.post("/api/v1/predictions", json=body, headers=SESSION["headers"])

    @task(5)
    def guard(self):
        body = {
            "card_id": f"load-{random.randrange(2000)}",
            "amount": round(random.uniform(1, 500), 2),
            "merchant": f"Shop {random.randrange(50)}",
            "category": "shopping_net",
        }
        self.client.post("/api/v1/guard/score", json=body, headers=SESSION["headers"])

    @task(1)
    def summary(self):
        self.client.get("/api/v1/predictions/summary", headers=SESSION["headers"])

    @task(1)
    def history(self):
        self.client.get("/api/v1/predictions?size=25", headers=SESSION["headers"], name="/api/v1/predictions")
