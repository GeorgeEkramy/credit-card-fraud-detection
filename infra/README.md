# Cloud deployment

The same two images (console and API) run on AWS, Azure or Google Cloud. Pick one directory.

| | [AWS](aws) | [Azure](azure) | [Google Cloud](gcp) |
|---|---|---|---|
| Compute | ECS Fargate | Container Apps | Cloud Run |
| TLS and load balancing | ALB + your ACM certificate | built-in ingress | built-in ingress |
| Database | RDS PostgreSQL | PostgreSQL Flexible Server | Cloud SQL |
| Rate-limit store | ElastiCache (TLS) | Managed Redis (TLS, private endpoint) | Memorystore (private network) |
| Secrets | Secrets Manager | Key Vault + managed identity | Secret Manager + service account |
| Autoscaling | CPU target, 2 to 6 tasks | concurrency, 2 to 6 replicas | concurrency, 1 to 6 instances |

**Status:** CI runs `terraform fmt`, `terraform validate` and a Trivy configuration scan on all three. They have
**not** been applied to a live cloud account, so treat the first `apply` as untested: quotas, regional
availability and IAM permissions are only checked then.

## Deploy

```bash
cd infra/aws            # or azure, gcp
terraform init
terraform plan  -out tf.plan -var certificate_arn=arn:aws:acm:...   # azure: -var subscription_id=... -var 'deployer_ip_ranges=["<your ip>"]'  gcp: -var project=...
terraform apply tf.plan
```

The images default to `ghcr.io/georgeekramy/credit-card-fraud-detection-{api,web}`. Override `api_image` and
`web_image` to use your own registry.

The first administrator's password is generated and stored in the cloud's secret manager; read it there.

## Before using this for real

- **State holds secrets.** Use an encrypted remote backend with restricted access, never a local file in git.
- **These resources cost money** while they exist (NAT gateway, load balancer, database, cache). Run
  `terraform destroy` after a demo; set `deletion_protection=false` first where the variable exists.
- Turn on `high_availability`, narrow `allowed_cidr` (AWS), add a web application firewall and alarms.
