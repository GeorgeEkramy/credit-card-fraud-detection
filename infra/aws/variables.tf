variable "name" {
  type    = string
  default = "fraud"
}

variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "certificate_arn" {
  type        = string
  description = "ACM certificate for HTTPS. Required: the session cookie is only sent over TLS."
}

variable "domain" {
  type        = string
  default     = ""
  description = "Your DNS name for the load balancer, added to the allowed hosts."
}

variable "api_image" {
  type    = string
  default = "ghcr.io/georgeekramy/credit-card-fraud-detection-api:1.0.0"
}

variable "web_image" {
  type    = string
  default = "ghcr.io/georgeekramy/credit-card-fraud-detection-web:1.0.0"
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "allowed_cidr" {
  type        = string
  default     = "0.0.0.0/0"
  description = "Who may reach the console. Narrow this to an office or VPN range where possible."
}

variable "min_replicas" {
  type    = number
  default = 2
}

variable "max_replicas" {
  type    = number
  default = 6
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "redis_node_type" {
  type    = string
  default = "cache.t4g.micro"
}

variable "high_availability" {
  type    = bool
  default = false
}

variable "deletion_protection" {
  type    = bool
  default = true
}
