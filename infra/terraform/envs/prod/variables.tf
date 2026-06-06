variable "project" {
  type    = string
  default = "dairy"
}

variable "environment" {
  type    = string
  default = "prod"
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

# Network
variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "single_nat_gateway" {
  description = "Use one NAT to save ~$33/mo (trades AZ-level redundancy). Set false for prod."
  type        = bool
  default     = false
}

# Backend
variable "app_port" {
  type    = number
  default = 8000
}

variable "backend_image_tag" {
  description = "ECR tag of the backend image to deploy. CI/CD overrides with the git SHA."
  type        = string
  default     = "latest"
}

variable "task_cpu" {
  type    = number
  default = 512
}

variable "task_memory" {
  type    = number
  default = 1024
}

variable "desired_count" {
  type    = number
  default = 2
}

variable "ocr_engine" {
  type    = string
  default = "textract"
}

variable "seed_default_owner" {
  type    = bool
  default = true
}

variable "cors_origins" {
  description = "Allowed CORS origins as a JSON-array string. Replace with your CloudFront URL post-deploy."
  type        = string
  default     = "[\"*\"]"
}

# Database
variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_allocated_storage" {
  type    = number
  default = 20
}

variable "db_multi_az" {
  type    = bool
  default = false
}

variable "db_backup_retention_period" {
  type    = number
  default = 7
}

variable "db_deletion_protection" {
  type    = bool
  default = true
}

# TLS
variable "alb_acm_certificate_arn" {
  description = "ACM cert ARN in the *same region* as the ALB. Empty = HTTP only."
  type        = string
  default     = ""
}

variable "cloudfront_acm_certificate_arn" {
  description = "ACM cert ARN in us-east-1 (CloudFront requirement). Empty = default *.cloudfront.net cert."
  type        = string
  default     = ""
}

variable "cloudfront_aliases" {
  type    = list(string)
  default = []
}

# -----------------------------------------------------------------------------
# Documents (AP workflow) — S3 + notifications
# -----------------------------------------------------------------------------
variable "documents_s3_key_prefix" {
  description = "Object key prefix for AP documents. All uploads land under this prefix."
  type        = string
  default     = "documents/"
}

variable "documents_noncurrent_version_expiration_days" {
  description = "Days to keep old object versions before deletion."
  type        = number
  default     = 90
}

variable "notification_backend" {
  description = "Where to send payment-due emails. 'ses' for production, 'stdout' for dev (logs only)."
  type        = string
  default     = "ses"
  validation {
    condition     = contains(["ses", "stdout"], var.notification_backend)
    error_message = "notification_backend must be 'ses' or 'stdout'."
  }
}

variable "notification_from_email" {
  description = "From: address for SES-sent emails. Must be verified in SES. Required when notification_backend=ses."
  type        = string
  default     = ""
}

variable "notification_default_recipients" {
  description = "Default To: addresses for payment-due notifications, as a JSON-array string."
  type        = string
  default     = "[]"
}
