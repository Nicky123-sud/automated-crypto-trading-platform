# Research store bucket (S3-10, A42). Validated and scanned only: NEVER applied without the
# owner's separate written approval of the cloud spend (A37 exclusion). Holds backtest datasets,
# reports, tuned parameters and later models, content-addressed by SHA-256 (backtest.store), so
# none of it enters the public repository (A32). Metadata lives in PostgreSQL (migration 0011).

resource "aws_s3_bucket" "research" {
  #checkov:skip=CKV_AWS_18:Access logging needs a second log bucket; decided with S6 observability, not in S3-10 (owner review item).
  #checkov:skip=CKV_AWS_144:Cross-region replication is not required for research data (A42); versioning protects overwrites.
  #checkov:skip=CKV_AWS_145:A42 and the S3-10 ticket choose SSE-S3 (no KMS key cost); SSE-KMS stays optional.
  #checkov:skip=CKV2_AWS_62:No consumer of bucket events exists; the catalog is written by the store client.
  bucket        = var.bucket_name
  force_destroy = false
  tags          = merge(var.tags, { purpose = "research-store", ticket = "S3-10" })
}

resource "aws_s3_bucket_public_access_block" "research" {
  bucket                  = aws_s3_bucket.research.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "research" {
  bucket = aws_s3_bucket.research.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_versioning" "research" {
  bucket = aws_s3_bucket.research.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "research" {
  bucket = aws_s3_bucket.research.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Only housekeeping: abandoned multipart uploads. No expiry of stored objects: retention periods
# are not invented here.
resource "aws_s3_bucket_lifecycle_configuration" "research" {
  bucket = aws_s3_bucket.research.id
  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

data "aws_iam_policy_document" "tls_only" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]
    resources = [
      aws_s3_bucket.research.arn,
      "${aws_s3_bucket.research.arn}/*",
    ]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "research" {
  bucket = aws_s3_bucket.research.id
  policy = data.aws_iam_policy_document.tls_only.json

  depends_on = [aws_s3_bucket_public_access_block.research]
}
