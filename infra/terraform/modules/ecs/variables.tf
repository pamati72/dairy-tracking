variable "name_prefix" { type = string }
variable "vpc_id" { type = string }
variable "public_subnet_ids" { type = list(string) }
variable "private_subnet_ids" { type = list(string) }
variable "alb_security_group_id" { type = string }
variable "ecs_tasks_security_group_id" { type = string }

variable "image_tag" {
  description = "ECR image tag to deploy. CI/CD typically passes the git SHA."
  type        = string
  default     = "latest"
}

variable "app_port" {
  type    = number
  default = 8000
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

# DB connection (assembled into DATABASE_URL at container start)
variable "db_host" { type = string }
variable "db_port" {
  type    = number
  default = 5432
}
variable "db_name" { type = string }
variable "db_username" { type = string }

# Secrets injected into the task
variable "jwt_secret_arn" { type = string }
variable "db_password_secret_arn" { type = string }
variable "secret_arns" {
  description = "All Secrets Manager ARNs the execution role needs GetSecretValue on"
  type        = list(string)
}

# Behavior toggles
variable "ocr_engine" {
  description = "'mock' or 'textract'. Use 'textract' once you've granted IAM and confirmed costs."
  type        = string
  default     = "textract"
  validation {
    condition     = contains(["mock", "textract"], var.ocr_engine)
    error_message = "ocr_engine must be 'mock' or 'textract'."
  }
}

variable "seed_default_owner" {
  description = "Insert the owner@example.com seed user on first boot. Disable after initial setup."
  type        = bool
  default     = true
}

variable "cors_origins" {
  description = "JSON array string of allowed CORS origins (must include the CloudFront URL)"
  type        = string
  default     = "[\"*\"]"
}

variable "acm_certificate_arn" {
  description = "ACM certificate for HTTPS on the ALB. Leave empty to serve HTTP only."
  type        = string
  default     = ""
}

variable "log_retention_days" {
  type    = number
  default = 30
}

# -----------------------------------------------------------------------------
# Documents (AP workflow)
# -----------------------------------------------------------------------------
variable "documents_bucket_name" {
  description = "Name of the S3 bucket where uploaded documents are stored."
  type        = string
}

variable "documents_bucket_arn" {
  description = "ARN of the documents S3 bucket (used to scope the IAM policy)."
  type        = string
}

variable "documents_s3_key_prefix" {
  description = "Key prefix under which document objects are written; the IAM policy is scoped to it."
  type        = string
  default     = "documents/"
}

variable "notification_backend" {
  description = "'ses' or 'stdout'. Use 'ses' in production."
  type        = string
  default     = "ses"
}

variable "notification_from_email" {
  description = "Verified SES sender address. Required when notification_backend=ses."
  type        = string
  default     = ""
}

variable "notification_default_recipients" {
  description = "JSON-array string of default To: addresses for payment-due emails."
  type        = string
  default     = "[]"
}

variable "tags" {
  type    = map(string)
  default = {}
}
