variable "tenant_id" {
  description = "Entra tenant (directory) ID."
  type        = string
  default     = "8373201c-b53f-4f69-9404-48f5cc68945b"
}

variable "cloudfront_domain" {
  description = "CloudFront domain without scheme (output of infra/aws)."
  type        = string
  default     = "d2wujhuadylfw4.cloudfront.net"
}

variable "firebase_domain" {
  description = "Firebase Hosting default domain of this project (front end served from Google Cloud)."
  type        = string
  default     = "lecturebox-339712.web.app"
}
