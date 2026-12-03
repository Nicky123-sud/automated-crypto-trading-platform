output "watchdog_role_arn" {
  description = "Role the platform account trusts to stop the engine."
  value       = aws_iam_role.watchdog.arn
}

output "alerts_topic_arn" {
  description = "SNS topic for watchdog alerts."
  value       = aws_sns_topic.alerts.arn
}
