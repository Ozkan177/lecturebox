variable "tenant_id" {
  description = "Entra tenant (directory) ID."
  type        = string
  default     = "8373201c-b53f-4f69-9404-48f5cc68945b"
}

variable "cloudfront_domain" {
  description = "CloudFront domain without scheme (output of infra/aws)."
  type        = string
  default     = ""
}
