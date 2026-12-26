# Architecture

## Layers

```mermaid
flowchart TD
    routes[api/routes<br/>HTTP, validation, limits] --> services[services<br/>scoring, auth, monitoring]
    services --> ports[domain<br/>entities and interfaces]
    infra[infrastructure<br/>SQL, Redis, model files] -.implements.-> ports
    deps[api/deps<br/>composition root] -.wires.-> services
    deps -.chooses.-> infra
    services --> ml[fraud_ml<br/>features, serving, drift]
```

- **Services depend on interfaces** (`domain/ports.py`), so tests replace the model or a store without patching.
- **One composition root** (`api/deps.py` and `main.py`) is the only place concrete classes are chosen.
- **Narrow interfaces:** scoring does not know how users are stored; authentication does not know about models.

## A scoring request

```mermaid
sequenceDiagram
    participant C as Console
    participant P as nginx
    participant A as API
    participant R as Redis
    participant D as PostgreSQL
    C->>P: POST /api/v1/predictions
    P->>P: per-address limit
    P->>A: least busy replica
    A->>A: host, body size, token, schema
    A->>R: per-user limit
    A->>A: build features, score, explain
    A->>D: store decision and audit
    A-->>C: probability, decision, reasons
```

## Decisions worth knowing

| Decision | Why | Cost |
|---|---|---|
| Features are built by one function used in training and serving | No training/serving skew | Serving imports the `fraud_ml` package |
| Models are saved in their native formats and checked by SHA-256 | Loading a model never runs code | A new model type needs a loader |
| Explanations for every single scoring, only for alerts in a batch | TreeSHAP costs far more than scoring | Unflagged batch rows have no reasons |
| Replicas hold no state | Scale by adding containers | A database and Redis are required |
| A dying replica can cost one request a 502 | nginx does not retry it against the refreshed replica list | Clients should retry safe requests |
| If Redis fails, each replica limits on its own | The service keeps protecting itself | Limits are looser until Redis returns |
| The console and API share one origin | No cross-origin access; strict cookies work | The proxy is required |

## Adding a model family

1. Write a trainer in `ml/fraud_ml/trainers.py` (it registers itself in `TRAINERS`).
2. If it should be deployable, register a loader for its file format in `ml/fraud_ml/serving.py` (`LOADERS`).
3. Give it a trial budget in `ml/configs/train.yaml` and train.

The pipeline, API and console need no change.
