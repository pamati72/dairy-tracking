variable "name_prefix" { type = string }

variable "bucket_suffix" {
  description = "Random suffix to make the bucket name globally unique (S3 bucket names are global)"
  type        = string
}

variable "alb_domain_name" {
  description = "DNS name of the ALB (e.g. dairy-prod-alb-123.us-east-1.elb.amazonaws.com)"
  type        = string
}

variable "alb_https_available" {
  description = "Set true once an ACM cert is attached to the ALB so CloudFront can speak HTTPS to it."
  type        = bool
  default     = false
}

variable "acm_certificate_arn" {
  description = "ACM cert ARN for the CloudFront viewer (must be in us-east-1). Empty = default CloudFront cert."
  type        = string
  default     = ""
}

variable "aliases" {
  description = "DNS aliases for the distribution (e.g. ['app.example.com']). Requires a matching ACM cert."
  type        = list(string)
  default     = []
}

variable "price_class" {
  type    = string
  default = "PriceClass_100" # US/Canada/Europe; cheaper than All
}

variable "force_destroy" {
  description = "Allow `terraform destroy` to delete the bucket even when non-empty. Non-prod only."
  type        = bool
  default     = false
}

variable "tags" {
  type    = map(string)
  default = {}
}
