# Watchdog account root. `terraform validate` only; `terraform apply` is not authorised (A19).
# Account IDs are never committed (public repository); pass them at plan time once approved.

provider "aws" {
  region = var.region
}

variable "region" {
  description = "AWS region. Not chosen yet (owner decision); supplied at plan time."
  type        = string
}

variable "platform_account_id" {
  description = "Platform account ID. Supplied at plan time, never committed."
  type        = string
}

module "watchdog" {
  source              = "../../modules/watchdog-account"
  platform_account_id = var.platform_account_id
  tags                = { project = "tradeplat", managed_by = "terraform" }
}
