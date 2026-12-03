# Watchdog account (ADR-004, ADR-007). Skeleton only: never applied without the owner's written
# approval. The watchdog has no exchange trading authority. Its role may publish alerts and assume
# the single stop-engine role in the platform account; nothing else.

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}
data "aws_region" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition
  region     = data.aws_region.current.region
}

resource "aws_kms_key" "watchdog" {
  description             = "${var.name_prefix} watchdog alerts and logs"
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

resource "aws_kms_alias" "watchdog" {
  name          = "alias/${var.name_prefix}-watchdog"
  target_key_id = aws_kms_key.watchdog.key_id
}

resource "aws_sns_topic" "alerts" {
  name              = "${var.name_prefix}-watchdog-alerts"
  kms_master_key_id = aws_kms_key.watchdog.arn
  tags              = var.tags
}

resource "aws_cloudwatch_log_group" "watchdog" {
  name              = "/${var.name_prefix}/watchdog"
  retention_in_days = var.log_retention_days
  kms_key_id        = aws_kms_key.watchdog.arn
  tags              = var.tags
}

resource "aws_iam_role" "watchdog" {
  name                 = "${var.name_prefix}-watchdog"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.account_id } }
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "watchdog" {
  name = "alert-and-stop-engine-only"
  role = aws_iam_role.watchdog.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "PublishAlerts"
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = aws_sns_topic.alerts.arn
      },
      {
        Sid      = "EncryptAlerts"
        Effect   = "Allow"
        Action   = ["kms:GenerateDataKey", "kms:Decrypt"]
        Resource = aws_kms_key.watchdog.arn
      },
      {
        Sid      = "AssumeStopEngineRole"
        Effect   = "Allow"
        Action   = "sts:AssumeRole"
        Resource = "arn:${local.partition}:iam::${var.platform_account_id}:role/${var.name_prefix}-watchdog-stop-engine"
      },
    ]
  })
}
