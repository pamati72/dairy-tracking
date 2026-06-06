variable "name_prefix" {
  description = "Prefix used to name AWS resources (e.g. 'dairyfarm-prod')."
  type        = string
}

variable "force_destroy" {
  description = "When true, allow `terraform destroy` to delete the bucket even if it contains objects. Keep false for prod."
  type        = bool
  default     = false
}

variable "noncurrent_version_expiration_days" {
  description = "Days after which old versions of objects (from versioning) are deleted."
  type        = number
  default     = 90
}

variable "tags" {
  description = "Tags applied to all resources."
  type        = map(string)
  default     = {}
}
