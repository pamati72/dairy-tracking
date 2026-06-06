variable "name_prefix" {
  description = "Prefix applied to every resource Name tag, e.g. 'dairy-prod'"
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.20.0.0/16"
}

variable "single_nat_gateway" {
  description = "Use one shared NAT gateway instead of one per AZ. Saves ~$33/mo; trades HA."
  type        = bool
  default     = false
}

variable "app_port" {
  description = "TCP port the backend container listens on"
  type        = number
  default     = 8000
}

variable "tags" {
  description = "Tags merged into every resource"
  type        = map(string)
  default     = {}
}
