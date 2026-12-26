variable "subscription_id" {
  type = string
}

variable "name" {
  type    = string
  default = "fraud"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,13}$", var.name))
    error_message = "Use 2-14 lower-case letters, digits or dashes: resource names are derived from it."
  }
}

variable "location" {
  type    = string
  default = "westeurope"
}

variable "domain" {
  type    = string
  default = ""
}

variable "api_image" {
  type    = string
  default = "ghcr.io/georgeekramy/credit-card-fraud-detection-api:1.0.0"
}

variable "web_image" {
  type    = string
  default = "ghcr.io/georgeekramy/credit-card-fraud-detection-web:1.0.0"
}

variable "min_replicas" {
  type    = number
  default = 2
}

variable "max_replicas" {
  type    = number
  default = 6
}

variable "db_sku" {
  type    = string
  default = "B_Standard_B1ms"
}

variable "redis_sku" {
  type    = string
  default = "Balanced_B0"
}

variable "deployer_ip_ranges" {
  type        = list(string)
  description = "Public address of the machine running Terraform, which writes the secrets into Key Vault."
}
