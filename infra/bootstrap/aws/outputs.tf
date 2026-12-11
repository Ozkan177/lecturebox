output "account_id" {
  value = local.account_id
}

output "state_bucket" {
  value = aws_s3_bucket.tfstate.bucket
}

output "ci_role_arn" {
  description = "GitHub variable AWS_CI_ROLE_ARN."
  value       = aws_iam_role.ci.arn
}

output "allowed_subjects" {
  value = local.allowed_subjects
}
