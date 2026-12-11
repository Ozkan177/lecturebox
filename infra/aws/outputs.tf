output "cloudfront_domain" {
  description = "Goes into infra/gcp (CORS) and infra/entra (redirect URI)."
  value       = var.enable_cloudfront ? aws_cloudfront_distribution.web[0].domain_name : ""
}

output "cloudfront_distribution_id" {
  description = "GitHub variable CLOUDFRONT_DISTRIBUTION_ID."
  value       = var.enable_cloudfront ? aws_cloudfront_distribution.web[0].id : ""
}

output "web_bucket" {
  description = "GitHub variable WEB_BUCKET."
  value       = aws_s3_bucket.web.bucket
}

output "uploads_bucket" {
  value = aws_s3_bucket.uploads.bucket
}

output "gcp_uploader_role_arn" {
  value = aws_iam_role.gcp_uploader.arn
}

output "lambda_function" {
  value = aws_lambda_function.pdf_processor.function_name
}
