# Performance

## Load test results

30 clients, each sending its next request as soon as the previous one returns, for 90 seconds against the full
Docker Compose stack (nginx, API, PostgreSQL, Redis). Mix: 10 scorings to 1 summary and 1 history read. Each API
replica is limited to 1 CPU.

| API replicas | Requests/s | Predictions/s | p50 | p95 | p99 | Failures |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 57 | 48 | 510 ms | 720 ms | 880 ms | 0 of 5,129 |
| 3 | 207 | 172 | 140 ms | 210 ms | 280 ms | 0 of 18,527 |

Measured on a GitHub-hosted 4 vCPU runner that also ran the load generator, database and proxy, so read the figures
as a comparison and a lower bound, not as what a given cloud size will deliver.

With one replica the clients are queueing: latency is waiting time, not scoring time.

## Where the time goes

| Step, one transaction on one core | Time |
|---|---:|
| Scoring with the three models | about 1 ms |
| Explaining the score (TreeSHAP) | about 18 ms |

A batch therefore explains only its alerts: 1,000 transactions with 1% alerts take 0.18 s instead of 10.2 s.

## Reproduce

Run the **Load test** workflow from the Actions tab, or locally:

```bash
EDGE_RATE=100000r/s FRAUD_LIMIT_PREDICT=1000000/minute FRAUD_LIMIT_DEFAULT=1000000/minute docker compose up -d --build --wait
pip install locust
FRAUD_ADMIN_PASSWORD=... locust -f loadtest/locustfile.py --headless --users 30 --spawn-rate 10 --run-time 90s --host http://localhost:8080
```

## If more throughput is needed

1. Add replicas (they hold no state), then database connections and size.
2. Make explanations optional for machine-to-machine callers: scoring alone is over ten times cheaper.
3. Move history writes to a queue if the database becomes the bottleneck.
