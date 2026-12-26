# Threat model

## What is protected

| Asset | Harm if lost |
|---|---|
| Decisions and analyst verdicts | Fraud passes, or the record of who decided what is wrong |
| Accounts and sessions | An attacker reads transactions or marks fraud as legitimate |
| Model files | Scores are manipulated, or loading a file runs code |
| Availability of scoring | Transactions go unchecked |

## Trust boundaries

```mermaid
flowchart LR
    internet([Internet]) ==>|untrusted| proxy[proxy]
    subgraph private[private network]
        proxy --> api[API]
        api --> data[(database, cache)]
    end
    registry([build pipeline]) ==>|images and models| api
```

The database and cache are on an internal network. The API publishes no port; only the proxy does.

## Threats and defences

| Threat | Defence | Test |
|---|---|---|
| SQL injection | SQLAlchemy bound parameters only; typed, bounded input | `test_sql_injection_in_login`, `test_sql_injection_in_query_and_path`, `test_sql_in_free_text_is_stored_as_text` |
| Cross-site scripting | React renders text only; strict CSP; restricted reference field | `test_xss_payload_is_rejected_and_never_reflected`, `test_security_headers` |
| Cross-site request forgery | Bearer tokens; refresh cookie is `SameSite=Strict` and needs a custom header | `test_refresh_needs_the_csrf_header` |
| Spreadsheet formula injection | Risky cells are prefixed on export | `test_csv_formula_injection_is_neutralised` |
| Forged or altered tokens | Fixed algorithm, issuer, audience and expiry checked | `test_forged_tokens_are_rejected` |
| Stolen refresh token | `HttpOnly`, single use, stored hashed; reuse ends every session | `test_reusing_a_refresh_token_ends_every_session` |
| Password guessing | Argon2id; limits per address and per account; identical errors | `test_login_is_rate_limited`, `test_unknown_user_and_wrong_password_look_the_same` |
| Stolen password | Optional authenticator code (TOTP); each code used once, 20 tries a day per account; secret encrypted with a key outside the database | `test_sign_in_asks_for_a_code_and_takes_each_once`, `test_tries_at_a_code_are_limited_per_account`, `test_the_secret_is_encrypted_at_rest_and_the_demo_cannot_use_it` |
| Leaked API key | Can only score; stored as an HMAC under a key outside the database; deletable at once; dies with a password reset; never carries administrator rights | `test_a_key_can_do_nothing_but_score`, `test_an_administrators_key_has_no_administrator_powers` |
| Privilege escalation | Role checked on the server; unknown fields refused | `test_analyst_cannot_use_admin_routes`, `test_mass_assignment_is_rejected` |
| Floods and huge requests | Edge and per-user limits, body and batch caps | `test_predictions_are_rate_limited_per_user`, `test_oversized_bodies_are_refused` |
| Spoofed client address | The proxy overwrites `X-Forwarded-For` | end-to-end check in [`smoke_test.py`](../../deploy/smoke_test.py) |
| Tampered or malicious model file | Native formats only, SHA-256 verified, no upload route | `test_tampered_artifacts_are_refused`, `test_model_file_cannot_escape_the_artifacts_folder` |
| Information leaks | Errors echo no input and no stack trace; `/metrics` private; docs off in production | `test_xss_payload_is_rejected_and_never_reflected`, end-to-end checks |
| Server-side request forgery (the alert address is typed by the user) | HTTPS on port 443 only; every address the name resolves to must be public; connects to the address that was checked, so it cannot be rebound; no redirects; the response body is never read or shown | `test_private_addresses_are_not_public`, `test_a_name_that_points_inside_is_refused`, `test_the_connection_goes_to_the_address_that_was_checked` |
| Alerts used to copy out data, or forged alerts | Setting the address needs the password; a password reset removes it; address and secret encrypted; each alert signed with a time stamp | `test_setting_an_address_needs_the_password_and_a_public_host`, `test_a_password_reset_stops_the_alerts`, `test_the_signature_covers_the_time_and_the_body` |
| Vulnerable or malicious dependencies | Audits, CodeQL, Trivy, ZAP; actions and images pinned by hash; secret scanning | CI |
| Container escape and lateral movement | Non-root, read-only filesystem, no capabilities, no new privileges | CI container checks |
| Repudiation | Audit log of sign-ins, account changes, scorings and reviews | `test_security_events_are_audited` |

## Accepted risks and gaps

| Risk | Why accepted | Before real use |
|---|---|---|
| Two dependency advisories with no fixed release ([#24](https://github.com/GeorgeEkramy/credit-card-fraud-detection/issues/24)) | The LightGBM one needs a crafted model file, and only checksummed own files are loaded; the Pillow one concerns a library removed from the image | Upgrade when fixes ship |
| The checksum sits beside the model file | Detects corruption and partial tampering, not an attacker who can rewrite both | Sign artifacts and verify the signature |
| No multi-factor authentication or single sign-on | Out of scope for a reference project | Use the company identity provider |
| An access token stays valid until it expires (15 minutes) | No server-side session lookup per request | Add a revocation list, and an endpoint to disable accounts |
| Data is not encrypted field by field | The dataset is already anonymised | Required for real card data (PCI DSS) |
| No web application firewall | Cost | Put one in front of the load balancer |
| No independent penetration test | Automated scanning only | Commission one |
