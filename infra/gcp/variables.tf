variable "project" {
  type = string
}

variable "name" {
  type    = string
  default = "fraud"
}

variable "region" {
  type    = string
  default = "europe-west1"
}

variable "domain" {
  type    = string
  default = ""
}

variable "api_image" {
  type        = string
  default     = "georgeekramy/credit-card-fraud-detection-api:1.0.0"
  description = "Path on ghcr.io, pulled through an Artifact Registry mirror."
}

variable "web_image" {
  type    = string
  default = "georgeekramy/credit-card-fraud-detection-web:1.0.0"
}

variable "min_instances" {
  type    = number
  default = 1
}

variable "max_instances" {
  type    = number
  default = 6
}

variable "db_tier" {
  type    = string
  default = "db-f1-micro"
}

variable "high_availability" {
  type    = bool
  default = false
}

variable "deletion_protection" {
  type    = bool
  default = true
}

variable "public" {
  type    = bool
  default = true
}
