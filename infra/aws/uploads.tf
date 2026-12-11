# ---------------------------------------------------------------------------
# Private bucket for uploaded PDFs (uploads/) and Lambda results (processed/)
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "uploads" {
  bucket        = "lecturebox-uploads-${local.account_id}"
  force_destroy = true # demo data only
}

resource "aws_s3_bucket_public_access_block" "uploads" {
  bucket                  = aws_s3_bucket.uploads.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "uploads" {
  bucket = aws_s3_bucket.uploads.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "uploads" {
  bucket = aws_s3_bucket.uploads.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# The browser uploads (presigned POST) and downloads (presigned GET) directly.
resource "aws_s3_bucket_cors_configuration" "uploads" {
  bucket = aws_s3_bucket.uploads.id
  cors_rule {
    allowed_methods = ["POST", "GET"]
    allowed_origins = compact([local.cloudfront, var.dev_origin, var.firebase_origin])
    allowed_headers = ["*"]
    expose_headers  = ["ETag"]
    max_age_seconds = 3000
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "uploads" {
  bucket = aws_s3_bucket.uploads.id
  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# ---------------------------------------------------------------------------
# Role assumed by Cloud Run (Google Cloud) with a Google ID token, no AWS keys
# ---------------------------------------------------------------------------
resource "aws_iam_role" "gcp_uploader" {
  name                 = "lecturebox-gcp-uploader"
  description          = "Assumed by the Cloud Run service account to sign S3 upload/download URLs"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = "accounts.google.com" }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          # aud is the token's azp (the service account), oaud the requested audience, sub the account itself.
          "accounts.google.com:aud"  = var.gcp_service_account_unique_id
          "accounts.google.com:oaud" = var.gcp_token_audience
          "accounts.google.com:sub"  = var.gcp_service_account_unique_id
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "gcp_uploader" {
  name = "lecturebox-gcp-uploader"
  role = aws_iam_role.gcp_uploader.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "UploadsOnly"
      Effect   = "Allow"
      Action   = ["s3:PutObject", "s3:GetObject"]
      Resource = "${aws_s3_bucket.uploads.arn}/uploads/*"
    }]
  })
}
