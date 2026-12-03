# Platform account (ADR-004, NEW-1). Skeleton only: never applied without the owner's written
# approval. Holds the engine's encryption key and logs, and the one narrowly scoped role the
# watchdog account may assume to stop the engine service.

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}
data "aws_region" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition
  region     = data.aws_region.current.region
  engine_service_arn = format(
    "arn:%s:ecs:%s:%s:service/%s/%s",
    local.partition, local.region, local.account_id, var.cluster_name, var.engine_service_name
  )
}

resource "aws_kms_key" "platform" {
  description             = "${var.name_prefix} platform data and logs"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AccountAdministration"
        Effect    = "Allow"
        Principal = { AWS = "arn:${local.partition}:iam::${local.account_id}:root" }
        Action    = "kms:*"
        Resource  = "*"
      },
      {
        Sid       = "CloudWatchLogs"
        Effect    = "Allow"
        Principal = { Service = "logs.${local.region}.amazonaws.com" }
        Action    = ["kms:Encrypt", "kms:Decrypt", "kms:ReEncrypt*", "kms:GenerateDataKey*", "kms:DescribeKey"]
        Resource  = "*"
        Condition = {
          ArnLike = {
            "kms:EncryptionContext:aws:logs:arn" = "arn:${local.partition}:logs:${local.region}:${local.account_id}:log-group:/${var.name_prefix}/*"
          }
        }
      },
    ]
  })
  tags = var.tags
}

resource "aws_kms_alias" "platform" {
  name          = "alias/${var.name_prefix}-platform"
  target_key_id = aws_kms_key.platform.key_id
}

resource "aws_cloudwatch_log_group" "engine" {
  name              = "/${var.name_prefix}/engine"
  retention_in_days = var.log_retention_days
  kms_key_id        = aws_kms_key.platform.arn
  tags              = var.tags
}

# The watchdog may only set the engine service's desired count; it cannot read data, trade or
# touch keys. Exchange keys never live in AWS from this module.
resource "aws_iam_role" "watchdog_stop_engine" {
  name                 = "${var.name_prefix}-watchdog-stop-engine"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = var.watchdog_role_arn }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "watchdog_stop_engine" {
  name = "stop-engine-only"
  role = aws_iam_role.watchdog_stop_engine.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "StopEngineService"
      Effect   = "Allow"
      Action   = ["ecs:UpdateService", "ecs:DescribeServices"]
      Resource = local.engine_service_arn
    }]
  })
}
