output "watchdog_stop_engine_role_arn" {
  description = "Role the watchdog assumes to stop the engine."
  value       = aws_iam_role.watchdog_stop_engine.arn
}

output "kms_key_arn" {
  description = "Platform KMS key."
  value       = aws_kms_key.platform.arn
}
