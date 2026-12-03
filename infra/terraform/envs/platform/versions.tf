terraform {
  required_version = ">= 1.17.0, < 2.0.0"
  # No backend block: state is local only. A remote backend needs the owner's approval (cloud cost).
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.72.0"
    }
  }
}
