variable "name_prefix" {
  type = string
}

variable "recovery_window_in_days" {
  description = "Days a deleted secret can be restored. 0 for non-prod, 7-30 for prod."
  type        = number
  default     = 0
}

variable "tags" {
  type    = map(string)
  default = {}
}
