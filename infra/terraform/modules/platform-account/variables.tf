variable "name_prefix" {
  description = "Prefix for every resource name."
  type        = string
  default     = "tradeplat"
}

variable "cluster_name" {
  description = "ECS cluster that will run the engine (not created here)."
  type        = string
}

variable "engine_service_name" {
  description = "ECS service name of the engine (not created here)."
  type        = string
}

variable "watchdog_role_arn" {
  description = "ARN of the watchdog role in the separate watchdog account."
  type        = string
  validation {
    condition     = can(regex("^arn:aws[a-z-]*:iam::[0-9]{12}:role/", var.watchdog_role_arn))
    error_message = "watchdog_role_arn must be an IAM role ARN."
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
