# Sentinel: card fraud and repayment risk

**[▶ Open the live site](https://sentinel-fraud-ebon.vercel.app)**, in ten languages.

- [Check your own bank statement](https://sentinel-fraud-ebon.vercel.app/statement): no account, and the file never
  leaves your browser.
- [Sign in → Try the demo](https://sentinel-fraud-ebon.vercel.app/login) to score transactions, watch the real-time
  guard and review alerts. Demo visitors share their records.
- [Loan risk](https://sentinel-fraud-ebon.vercel.app/credit): how likely a borrower is to miss payments, why, and
  what lending would be worth.
- [Create a free account](https://sentinel-fraud-ebon.vercel.app/register) to keep your records to yourself. No email
  is asked for; a recovery code resets a forgotten password.

The first visit after a quiet spell takes a few seconds while the server wakes.

[![CI](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/ci.yml/badge.svg)](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/ci.yml)
[![Security](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/security.yml/badge.svg)](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/security.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab)
![React 19](https://img.shields.io/badge/react-19-149eca)
[![License: MIT](https://img.shields.io/badge/license-MIT-2da44e)](LICENSE)

Scores card transactions for fraud, explains every alert, and gives analysts a console to review them. Anyone can
also [check their own statement](#check-my-statement) privately in the browser. It covers
the whole path: data analysis, model selection, a hardened API, a React console, containers, load and security
testing, and Terraform for AWS, Azure and Google Cloud. The same site also estimates
[repayment risk](#repayment-risk) for business loans, card holders and companies.

![A tour of Sentinel: statement check, scam message check, transaction scoring, the live guard, the overview, loan risk and Arabic](docs/demo.gif)

## Contents

[Who it is for](#who-it-is-for) · [Results](#results) · [Inside the data and the model](#inside-the-data-and-the-model) ·
[The console](#the-console) · [Repayment risk](#repayment-risk) · [Check my statement](#check-my-statement) ·
[Scam messages](#is-this-message-a-scam) · [Languages](#ten-languages) · [Errors](#when-something-goes-wrong) ·
[Architecture](#architecture) · [Quick start](#quick-start) · [API](#api) · [Accounts](#accounts) ·
[Security](#security) · [Accessibility](#accessibility) · [Performance](#performance) ·
[Deploy](#deploy-to-the-cloud) · [Limitations](#limitations)

## Who it is for

| You are | Your problem | What you do here |
|---|---|---|
| Anyone with a bank or card statement | Is there a charge I did not make? | Open your statement in the browser; it is never uploaded |
| Someone who got a text "from the bank" | Is this a scam? | Paste it and read the warning signs |
| A fraud analyst | Which payments need a person? | Score, review and confirm, with the reasons for each alert |
| A payment system | Approve, review or block, now | Call the real-time guard with a card token, or receive signed alerts |
| A lender, or a borrower | Will this loan be paid back? Can I afford it? | Estimate the risk, see why, and check what is left each month |

## Results

Measured once on the most recent 20% of transactions (56,746, of which 74 are fraud), which played no part in any
choice.

| Metric | Value |
|---|---|
| PR-AUC | **0.803** (95% interval 0.714 to 0.882) |
| ROC-AUC | 0.990 |
| Recall | 79.7% (59 of 74 frauds) |
| Precision | 53.6% (51 false alarms) |
| Cost of missed fraud plus reviews | **€2,948**, against €7,728 with no model |

Cost assumes a missed fraud loses its amount and every alert costs €5 to review.

How to read these:

- **PR-AUC, not accuracy.** Fraud is 0.17% of transactions, so a model that flags nothing is 99.8% accurate.
- **The interval is wide** because the test period holds only 74 frauds.
- **The ensemble barely wins.** LightGBM + CatBoost + XGBoost scores 0.785 in time-ordered cross-validation and
  LightGBM alone 0.783, with a spread of about 0.05 between folds.
- **Shuffled cross-validation would report 0.848**, because it lets the model learn from the future.

Full detail in the [model card](docs/model-card.md) and the [notebooks](notebooks).

## Inside the data and the model

Every figure below is drawn from the real data by [`figures.py`](ml/fraud_ml/figures.py).

### The data

![Fraud often uses tiny amounts around 1 euro or about 100 euros, and its rate peaks in the early hours](docs/figures/data-overview.png)

![Correlation heatmaps: across all transactions the anonymised inputs are unrelated, but among frauds many move together](docs/figures/correlation.png)

`V1` to `V28` are principal components, so across all transactions they are uncorrelated by construction (left).
Among the frauds alone they move together strongly (right): fraud has a shape of its own.

![V17, V14, V12 and V10 fall as fraud rises; V11, V4 and V2 rise with it](docs/figures/label-correlation.png)

### Choosing a model

```mermaid
flowchart TD
    raw["284,807 transactions"] --> clean["Validate, drop 1,081 duplicates, order by time"]
    clean --> past["Oldest 80%"]
    clean --> test["Newest 20%, kept aside"]
    past --> tune["Optuna tuning on expanding time windows"]
    tune --> compare["Eight model families"]
    compare --> ensemble["Best one to three averaged, chosen by cross-validation only"]
    ensemble --> calibrate["Platt calibration"]
    calibrate --> threshold["Threshold that loses the least money"]
    threshold --> artifacts["Model files with SHA-256 checks, no pickle"]
    artifacts --> measure["Measured once"]
    test --> measure
```

![LightGBM, CatBoost and XGBoost lead cross-validation at about 0.78; the autoencoder trails at 0.29](docs/figures/leaderboard.png)

### What it achieves

![Precision-recall curve, ROC curve and confusion matrix: 59 of 74 frauds caught with 51 false alarms](docs/figures/test-curves.png)

![Money lost is lowest and flat for thresholds between about 0.02 and 0.3](docs/figures/threshold-cost.png)

The cost curve is flat across a wide range, so the exact threshold matters less than having one far below 0.5.

![Predicted probabilities match the observed share of fraud in each band](docs/figures/calibration.png)

The upper bands hold few rows, so read them as rough.

### Why it decides, and when to retrain

| Inputs it relies on | Inputs that moved |
|---|---|
| ![V4 and V14 push the score the most](docs/figures/importance.png) | ![V1, V3, V28 and V11 shifted markedly between the training and test periods](docs/figures/drift.png) |

Several inputs shift within two days of data, which is why the console watches drift.

### Statement checker

![The statement checker keeps over 80% precision while finding nearly 90% of fraud, flagging about 4 in 1,000 payments](docs/figures/statement-curves.png)

## The console

| Score one transaction, with reasons | Review history |
|---|---|
| ![Scoring page showing a flagged transaction and why](docs/screenshots/score.png) | ![Transaction history](docs/screenshots/history.png) |
| **Monitor data drift** | **Dark theme** |
| ![Drift monitoring page](docs/screenshots/monitoring.png) | ![Overview in the dark theme](docs/screenshots/overview-dark.png) |

Payments the live guard holds or blocks can be marked as fraud or legitimate, and downloaded with those verdicts as
CSV to retrain on.

## Repayment risk

The other question a lender asks: will this borrower pay back? The **Loan risk** page answers it for one borrower
or a file of up to 1,000.

![The loan risk page: estimated risk, the reasons for it and whether lending would pay](docs/screenshots/loan-risk.png)

- **The reasons**, and which change the borrower could make would lower the risk.
- **Whether lending pays**, from your own profit if repaid and loss if not.
- **How far to trust it**: test scores, predicted against observed, results by group and by year.

Each model is judged on data it never saw. The last row works from a bank statement, so it lives on the public
[statement page](#can-you-afford-a-loan), not on this one.

| Borrower | Learned from | ROC-AUC | Note |
|---|---|---|---|
| Small business | 2010-2014 US SBA loans, judged on 2015-2017 | 0.68 | a leaked field removed, see below |
| Card holder | 30,000 people in Taiwan | 0.76 | sex, age, education never used |
| Company | Polish balance sheets | 0.79 | ten ratios from basic accounts |
| No credit history | 682 loans with bank transactions | 0.76, or 0.88 with balances | few loans, so ±0.05 |

![Scores of the repayment-risk models](docs/figures/credit-scores.png)

**A leak worth knowing about.** The US small-business records include the loan term. It looks like a superb predictor,
because it is rewritten when a loan goes bad. Using it would inflate every number above.

![Loans with odd terms are written off far more often](docs/figures/credit-term-leak.png)

**Calibrated**, so a 20% risk means about one in five:

![Predicted against observed default rates](docs/figures/credit-calibration.png)

**Audited by group.** Leaving a trait out does not make a model fair; this shows what each group actually gets:

![Default rate and good payers declined, by sex, age and education](docs/figures/credit-fairness.png)

More in the [credit model card](docs/credit-model-card.md) and [notebook 3](notebooks/03_credit_risk.ipynb).

### Can you afford a loan?

For someone with **no credit history**: load a statement on the public page, type the loan you have in mind, and see
in the browser whether the money carries it. Nothing is uploaded and no account is needed.

![The loan check: money in and left over, the instalment, a verdict, the estimated risk and its reasons](docs/screenshots/afford.png)

- Instalment as a share of income, what is left after it, and what is left if income falls by a fifth.
- The largest instalment that still leaves room for a bad month, and the loan that would be.
- The chance of not repaying from the cash-flow model, with its reasons, using balances when the statement has them.

The verdict is plain arithmetic on your own months. The percentage comes from only 682 Czech loans of the 1990s, and
the page says so. The browser's inputs to the model are tested against the training code's, from one shared file.

## Check my statement

Anyone can load a bank or card statement (a PDF, a CSV file, or rows pasted from Excel) and see the payments worth a
look, with the reason for each: unusual charges, double charges and monthly price rises. It works in any currency and
needs no account.

A PDF is read in the browser with [pdf.js](https://mozilla.github.io/pdf.js/), including a locked e-statement once you
type its password. A PDF has no table inside, only words at positions, so [`table.ts`](frontend/src/check/table.ts)
rebuilds it and the column choices stay open to correction. Scanned pages (pictures) cannot be read.

| Besides the warnings | |
|---|---|
| **Letter to your bank** | Mark charges as not yours and get a dispute letter to edit, copy or download |
| **Payments that repeat** | Subscriptions and rent, and what each costs a year |
| **Where the money went** | By merchant and by month, and the largest single payments |
| **Shops you trust or reported** | Trusted shops stop warning; a shop you reported is flagged next time. Kept on your device |
| **Report** | Print it or save it as a PDF |

**The file never leaves the browser.** The model runs on the page itself and nothing is sent. The copy at
`/check.html` goes further: its security policy makes the browser refuse every network request.

![Findings for the example statement](docs/screenshots/check-statement.png)

```mermaid
flowchart LR
    subgraph browser["Your browser"]
        pdf["Statement PDF"] --> table["Rebuild the table"] --> parse
        file["Statement CSV"] --> parse["Read columns, dates, amounts"]
        parse --> features["Compare each payment<br/>with the rest of the statement"]
        features --> model["Gradient-boosted trees"]
        parse --> billing["Charged twice?<br/>Price went up?"]
        model --> list["Payments to look at, with reasons"]
        billing --> list
    end
    train["Training on simulated card histories"] -. "model.json, built into the page" .-> model
```

On simulated card histories from a later period than training, it found **89%** of fraud and **82%** of what it
flagged was fraud. Real statements will differ, and it cannot know that a payment is fraud:
[results and limits](docs/model-card.md#statement-checker-model). It is [live](https://sentinel-fraud-ebon.vercel.app/statement); to run it yourself,
`npm run dev` in `frontend/` and open `/statement`. A [locked-down copy](https://sentinel-fraud-ebon.vercel.app/check.html) (`/check.html`) holds only the
checker, under a policy that makes the browser itself block every connection.

## Is this message a scam?

Paste an SMS, WhatsApp message or email in Arabic or English at `/message`. No account: it is judged inside the
browser tab and sent nowhere.

![The message check: a fake InstaPay message marked as likely a scam](docs/screenshots/message.png)

It makes two separate judgements, because they rest on different evidence:

| | How | What it catches |
|---|---|---|
| **Scam warnings** | Fixed rules in [`scam.ts`](frontend/src/message/scam.ts) | Asking for a code or password, disguised links, pressure in a company's name, prizes, requests for money |
| **Business message or personal** | 442 weights: logistic regression on runs of characters, learned from [real messages](data/README.md) | Adverts and automatic notices with no warning signs |

Measured on messages kept aside from training:

| Held-out set | Messages | Business or spam found | Personal wrongly marked | Given a warning: spam / personal |
|---|---|---|---|---|
| Egypt (the authors' split) | 2,843 | 98.8% | 0% | 45% / 0% |
| English (UCI, repeats removed) | 1,028 | 90.3% | 0.7% | 27% / 0.1% |

Read these with care. Neither dataset labels fraud, so **how many real scams the rules catch is not measured**;
they are checked against made-up examples of the frauds banks warn about. Most spam in the data is advertising,
which rightly gets no scam warning. The model's high scores come from how recognisable business texts are. The
rules were adjusted by looking at training messages only.

### On your phone

Install the site from the browser menu. The message and statement checks then work with no connection, and on
Android the **Share** button of your messages app can send a suspicious text straight to the check. The text stays
on the phone: [`sw.js`](frontend/src/sw.js) passes it on in the part of the address after `#`, which is never sent
to a server. The same worker keeps only the site's own files, never anything the API answers.

## Ten languages

The console and the statement page speak English, العربية, 简体中文, हिन्दी, Español, Français, Deutsch, Italiano,
Português and Русский. Arabic is laid out right to left, while charts and score bars stay left to right. On the
statement page you pick your bank's country, which settles how dates and numbers in the file are read; Arabic digits
are understood. Each language is one JSON file in [`frontend/src/i18n/locales/`](frontend/src/i18n/locales/), loaded
only when chosen, and a test fails if one misses a string.

The translations were written with machine help and have **not yet been reviewed by native speakers**. Corrections
are welcome: edit the JSON file.

## When something goes wrong

Every failure is told as a sentence, in the chosen language, with what to do next. Raw codes and technical text never
reach the screen.

| What happens | What you see |
|---|---|
| A field is wrong | Which field, and what it needs |
| No connection, or the server is too slow | Said plainly, with "Try again" |
| The server or database fails | An apology and a code your administrator can find in the logs |
| An Excel or PDF file is chosen instead of CSV | How to save it as CSV |
| A page crashes | A message and "Reload the page"; the menu keeps working |

The server writes the sentences in English with their values apart, so the browser can translate them; a test fails if
a new one has no translation.

## What is in it

| Area | Highlights |
|---|---|
| Modelling | Eight model families tuned with Optuna on expanding time windows, Platt calibration, cost-based threshold, SHAP reasons, drift monitoring |
| API | FastAPI in layers (services depend on interfaces); single, batch and CSV scoring; review queue; CSV export |
| Console | React 19 and TypeScript; light and dark; works on a phone |
| Security | Argon2id, short-lived tokens with rotating refresh cookies, roles, audit log, rate limits, strict Content-Security-Policy |
| Operations | Three API replicas behind nginx, PostgreSQL, Redis, Prometheus metrics, Terraform for three clouds |
| Quality gates | Tests, lint, end-to-end container checks, CodeQL, Bandit, dependency audits, gitleaks, Trivy, OWASP ZAP |

## Architecture

A prediction, from the browser to the database:

```mermaid
sequenceDiagram
    participant A as Analyst
    participant N as nginx
    participant S as API replica
    participant R as Redis
    participant M as Model
    participant D as PostgreSQL
    A->>N: POST /api/v1/predictions
    N->>N: Flood limit per address
    N->>S: Least busy of three replicas
    S->>R: Rate limit for this user
    S->>S: Check token, role and input bounds
    S->>M: Score and explain
    M-->>S: Probability and reasons
    S->>D: Store the decision
    S-->>A: Decision with reasons
```

What every change passes before it can reach `main`:

```mermaid
flowchart LR
    pr["Pull request"] --> quality["Lint and tests"]
    pr --> code["CodeQL, Bandit, dependency audit, gitleaks"]
    pr --> stack["Three replicas end to end, accessibility audit"]
    pr --> images["Trivy and OWASP ZAP"]
    pr --> cloud["Terraform: mocked tests, tflint, Trivy, Checkov"]
    quality & code & stack & images & cloud --> main["main"]
    main --> tag["Version tag"] --> release["Images with provenance and SBOM"]
```

```mermaid
flowchart LR
    user([Analyst]) -->|HTTPS| proxy[nginx<br/>console + rate limit]
    proxy -->|least connections| api1[API]
    proxy --> api2[API]
    proxy --> api3[API]
    api1 & api2 & api3 --> db[(PostgreSQL)]
    api1 & api2 & api3 --> redis[(Redis<br/>rate limits)]
    train[Training pipeline] -->|native model files + SHA-256| api1 & api2 & api3
```

The layers, the request path and how to add a model are in [docs/architecture.md](docs/architecture.md).

## Quick start

Trained models are included, so you need neither the dataset nor a training run.

```bash
git clone https://github.com/GeorgeEkramy/credit-card-fraud-detection.git
cd credit-card-fraud-detection
cp .env.example .env        # fill in the three secrets, for example with: openssl rand -hex 32
docker compose up --build --wait
```

Open <http://localhost:8080> and sign in as `admin` with your `FRAUD_ADMIN_PASSWORD`. On the **Score** page,
"Legitimate example" and "Fraud example" load real held-out transactions.

<details>
<summary>Run without Docker (Python 3.13, Node 24)</summary>

```bash
python -m venv .venv && . .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
export FRAUD_ADMIN_PASSWORD='use-12-or-more-characters'   # PowerShell: $env:FRAUD_ADMIN_PASSWORD='...'
uvicorn app.main:create_app --factory                 # API on http://localhost:8000, docs at /docs
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev                                           # console on http://localhost:5173
```

This uses SQLite and in-memory rate limits.

</details>

### Train it yourself

[Download the data](data/README.md), then:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[train]"
python -m fraud_ml.train          # about an hour on a laptop CPU; replaces the files in artifacts/
python -m fraud_ml.figures        # redraws docs/figures (needs both datasets and Node)
```

## API

All paths start with `/api/v1`. Send the access token as `Authorization: Bearer <token>`.

| Method and path | Purpose |
|---|---|
| `POST /auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` | Sessions |
| `GET`, `POST /auth/keys`, `DELETE /auth/keys/{id}` | Your API keys |
| `GET`, `POST`, `DELETE /auth/webhook`, `POST /auth/webhook/test` | Where to send alerts |
| `POST /predictions` | Score one transaction |
| `POST /predictions/batch`, `/predictions/upload` | Score up to 1,000 as JSON or CSV |
| `GET /predictions`, `/predictions/{id}`, `/predictions/summary` | History and totals |
| `PATCH /predictions/{id}/review` | Record the analyst's verdict |
| `GET /predictions/export.csv` | Export, safe to open in a spreadsheet |
| `POST /guard/score` | Approve, review or block one payment from the card's history |
| `GET /guard/recent`, `/guard/summary`, `/guard/policy` | Latest decisions; totals and how often a flag was right; cost settings |
| `POST /guard/policy/preview`, `PATCH /guard/policy` | Try costs; save them (administrators only) |
| `GET /model`, `/model/samples`, `/model/drift` | Model card, example transactions, drift |
| `POST /credit/{business,cardholder,company}/score`, `/batch` | Repayment risk for one borrower or up to 1,000 |
| `GET /credit/models`, `/credit/history` | Inputs and quality of each model; your own assessments |
| `GET`, `POST /users`, `PATCH /users/{id}`, `GET /audit` | Administrators only |

### Real-time guard

Send each payment as it happens, with a token for the card (never the card number) and the time with the cardholder's
UTC offset:

```json
{"card_id": "tok_8f3a", "amount": 4500, "currency": "EGP", "merchant": "Gadget Depot",
 "category": "shopping_net", "at": "2026-05-04T23:10:00+02:00"}
```

The answer holds the probability of fraud, the cheapest action (`approve`, `review` or `block`), the expected cost of
each and the reasons. The [model card](docs/model-card.md#real-time-guard) says how well it works, on simulated data.

**Any country.** An administrator picks the cardholders' country and the currency of the costs. 4,500 Egyptian pounds
is not 4,500 dollars, so amounts are converted by purchasing power before the model sees them, and costs are worked
out in your own currency. The table behind it covers 249 countries and territories and 145 currencies, generated from
[World Bank](https://data.worldbank.org/indicator/PA.NUS.PRVT.PP) figures (CC BY 4.0) and Unicode CLDR by
[`countries.py`](ml/fraud_ml/countries.py).

### API keys

For a till, a shop or a script that cannot sign in. Make one on the account page and send it in place of the token:

```bash
curl https://your-server/api/v1/guard/score \
  -H "Authorization: Bearer $SENTINEL_KEY" -H "Content-Type: application/json" \
  -d '{"card_id": "tok_8f3a", "amount": 4500, "currency": "EGP", "merchant": "Gadget Depot",
       "category": "shopping_net", "at": "2026-05-04T23:10:00+02:00"}'
```

A key works on `POST /predictions`, `/predictions/batch` and `/guard/score` and nowhere else. It is shown once and
stored only as a keyed digest (HMAC with a server secret, so changing `FRAUD_JWT_SECRET` ends every key); an account
has at most five; resetting a forgotten password deletes them all.

### Alerts to your system

Save an `https://` address on the account page and every payment the guard says to `review` or `block` is posted to
it, a moment after the answer. Slack, Google Chat and Mattermost incoming-webhook addresses show it as a message.

```json
{"event": "payment.flagged", "text": "Sentinel: block the payment of 4,500.00 EGP at Gadget Depot (...)",
 "decision": {"card_id": "tok_8f3a", "action": "block", "probability": 0.91}}
```

Check that it came from us: `X-Sentinel-Signature` is `sha256=` and the HMAC-SHA256, under your signing secret, of
`X-Sentinel-Timestamp`, a dot and the body. Refuse old timestamps.

```python
expected = "sha256=" + hmac.new(secret.encode(), f"{timestamp}.".encode() + body, "sha256").hexdigest()
ok = hmac.compare_digest(expected, signature) and time.time() - int(timestamp) < 300
```

An alert is tried once, with a 5 second limit and no retries, and the account page shows whether the last one
arrived. Keep the history in Sentinel as the record, not the alerts.

`/healthz`, `/readyz` and `/metrics` sit outside `/api/v1`; the proxy forwards only `/healthz` of these. Interactive
documentation is at `/docs` outside production.

## Accounts

With `FRAUD_SIGNUP=true` anyone can create an account. No email address is asked for.

| What | How it works |
|---|---|
| Sign up | Username and a password of at least 12 characters; 5 new accounts per address per hour |
| Forgotten password | A recovery code, shown once at sign-up, sets a new one. It works once and a new code replaces it |
| Two-step sign-in | Optional code from an authenticator app (TOTP, RFC 6238), set up by scanning a picture. Each code works once, 20 tries a day, the secret is encrypted at rest. The recovery code turns it off if the phone is lost |
| Privacy | Transactions, cards and reviews are visible only to their account (and the administrator). Another account asking for them gets "not found" |
| Account page | Change the password (signs out other devices), make a new recovery code, manage API keys and alerts, delete the account and its records |
| Demo | A shared account that cannot be changed or deleted, and never sees other people's names |

With sign-up off (the default) the server is one team's console: administrators create the analysts, who share the
review queue.

An administrator can turn any account but their own off and on again. It takes effect on that account's next request,
whether it signs in with a password, an open session or an API key.

## Configuration

Environment variables; see [`config.py`](backend/app/core/config.py) for all of them.

| Variable | Default | Meaning |
|---|---|---|
| `FRAUD_JWT_SECRET` | none | Signs tokens, encrypts authenticator secrets and keys API key digests; at least 32 characters, required in production. Changing it ends API keys and turns two-step codes off until reset |
| `FRAUD_ADMIN_PASSWORD` | none | Creates the first administrator (12+ characters) |
| `FRAUD_DATABASE_URL` | local SQLite | PostgreSQL in Compose and the cloud |
| `FRAUD_RATE_LIMIT_STORAGE` | `memory://` | Redis URL, so limits hold across replicas |
| `FRAUD_ALLOWED_HOSTS` | localhost | Accepted `Host` headers |
| `FRAUD_SIGNUP` | `false` | `true` lets anyone create an account; each then sees only their own records |
| `FRAUD_LIMIT_PREDICT` | `120/minute` | Scoring limit per user |
| `FRAUD_MAX_BATCH_SIZE` | `1000` | Transactions per batch |
| `EDGE_RATE` | `30r/s` | Requests per client address at the proxy |
| `API_REPLICAS` | `3` | API containers in Compose |

## Security

Passwords are hashed with Argon2id and accounts can add a second step. Defences are written against the OWASP Top 10, tested, and scanned on every pull request: parameterised queries
only, typed and bounded input, no HTML rendering of user text, CSV formula neutralising, body and rate limits,
model files that are never unpickled, and card numbers refused by the real-time guard. See the [threat model](docs/security/threat-model.md), the
[review checklist](docs/security/code-review-checklist.md) and how to [report a vulnerability](SECURITY.md).

## Accessibility

Every pull request audits every page in a real browser: [axe](https://github.com/dequelabs/axe-core) rules for WCAG
2.2 levels A, AA and AAA, no sideways scrolling at 320px, 44px touch targets and a focus outline that is never
covered, in light and dark ([`a11y_audit.py`](deploy/a11y_audit.py)). Text keeps at least 7:1 contrast. A session
lasts 7 days, so nobody loses work to a short time-out. The audit runs again in Arabic, right to left.

An automated audit cannot prove conformance. The pages have not yet been tested with a screen reader by people who
rely on one.

## Performance

| API replicas (1 CPU each) | Requests/s | p95 latency | Failures |
|---:|---:|---:|---:|
| 1 | 57 | 720 ms | 0 |
| 3 | 207 | 210 ms | 0 |

30 concurrent clients on one shared 4 vCPU CI runner; method and caveats in [docs/performance.md](docs/performance.md).

## Deploy to the cloud

### The live site: one container on Vercel

[`Dockerfile.vercel`](Dockerfile.vercel) builds the web app and the API into one image, served from one origin with the
same security headers as the nginx setup. CI builds it and runs the end-to-end security checks against it on every
pull request.

```bash
vercel link                                  # once
vercel project update --framework container  # once: otherwise only static files are published
vercel deploy --prod
```

| Variable | What it does |
|---|---|
| `FRAUD_JWT_SECRET` | Required. 32 or more random characters |
| `FRAUD_ADMIN_PASSWORD` | Creates the first administrator |
| `FRAUD_ALLOWED_HOSTS` | `["*.vercel.app"]` |
| `FRAUD_DEMO` | `true` lets visitors in without an account |
| `FRAUD_SIGNUP` | `true` lets visitors create their own account. Needs `DATABASE_URL` |
| `DATABASE_URL` | A PostgreSQL address, for example from Neon. Without it every server copy keeps its own temporary file: data is lost when it sleeps, and accounts cannot work |
| `PORT` | `8000` |

**The demo account** can score, review and read the admin screens. It cannot add users or change the saved guard
costs, and it does not see other people's addresses. All visitors share it, so what one types another can read.

### Full infrastructure with Terraform

Terraform for [AWS](infra/aws) (ECS Fargate), [Azure](infra/azure) (Container Apps) and
[Google Cloud](infra/gcp) (Cloud Run): autoscaled replicas, managed database and cache with TLS, a web application
firewall, alarms, and no passwords in the Terraform state. Every pull request lints, policy-scans and tests them
against mocked clouds; they **have not been applied to a live account**. See [infra/README.md](infra/README.md).

## Project structure

```
ml/          training pipelines, features and serving code (shared, so they cannot drift apart)
backend/     FastAPI: api -> services -> domain <- infrastructure
frontend/    React console and the statement checker (src/check)
artifacts/   trained models and model card
notebooks/   exploratory analysis and model comparison, with outputs
deploy/      Dockerfiles, nginx, end-to-end checks
infra/       Terraform per cloud
loadtest/    Locust scenario
docs/        architecture, model card, threat model, performance
```

## Development

```bash
pip install -e ".[train,dev]"
ruff check . && ruff format --check . && pytest
cd frontend && npm run lint && npm test && npm run build
```

`main` only accepts pull requests whose checks pass. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Limitations

- Two days of European transactions from 2013, with anonymised features. Retrain on your own data before drawing
  conclusions about your own fraud.
- Labels arrive late in real life; the verdicts collected here are not yet fed back into training.
- Not PCI DSS certified, and not load tested at production scale.
- The message check reads Arabic and English only, and its warning rules are not measured on real scams.
- iPhones do not let a web app receive shared text; paste it instead.

## Data and licence

Data: [ULB Machine Learning Group](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud), Open Database
License ([details and citation](data/README.md)). Text messages: [Arabic SMS Spam Dataset](https://zenodo.org/records/24934692)
and [SMS Spam Collection](https://archive.ics.uci.edu/dataset/228), both CC BY 4.0. Code: [MIT](LICENSE).
