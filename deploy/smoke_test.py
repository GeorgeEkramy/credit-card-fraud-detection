"""End-to-end and security checks against a running stack.

    FRAUD_ADMIN_PASSWORD=... python deploy/smoke_test.py http://localhost:8080

The last check uses up the sign-in rate limit, so wait a minute before running it again.
"""

import json
import os
import secrets
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8080"
PASSWORD = os.environ["FRAUD_ADMIN_PASSWORD"]


def request(method: str, path: str, body=None, headers: dict | None = None, raw: bytes | None = None):
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(  # noqa: S310 - the base URL is given by the operator
        BASE + path, data, {"Content-Type": "application/json", **(headers or {})}, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:  # noqa: S310
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def check(name: str, passed: bool) -> None:
    print(("ok    " if passed else "FAIL  ") + name)
    if not passed:
        sys.exit(1)


check("health check", request("GET", "/healthz")[0] == 200)

status, headers, page = request("GET", "/history")  # a client-side route
check("console is served, including deep links", status == 200 and b'id="root"' in page)
_, _, statement_page = request("GET", "/check.html")
check("statement page may not connect anywhere", b"connect-src" in statement_page)
check("content security policy", "script-src 'self'" in headers.get("Content-Security-Policy", ""))
sniffing = headers["X-Content-Type-Options"]
check("no framing, no sniffing", headers["X-Frame-Options"] == "DENY" and sniffing == "nosniff")
check("server version is hidden", not any(c.isdigit() for c in headers.get("Server", "")))
check("metrics are not public", b"http_requests_total" not in request("GET", "/metrics")[2])
check("history needs a session", request("GET", "/api/v1/predictions")[0] == 401)

credentials = {"username": "admin", "password": PASSWORD}
status, headers, body = request("POST", "/api/v1/auth/login", credentials)
check("sign in", status == 200)
cookie = headers.get("Set-Cookie", "").lower()
check(
    "refresh cookie is locked down", all(flag in cookie for flag in ("httponly", "secure", "samesite=strict"))
)
auth = {"Authorization": f"Bearer {json.loads(body)['access_token']}"}

samples = json.loads(request("GET", "/api/v1/model/samples", headers=auth)[2])
rows = {"transactions": [s["transaction"] for s in samples]}
status, _, body = request("POST", "/api/v1/predictions/batch", rows, auth)
check("batch scoring", status == 201 and json.loads(body)["total"] == len(samples))
check("the model flags known frauds", json.loads(body)["flagged"] > 0)

for _ in range(20):  # spread requests over the replicas
    request("GET", "/api/v1/predictions/summary", headers=auth)
history = json.loads(request("GET", "/api/v1/predictions?size=1", headers=auth)[2])
check("history is shared by replicas", history["total"] >= len(samples))

if json.loads(request("GET", "/api/v1/auth/options")[2])["signup"]:
    person = {"username": f"smoke-{secrets.token_hex(4)}", "password": secrets.token_urlsafe(18)}
    status, _, body = request("POST", "/api/v1/auth/register", person, {"X-Requested-With": "fraud-console"})
    check("anyone can sign up", status == 201 and json.loads(body)["recovery_code"])
    mine = {"Authorization": f"Bearer {json.loads(body)['access_token']}"}
    theirs = json.loads(request("GET", "/api/v1/predictions", headers=mine)[2])
    check("a new account sees nobody else's records", theirs["total"] == 0)
    gone = request("POST", "/api/v1/auth/delete", {"password": person["password"]}, mine)[0]
    check("and can be deleted", gone == 204)

payment = {"card_id": "smoke-test-card", "amount": 25, "merchant": "Corner Market", "category": "grocery_pos"}
status, _, body = request("POST", "/api/v1/guard/score", payment, auth)
check("the guard decides on a payment", status == 201 and json.loads(body)["action"] == "approve")
later = [json.loads(request("POST", "/api/v1/guard/score", payment, auth)[2]) for _ in range(3)]
check("card history is shared by replicas", later[-1]["history_size"] >= 3)
status, _, body = request("POST", "/api/v1/guard/score", payment | {"card_id": "4111111111111111"}, auth)
check("card numbers are refused and not echoed", status == 422 and b"4111111111111111" not in body)

huge = b"x" * 2_100_000
check(
    "oversized body is refused",
    request("POST", "/api/v1/predictions/batch", headers=auth, raw=huge)[0] == 413,
)

# A new forged address on every attempt must not reset the limit, on any replica.
attempts = [
    request(
        "POST",
        "/api/v1/auth/login",
        {"username": "admin", "password": "wrong-password"},
        {"X-Forwarded-For": f"203.0.113.{n}"},
    )[0]
    for n in range(12)
]
check("password guessing is rate limited", 429 in attempts)
print("all checks passed")
