# Credit Card Fraud Detection

[![CI](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/ci.yml/badge.svg)](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/ci.yml)
[![Security](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/security.yml/badge.svg)](https://github.com/GeorgeEkramy/credit-card-fraud-detection/actions/workflows/security.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab)
![React 19](https://img.shields.io/badge/react-19-149eca)
[![License: MIT](https://img.shields.io/badge/license-MIT-2da44e)](LICENSE)

Scores card transactions for fraud, explains every alert, and gives analysts a console to review them. Anyone can
also [check their own statement](#check-my-statement) privately in the browser. It covers
the whole path: data analysis, model selection, a hardened API, a React console, containers, load and security
testing, and Terraform for AWS, Azure and Google Cloud.

![Overview page of the analyst console](docs/screenshots/overview.png)

## Results

Measured once on the most recent 20% of transactions (56,746, of which 74 are fraud), which played no part in any
choice.

| Metric | Value |
|---|---|
| PR-AUC | **0.803** (95% interval 0.714 to 0.882) |
| ROC-AUC | 0.991 |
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

## The console

| Score one transaction, with reasons | Review history |
|---|---|
| ![Scoring page showing a flagged transaction and why](docs/screenshots/score.png) | ![Transaction history](docs/screenshots/history.png) |
| **Monitor data drift** | **Dark theme** |
| ![Drift monitoring page](docs/screenshots/monitoring.png) | ![Overview in the dark theme](docs/screenshots/overview-dark.png) |

## Check my statement

Anyone can load a bank or card statement (CSV) and see the payments worth a look, with the reason for each:
unusual charges, double charges and monthly price rises. It works in any currency and needs no account.

**The file never leaves the browser.** The model runs on the page itself, and the page's security policy forbids
it from making any network request.

![Findings for the example statement](docs/screenshots/check-statement.png)

```mermaid
flowchart LR
    subgraph browser["Your browser"]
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
[results and limits](docs/model-card.md#statement-checker-model). Run it with `npm run dev` in `frontend/` and open
`/check.html`.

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
```

## API

All paths start with `/api/v1`. Send the access token as `Authorization: Bearer <token>`.

| Method and path | Purpose |
|---|---|
| `POST /auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` | Sessions |
| `POST /predictions` | Score one transaction |
| `POST /predictions/batch`, `/predictions/upload` | Score up to 1,000 as JSON or CSV |
| `GET /predictions`, `/predictions/{id}`, `/predictions/summary` | History and totals |
| `PATCH /predictions/{id}/review` | Record the analyst's verdict |
| `GET /predictions/export.csv` | Export, safe to open in a spreadsheet |
| `GET /model`, `/model/samples`, `/model/drift` | Model card, example transactions, drift |
| `GET`, `POST /users`, `GET /audit` | Administrators only |

`/healthz`, `/readyz` and `/metrics` sit outside `/api/v1`; the proxy forwards only `/healthz` of these. Interactive
documentation is at `/docs` outside production.

## Configuration

Environment variables; see [`config.py`](backend/app/core/config.py) for all of them.

| Variable | Default | Meaning |
|---|---|---|
| `FRAUD_JWT_SECRET` | none | Signs tokens; at least 32 characters, required in production |
| `FRAUD_ADMIN_PASSWORD` | none | Creates the first administrator (12+ characters) |
| `FRAUD_DATABASE_URL` | local SQLite | PostgreSQL in Compose and the cloud |
| `FRAUD_RATE_LIMIT_STORAGE` | `memory://` | Redis URL, so limits hold across replicas |
| `FRAUD_ALLOWED_HOSTS` | localhost | Accepted `Host` headers |
| `FRAUD_LIMIT_PREDICT` | `120/minute` | Scoring limit per user |
| `FRAUD_MAX_BATCH_SIZE` | `1000` | Transactions per batch |
| `EDGE_RATE` | `30r/s` | Requests per client address at the proxy |
| `API_REPLICAS` | `3` | API containers in Compose |

## Security

Defences are written against the OWASP Top 10, tested, and scanned on every pull request: parameterised queries
only, typed and bounded input, no HTML rendering of user text, CSV formula neutralising, body and rate limits,
and model files that are never unpickled. See the [threat model](docs/security/threat-model.md), the
[review checklist](docs/security/code-review-checklist.md) and how to [report a vulnerability](SECURITY.md).

## Accessibility

Every pull request audits every page in a real browser: [axe](https://github.com/dequelabs/axe-core) rules for WCAG
2.2 levels A, AA and AAA, no sideways scrolling at 320px, 44px touch targets and a focus outline that is never
covered, in light and dark ([`a11y_audit.py`](deploy/a11y_audit.py)). Text keeps at least 7:1 contrast. A session
lasts 7 days, so nobody loses work to a short time-out.

An automated audit cannot prove conformance. The pages have not yet been tested with a screen reader by people who
rely on one.

## Performance

| API replicas (1 CPU each) | Requests/s | p95 latency | Failures |
|---:|---:|---:|---:|
| 1 | 57 | 720 ms | 0 |
| 3 | 207 | 210 ms | 0 |

30 concurrent clients on one shared 4 vCPU CI runner; method and caveats in [docs/performance.md](docs/performance.md).

## Deploy to the cloud

Terraform for [AWS](infra/aws) (ECS Fargate), [Azure](infra/azure) (Container Apps) and
[Google Cloud](infra/gcp) (Cloud Run), each with a managed database, cache and secret store. See
[infra/README.md](infra/README.md). The configurations are validated and scanned in CI but **have not been applied
to a live account**.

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

## Data and licence

Data: [ULB Machine Learning Group](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud), Open Database
License ([details and citation](data/README.md)). Code: [MIT](LICENSE).
