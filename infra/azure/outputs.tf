output "url" {
  value = "https://${local.fqdn}"
}

output "key_vault" {
  value       = azurerm_key_vault.this.name
  description = "Holds the first administrator's password under the name admin-password."
}
