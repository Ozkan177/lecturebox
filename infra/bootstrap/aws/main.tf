data "aws_caller_identity" "current" {}

locals {
  account_id   = data.aws_caller_identity.current.account_id
  state_bucket = "lecturebox-tfstate-${local.account_id}"
  ci_role_name = "lecturebox-github-ci"

  repo_owner = split("/", var.github_repository)[0]
  repo_name  = split("/", var.github_repository)[1]
  immutable  = "repo:${local.repo_owner}@${var.github_owner_id}/${local.repo_name}@${var.github_repository_id}"
  classic    = "repo:${var.github_repository}"

  # Pull requests (plan) and main (apply, including workflow_run jobs, which run on main).
  allowed_subjects = flatten([
    for prefix in [local.classic, local.immutable] : [
      "${prefix}:pull_request",
      "${prefix}:ref:refs/heads/main",
    ]
  ])
}

# ---------------------------------------------------------------------------
# Terraform state bucket (S3 native locking with use_lockfile, no DynamoDB)
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "tfstate" {
  bucket = local.state_bucket
}

resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket                  = aws_s3_bucket.tfstate.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }
}

resource "aws_s3_bucket_policy" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.tfstate.arn, "${aws_s3_bucket.tfstate.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
  depends_on = [aws_s3_bucket_public_access_block.tfstate]
}

# ---------------------------------------------------------------------------
# GitHub Actions OIDC trust
# ---------------------------------------------------------------------------
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "ci" {
  name                 = local.ci_role_name
  description          = "Assumed by GitHub Actions in ${var.github_repository} through OIDC"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = local.allowed_subjects
        }
      }
    }]
  })
}

# What infra/aws needs: buckets, CloudFront, the Lambda, its roles, one secret and a log group.
# Resource names are prefixed with "lecturebox" wherever AWS supports resource-level scoping.
data "aws_iam_policy_document" "ci" {
  statement {
    sid       = "StateAndAppBuckets"
    actions   = ["s3:*"]
    resources = ["arn:aws:s3:::lecturebox-*", "arn:aws:s3:::lecturebox-*/*"]
  }

  statement {
    sid       = "CloudFront"
    actions   = ["cloudfront:*"]
    resources = ["*"]
  }

  statement {
    sid       = "Lambda"
    actions   = ["lambda:*"]
    resources = ["arn:aws:lambda:${var.region}:${local.account_id}:function:lecturebox-*"]
  }

  statement {
    sid       = "AppRolesAndPolicies"
    actions   = ["iam:*"]
    resources = ["arn:aws:iam::${local.account_id}:role/lecturebox-*", "arn:aws:iam::${local.account_id}:policy/lecturebox-*"]
  }

  statement {
    sid       = "ReadIdentityProviders"
    actions   = ["iam:GetOpenIDConnectProvider", "iam:ListOpenIDConnectProviders"]
    resources = ["*"]
  }

  statement {
    sid       = "Secret"
    actions   = ["secretsmanager:*"]
    resources = ["arn:aws:secretsmanager:${var.region}:${local.account_id}:secret:lecturebox/*"]
  }

  statement {
    sid       = "LambdaLogs"
    actions   = ["logs:*"]
    resources = ["arn:aws:logs:${var.region}:${local.account_id}:log-group:/aws/lambda/lecturebox-*"]
  }

  statement {
    sid       = "Describe"
    actions   = ["logs:DescribeLogGroups", "lambda:GetAccountSettings", "secretsmanager:ListSecrets"]
    resources = ["*"]
  }

  # The CI role must not be able to widen its own access or weaken the state bucket.
  statement {
    sid       = "DenySelfChange"
    effect    = "Deny"
    actions   = ["iam:*"]
    resources = [aws_iam_role.ci.arn, aws_iam_openid_connect_provider.github.arn]
  }

  statement {
    sid    = "DenyStateBucketChanges"
    effect = "Deny"
    actions = [
      "s3:DeleteBucket",
      "s3:PutBucketPolicy",
      "s3:DeleteBucketPolicy",
      "s3:PutBucketVersioning",
      "s3:PutLifecycleConfiguration",
      "s3:PutBucketPublicAccessBlock",
    ]
    resources = [aws_s3_bucket.tfstate.arn]
  }
}

resource "aws_iam_role_policy" "ci" {
  name   = "lecturebox-ci"
  role   = aws_iam_role.ci.id
  policy = data.aws_iam_policy_document.ci.json
}
