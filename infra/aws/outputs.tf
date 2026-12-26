output "load_balancer" {
  value       = aws_lb.this.dns_name
  description = "Point your domain's CNAME here."
}

output "admin_password_secret" {
  value       = aws_secretsmanager_secret.app["FRAUD_ADMIN_PASSWORD"].name
  description = "Secrets Manager entry holding the first administrator's password."
}
