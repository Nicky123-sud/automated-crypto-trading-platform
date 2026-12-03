variable "name_prefix" {
  description = "Prefix for every resource name."
  type        = string
  default     = "tradeplat"
}

variable "platform_account_id" {
  description = "AWS account ID of the separate platform account."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.platform_account_id))
    error_message = "platform_account_id must be a 12-digit AWS account ID."
  }
}

variable "log_retention_days" {
  description = "CloudWatch log retention."
  type        = number
  default     = 365
  validation {
    condition     = var.log_retention_days >= 365
    error_message = "Logs are kept at least one year (audit)."
  }
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
