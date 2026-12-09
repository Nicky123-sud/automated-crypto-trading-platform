output "bucket_name" {
  description = "The research bucket, for RESEARCH_STORE=s3://<bucket>/<prefix>."
  value       = aws_s3_bucket.research.bucket
}

output "bucket_arn" {
  description = "ARN of the research bucket (for the owner's IAM policy)."
  value       = aws_s3_bucket.research.arn
}
