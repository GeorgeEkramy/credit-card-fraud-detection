output "url" {
  value = google_cloud_run_v2_service.this.uri
}

output "admin_password_secret" {
  value       = google_secret_manager_secret.app["FRAUD_ADMIN_PASSWORD"].secret_id
  description = "Secret Manager entry holding the first administrator's password."
}
