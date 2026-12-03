# Platform account root. `terraform validate` only; `terraform apply` is not authorised (A19).
# Account IDs are never committed (public repository); pass them at plan time once approved.

provider "aws" {
  region = var.region
}

variable "region" {
  description = "AWS region. Not chosen yet (owner decision); supplied at plan time."
  type        = string
}

variable "watchdog_role_arn" {
  description = "Watchdog role ARN from the watchdog account. Supplied at plan time, never committed."
  type        = string
}

module "platform" {
  source              = "../../modules/platform-account"
  cluster_name        = "tradeplat"
  engine_service_name = "engine"
  watchdog_role_arn   = var.watchdog_role_arn
  tags                = { project = "tradeplat", managed_by = "terraform" }
}
