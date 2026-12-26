# Google Cloud: Cloud Run (TLS, console + API sidecar) -> Cloud SQL PostgreSQL and Memorystore,
# both on private addresses. Secrets live in Secret Manager.

terraform {
  required_version = ">= 1.9"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 8.12" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
  }
}

provider "google" {
  project = var.project
  region  = var.region
}

data "google_project" "this" { project_id = var.project }

locals {
  labels = { app = var.name, managed_by = "terraform" }
  host   = "${var.name}-${data.google_project.this.number}.${var.region}.run.app" # Cloud Run's deterministic URL
  # Cloud Run pulls from Artifact Registry, which mirrors the public images on ghcr.io.
  mirror = "${var.region}-docker.pkg.dev/${var.project}/${google_artifact_registry_repository.ghcr.repository_id}"
  secrets = {
    FRAUD_JWT_SECRET         = random_password.jwt.result
    FRAUD_ADMIN_PASSWORD     = random_password.admin.result
    FRAUD_DATABASE_URL       = "postgresql+psycopg://fraud:${random_password.db.result}@${google_sql_database_instance.this.private_ip_address}:5432/fraud?sslmode=require"
    FRAUD_RATE_LIMIT_STORAGE = "redis://:${google_redis_instance.this.auth_string}@${google_redis_instance.this.host}:${google_redis_instance.this.port}"
  }
}

resource "google_project_service" "this" {
  for_each = toset([
    "artifactregistry", "compute", "redis", "run", "secretmanager", "servicenetworking", "sqladmin",
  ])
  service            = "${each.key}.googleapis.com"
  disable_on_destroy = false
}

resource "random_password" "jwt" {
  length  = 64
  special = false
}

resource "random_password" "admin" {
  length  = 24
  special = false
}

resource "random_password" "db" {
  length  = 32
  special = false
}

# --- Network -------------------------------------------------------------------------------------

resource "google_compute_network" "this" {
  name                    = var.name
  auto_create_subnetworks = false
  depends_on              = [google_project_service.this]
}

resource "google_compute_subnetwork" "this" {
  name                     = var.name
  network                  = google_compute_network.this.id
  ip_cidr_range            = "10.40.0.0/24"
  private_ip_google_access = true
  log_config {
    aggregation_interval = "INTERVAL_10_MIN"
    flow_sampling        = 0.5
  }
}

resource "google_compute_global_address" "services" {
  name          = "${var.name}-services"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 16
  network       = google_compute_network.this.id
}

resource "google_service_networking_connection" "this" {
  network                 = google_compute_network.this.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.services.name]
}

# --- Data ----------------------------------------------------------------------------------------

resource "google_sql_database_instance" "this" {
  name                = var.name
  database_version    = "POSTGRES_17"
  deletion_protection = var.deletion_protection
  depends_on          = [google_service_networking_connection.this]

  settings {
    tier              = var.db_tier
    edition           = "ENTERPRISE"
    availability_type = var.high_availability ? "REGIONAL" : "ZONAL"
    disk_autoresize   = true
    user_labels       = local.labels
    ip_configuration {
      ipv4_enabled    = false
      private_network = google_compute_network.this.id
      ssl_mode        = "ENCRYPTED_ONLY"
    }
    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
    }
  }
}

resource "google_sql_database" "this" {
  name     = "fraud"
  instance = google_sql_database_instance.this.name
}

resource "google_sql_user" "this" {
  name     = "fraud"
  instance = google_sql_database_instance.this.name
  password = random_password.db.result
}

# Traffic to Memorystore stays on the private network and needs the AUTH string.
resource "google_redis_instance" "this" {
  name               = var.name
  tier               = var.high_availability ? "STANDARD_HA" : "BASIC"
  memory_size_gb     = 1
  redis_version      = "REDIS_7_2"
  authorized_network = google_compute_network.this.id
  connect_mode       = "PRIVATE_SERVICE_ACCESS"
  auth_enabled       = true
  labels             = local.labels
  depends_on         = [google_service_networking_connection.this]
}

# --- Secrets and identity ------------------------------------------------------------------------

resource "google_service_account" "app" {
  account_id   = "${var.name}-app"
  display_name = "Fraud console runtime (can only read its own secrets)"
}

resource "google_secret_manager_secret" "app" {
  for_each  = toset(["FRAUD_JWT_SECRET", "FRAUD_ADMIN_PASSWORD", "FRAUD_DATABASE_URL", "FRAUD_RATE_LIMIT_STORAGE"])
  secret_id = "${var.name}-${lower(replace(each.key, "_", "-"))}"
  labels    = local.labels
  replication {
    auto {}
  }
  depends_on = [google_project_service.this]
}

resource "google_secret_manager_secret_version" "app" {
  for_each    = google_secret_manager_secret.app
  secret      = each.value.id
  secret_data = local.secrets[each.key]
}

resource "google_secret_manager_secret_iam_member" "app" {
  for_each  = google_secret_manager_secret.app
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.app.member
}

# --- Compute -------------------------------------------------------------------------------------

resource "google_artifact_registry_repository" "ghcr" {
  repository_id = "${var.name}-ghcr"
  location      = var.region
  format        = "DOCKER"
  mode          = "REMOTE_REPOSITORY"
  labels        = local.labels
  remote_repository_config {
    docker_repository {
      custom_repository { uri = "https://ghcr.io" }
    }
  }
  depends_on = [google_project_service.this]
}

resource "google_cloud_run_v2_service" "this" {
  name                = var.name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = var.deletion_protection
  labels              = local.labels

  template {
    service_account                  = google_service_account.app.email
    max_instance_request_concurrency = 80

    scaling {
      min_instance_count = var.min_instances
      max_instance_count = var.max_instances
    }

    vpc_access {
      egress = "PRIVATE_RANGES_ONLY"
      network_interfaces {
        network    = google_compute_network.this.id
        subnetwork = google_compute_subnetwork.this.id
      }
    }

    containers {
      name       = "web"
      image      = "${local.mirror}/${var.web_image}"
      depends_on = ["api"]
      ports { container_port = 8080 }
      resources {
        limits = { cpu = "1", memory = "256Mi" }
      }
      env {
        name  = "API_UPSTREAM"
        value = "127.0.0.1:8000"
      }
      # Only Google's front end can reach the container, so its forwarded address is trusted.
      env {
        name  = "TRUSTED_PROXY_CIDR"
        value = "0.0.0.0/0"
      }
    }

    containers {
      name  = "api"
      image = "${local.mirror}/${var.api_image}"
      resources {
        limits = { cpu = "1", memory = "1Gi" }
      }
      env {
        name  = "FRAUD_ENVIRONMENT"
        value = "production"
      }
      env {
        name  = "FRAUD_ALLOWED_HOSTS"
        value = jsonencode(compact([local.host, var.domain, "localhost", "127.0.0.1"]))
      }
      env {
        name  = "FRAUD_CORS_ORIGINS"
        value = "[]"
      }
      env {
        name  = "FORWARDED_ALLOW_IPS"
        value = "127.0.0.1"
      }
      dynamic "env" {
        for_each = google_secret_manager_secret.app
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value.secret_id
              version = "latest"
            }
          }
        }
      }
      startup_probe {
        initial_delay_seconds = 5
        period_seconds        = 5
        failure_threshold     = 24
        http_get {
          path = "/readyz"
          port = 8000
        }
      }
    }
  }

  depends_on = [
    google_secret_manager_secret_version.app,
    google_secret_manager_secret_iam_member.app,
    google_sql_database.this,
    google_sql_user.this,
  ]
}

# The console has its own sign-in; set public = false to require Google IAM in front of it.
resource "google_cloud_run_v2_service_iam_member" "public" {
  count    = var.public ? 1 : 0
  name     = google_cloud_run_v2_service.this.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}
